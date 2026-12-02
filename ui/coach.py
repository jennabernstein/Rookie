"""AI coach on the page: the "Explain this pick" button, and the chat panel on the right.

The thinking lives in engine/coach.py; this file only handles the API key,
caching (the free Gemini tier has rate limits), the panel and display.
"""

from datetime import datetime
import json
import threading
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from engine import coach

# Usage caps, so one visitor (or a busy day) can't use up the free Gemini quota.
# Past a cap, the coach still answers, with the engine's built-in summary.
SESSION_LIMIT = 15   # AI answers per visitor session (a page refresh starts a new session)
DAILY_LIMIT = 400    # AI answers per day across everyone; the free tier allows ~500
PACIFIC = ZoneInfo("America/Los_Angeles")  # Gemini's daily quota resets at midnight Pacific

# Streamlit tags keyed elements with a "st-key-<key>" class, which we style here.
PANEL_CSS = """
<style>
/* Desktop: the panel is docked to the right edge of the window and never moves.
   The page makes room for it with extra right padding. */
.block-container { max-width: 1640px; padding-right: calc(var(--rk-panel-w) + 3.5rem) !important; }
:root { --rk-panel-w: 380px; }
.st-key-coach_panel {
  /* bottom leaves room for Streamlit Cloud's badge in the bottom-right corner */
  position: fixed; top: 4.25rem; bottom: 4.25rem; right: 1.5rem; width: var(--rk-panel-w); z-index: 100;
  flex-wrap: nowrap; background: #121826; border: 1px solid rgba(255,255,255,0.08);
  border-radius: 16px; padding: 1rem 1rem 0.75rem; box-shadow: 0 12px 32px rgba(0,0,0,0.35);
}
.st-key-coach_panel > * { flex: none; }
/* The message area takes whatever height is left, and scrolls only when the chat is longer. */
.st-key-coach_panel > div:has(> .st-key-coach_msgs) { flex: 1 1 0; min-height: 0; overflow-y: auto; }
.st-key-coach_msgs .stElementContainer:has(.stHtml script) { display: none; }  /* the scroll script */
.st-key-coach_panel .rk-coach-title { font-family: 'Archivo Black', sans-serif; font-size: 1.15rem; }
.st-key-coach_panel [data-testid="stHorizontalBlock"] { flex-wrap: nowrap; }   /* keep ✕ beside the title */
.st-key-coach_panel [data-testid="stHorizontalBlock"] > div { min-width: 0 !important; }

/* Phones: no room to dock, so the panel sits under the page and a floating button jumps to it. */
.rk-coach-jump { display: none; }
#ask-the-coach { scroll-margin-top: 4.5rem; }   /* land below the top bar */
@media (max-width: 640px) {
  .block-container { padding-right: 1rem !important; }
  .st-key-coach_panel { position: static; width: auto; box-shadow: none; }
  .st-key-coach_panel > div:has(> .st-key-coach_msgs) { flex: none; max-height: 65vh; }
  .rk-coach-jump {
    display: block; position: fixed; right: 1rem; bottom: 1rem; z-index: 1000;
    background: #FF6B2C; color: #0B0F17 !important; font-weight: 700; text-decoration: none !important;
    border-radius: 999px; padding: 0.65rem 1.1rem; box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
}
</style>
<a class="rk-coach-jump" href="#ask-the-coach">💬 Ask the coach</a>
"""

OPEN_BUTTON_CSS = """
<style>
.st-key-coach_open_btn { position: fixed; right: 1.75rem; bottom: 1.75rem; z-index: 1000; width: auto; }
.st-key-coach_open_btn button {
  border-radius: 999px; padding: 0.7rem 1.3rem; font-weight: 700;
  background: #FF6B2C; color: #0B0F17; border: none; box-shadow: 0 8px 24px rgba(0,0,0,0.45);
}
.st-key-coach_open_btn button:hover { background: #ff8550; color: #0B0F17; }
</style>
"""


# --- Open / closed ---------------------------------------------------------------------

def is_open() -> bool:
    return st.session_state.setdefault("coach_open", True)


def _set_open(value: bool) -> None:
    st.session_state["coach_open"] = value


def open_button() -> None:
    """Floating chat bubble in the corner, shown only while the panel is closed."""
    if is_open():
        return
    st.markdown(OPEN_BUTTON_CSS, unsafe_allow_html=True)
    st.button("💬  Ask the coach", key="coach_open_btn", on_click=_set_open, args=(True,))


# --- Asking (cached) ---------------------------------------------------------------------

