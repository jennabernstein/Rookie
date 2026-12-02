"""AI coach on the page: the "Coach's take" on Compare, and the chat side panel.

The thinking lives in engine/coach.py; this file only handles the API key,
caching (the free Gemini tier has rate limits) and display.
"""

import json

import pandas as pd
import streamlit as st

from engine import coach

SUGGESTIONS = [
    "Why this pick?",
    "Which one is the safer start?",
    "What is value over replacement?",
    "How do I find good waiver pickups?",
]

PANEL_CSS = """
<style>
section[data-testid="stSidebar"] { min-width: 360px; }
section[data-testid="stSidebar"] .stButton button { justify-content: flex-start; text-align: left; }
</style>
"""


@st.cache_resource(show_spinner=False)
def _client():
    """One Gemini client per server, or None if there's no key (then: template answers)."""
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:  # no secrets file at all
        key = ""
    if not key or key == "paste-your-key-here":
        return None
    return coach.make_client(key)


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
    args = (_dumps(facts), question.strip(), _dumps(history))
    reply = _cached_ask(*args)
    if reply["source"] == "template":  # every model failed: let the next try reach Gemini again
        _cached_ask.clear(*args)
    return reply


def _show(reply: dict) -> None:
    st.markdown(reply["text"].replace("$", r"\$"))  # "$" would start LaTeX in Streamlit
    if reply["source"] == "template":
        st.caption("📐 Built-in summary from Rookie's engine")
    else:
        st.caption(f"🤖 {reply['source']} · numbers checked against Rookie's engine ✓")


def coach_take(facts: dict) -> None:
    """Compare tab: one button that explains the pick in plain English."""
    key = _dumps(facts)  # new matchup or scoring → the button comes back
    shown = st.session_state.setdefault("coach_explained", set())
    with st.container(border=True):
        if key in shown:
            st.markdown("**🤖 Coach's take**")
            with st.spinner("Coach is thinking..."):
                _show(_ask(facts, coach.EXPLAIN))
        elif st.button("🤖  Explain this pick in plain English", key="explain", width="stretch"):
            shown.add(key)
            st.rerun()


def coach_panel(facts: dict, players: pd.DataFrame, logs: pd.DataFrame,
                table: pd.DataFrame | None = None) -> None:
    """Side panel chat: ask anything; the coach can see the matchup on screen."""
    st.markdown(PANEL_CSS, unsafe_allow_html=True)
    history = st.session_state.setdefault("coach_chat", [])

    with st.sidebar:
        st.markdown("### 🏀 Ask the coach")
        matchup = facts.get("current_matchup")
        if matchup:
            a, b = list(matchup["players"])
            mode = "Pro · this week" if matchup["mode"] == "pro" else "Rookie · per game"
            st.caption(f"👀 Looking at **{a}** vs **{b}** ({mode}). Engine's pick: **{matchup['pick']}**.")
        st.caption("Ask about any player, term or strategy. Numbers come only from Rookie's engine "
                   "and are checked before you see them.")

        picked = None
        if not history:
            for text in SUGGESTIONS:
                if st.button(text, key=f"suggest_{text}", width="stretch"):
                    picked = text

        messages = st.container()
        question = st.chat_input("Ask anything, e.g. “Should I start LeBron instead?”") or picked

        if question:
            # Look up anyone named in this question (or the last one, for "what about him?").
            recent = " ".join(m["text"] for m in history[-2:] if m["role"] == "user")
            grounded = coach.add_mentions(facts, f"{recent} {question}", players, logs, table)
            with messages, st.spinner("Coach is thinking..."):
                reply = _ask(grounded, question, history)
            history += [{"role": "user", "text": question}, {"role": "assistant", **reply}]

        with messages:
            for msg in history:
                with st.chat_message(msg["role"], avatar="🙋" if msg["role"] == "user" else "🏀"):
                    if msg["role"] == "user":
                        st.markdown(msg["text"])
                    else:
                        _show(msg)
            if history and st.button("Clear chat", key="clear_chat"):
                history.clear()
                st.rerun()