def _client():
    """The Gemini client, or None if there's no key (then: template answers)."""
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:  # no secrets file at all
        key = ""
    if not key or key == "paste-your-key-here":
        return None
    return _client_for(key)


@st.cache_resource(show_spinner=False)
def _client_for(key: str):
    return coach.make_client(key)


# --- Usage caps ----------------------------------------------------------------------------

@st.cache_resource
def _daily_usage() -> dict:
    """One counter shared by every visitor on this server."""
    return {"day": None, "count": 0, "lock": threading.Lock()}


def _limit_reason() -> str | None:
    """Why the next question can't use Gemini, or None if it can."""
    if st.session_state.get("coach_ai_used", 0) >= SESSION_LIMIT:
        return f"You've used this visit's {SESSION_LIMIT} AI answers"
    usage = _daily_usage()
    if usage["day"] == datetime.now(PACIFIC).date() and usage["count"] >= DAILY_LIMIT:
        return "The coach has hit today's AI limit"
    return None


def _count_ai_answer() -> None:
    st.session_state["coach_ai_used"] = st.session_state.get("coach_ai_used", 0) + 1
    usage, today = _daily_usage(), datetime.now(PACIFIC).date()
    with usage["lock"]:
        if usage["day"] != today:
            usage["day"], usage["count"] = today, 0
        usage["count"] += 1


def ai_answers_left() -> int:
    return max(0, SESSION_LIMIT - st.session_state.get("coach_ai_used", 0))


def _dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)


@st.cache_data(ttl=6 * 3600, show_spinner=False, max_entries=500)
def _cached_ask(facts_json: str, question: str, history_json: str) -> dict:
    """Same facts + same conversation + same question = same answer, no extra API call."""
    reply = coach.ask(json.loads(facts_json), question, client=_client(), history=json.loads(history_json))
    return {"text": reply.text, "source": reply.source}


def _ask(facts: dict, question: str, history: list[dict] | None = None) -> dict:
    history = [{"role": m["role"], "text": m["text"]} for m in (history or [])][-coach.HISTORY_TURNS:]
    if _client() is None:  # don't cache "offline" answers: a key may be added later
        return {"text": coach.ask(facts, question).text, "source": "template"}
    if reason := _limit_reason():
        note = f"{reason}, so here's Rookie's built-in summary instead. Everything else still works."
        return {"text": f"_{note}_\n\n{coach.template_answer(facts)}", "source": "limit"}
    args = (_dumps(facts), question.strip(), _dumps(history))
    reply = _cached_ask(*args)
    if reply["source"] == "template":  # every model failed: let the next try reach Gemini again
        _cached_ask.clear(*args)
    else:
        _count_ai_answer()
    return reply


def _show(reply: dict) -> None:
    st.markdown(reply["text"].replace("$", r"\$"))  # "$" would start LaTeX in Streamlit
    if reply["source"] in ("template", "limit"):
        st.caption("📐 Built-in summary from Rookie's engine")
    else:
        st.caption(f"Gemini · {reply['source'].removeprefix('gemini-')} · every number checked against "
                   "Rookie's engine ✓")


# --- Compare tab button -------------------------------------------------------------------

def coach_take(facts: dict) -> None:
    """Compare tab: one button that explains the pick."""
    key = _dumps(facts)  # new matchup or scoring → the button comes back
    shown = st.session_state.setdefault("coach_explained", set())
    with st.container(border=True):
        if key in shown:
            st.markdown("**✨ Coach's take**")
            with st.spinner("Coach is thinking..."):
                _show(_ask(facts, coach.EXPLAIN))
        elif st.button("Explain this pick", key="explain", icon=":material/auto_awesome:", width="stretch"):
            shown.add(key)
            st.rerun()


# --- Chat panel ---------------------------------------------------------------------------

def suggestions(facts: dict, used: set[str] = frozenset()) -> list[str]:
    """Starter questions that fit the mode, naming the engine's current pick, minus ones already asked."""
    return [q for q in _all_suggestions(facts) if _norm(q) not in used]


def _norm(question: str) -> str:
    return " ".join(question.lower().strip(" ?!.").split())


def _all_suggestions(facts: dict) -> list[str]:
    matchup = facts.get("current_matchup")
    if not matchup:
        return ["How does fantasy scoring work?", "What makes a good fantasy player?",
                "What is the waiver wire?", "How do I set a good lineup?"]
    pick = matchup["pick"].split(" ", 1)[-1]
    if matchup["mode"] == "pro":
        return [f"Why start {pick} this week?", "Do back-to-backs matter here?",
                "Who are good waiver pickups this week?", "What is value over replacement?"]
    return [f"Why start {pick}?", "Which one is the safer start?",
            "What do floor and ceiling mean?", "How does fantasy scoring work?"]


# After a new answer: scroll the chat so the newest question sits at the top of the
# message area, with the answer right below it (read long answers from the start).
SCROLL_TO_NEWEST = """
<script>
(() => {{
  // run {n}: a new number each time, so Streamlit re-runs this script
  const go = () => {{
    const box = document.querySelector('.st-key-coach_panel > div:has(> .st-key-coach_msgs)');
    const msgs = box ? box.querySelectorAll('[data-testid="stChatMessage"]') : [];
    if (msgs.length < 2) return;
    const question = msgs[msgs.length - 2];
    const offset = question.getBoundingClientRect().top - box.getBoundingClientRect().top;
    box.scrollTo({{ top: box.scrollTop + offset - 8, behavior: "smooth" }});
  }};
  setTimeout(go, 60); setTimeout(go, 400);
}})();
</script>
"""


def _queue(question: str) -> None:
    """A suggestion was clicked: send it as if it were typed."""
    st.session_state["coach_pending"] = question


def coach_panel(facts: dict, players: pd.DataFrame, logs: pd.DataFrame,
                table: pd.DataFrame | None = None) -> None:
    """Chat panel docked on the right: ask anything; the coach can see the matchup on screen."""
    st.markdown(PANEL_CSS, unsafe_allow_html=True)
    history = st.session_state.setdefault("coach_chat", [])
    if table is not None:
        facts = coach.add_waivers(facts, table)

    with st.container(key="coach_panel"):
        title, close = st.columns([5, 1], vertical_alignment="center")
        title.markdown('<div class="rk-coach-title" id="ask-the-coach">🏀 Ask the coach</div>',
                       unsafe_allow_html=True)
        close.button("✕", key="coach_close", help="Hide the coach", on_click=_set_open, args=(False,))

        matchup = facts.get("current_matchup")
        if matchup:
            a, b = list(matchup["players"])
            mode = "Pro · this week" if matchup["mode"] == "pro" else "Rookie · per game"
            st.caption(f"👀 Looking at **{a}** vs **{b}** ({mode}). Engine's pick: **{matchup['pick']}**.")
        else:
            st.caption("👀 Pick two players on ⚖️ Compare and I'll see them too.")

        messages = st.container(key="coach_msgs")
        # The example only helps before the first question; after that it's just noise.
        hint = "Ask a follow-up…" if history else "Ask anything, e.g. “Should I start LeBron instead?”"
        typed = st.chat_input(hint, key="coach_input")
        question = typed or st.session_state.pop("coach_pending", None)
        used = st.session_state.setdefault("coach_used", set())  # survives "Clear chat"
        if question:
            used.add(_norm(question))

        with messages:
            for msg in history:
                with st.chat_message(msg["role"], avatar="🙋" if msg["role"] == "user" else "🏀"):
                    if msg["role"] == "user":
                        st.markdown(msg["text"])
                    else:
                        _show(msg)
            if scroll := st.session_state.pop("coach_scroll", None):
                st.html(SCROLL_TO_NEWEST.format(n=scroll), unsafe_allow_javascript=True)

            if question:
                with st.chat_message("user", avatar="🙋"):
                    st.markdown(question)
                # Look up anyone named here (or in the last question, for "what about him?").
                recent = " ".join(m["text"] for m in history[-2:] if m["role"] == "user")
                grounded = coach.add_mentions(facts, f"{recent} {question}", players, logs, table)
                with st.chat_message("assistant", avatar="🏀"):
                    with st.spinner("Coach is thinking..."):
                        reply = _ask(grounded, question, history)
                    _show(reply)
                history += [{"role": "user", "text": question}, {"role": "assistant", **reply}]
                # Redraw once so the input box (drawn before this answer existed) updates too;
                # the scroll to the new question happens on that redraw.
                st.session_state["coach_scroll"] = len(history)
                st.rerun()
            elif not history and (remaining := suggestions(facts, used)):
                st.caption("Try one of these, or type your own below:")
                with st.container(key="coach_suggestions"):
                    for text in remaining:
                        st.button(text, key=f"suggest_{text}", width="stretch", on_click=_queue, args=(text,))

        left = ai_answers_left()
        if _client() is not None and left <= 5:
            st.caption(f"{left} AI answer{'s' if left != 1 else ''} left this visit"
                       + ("; after that you'll get Rookie's built-in summaries." if left else "."))
        if history:
            st.button("Clear chat", key="clear_chat", on_click=history.clear)
