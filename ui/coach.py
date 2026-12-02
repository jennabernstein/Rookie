"""AI coach on the page: the "Coach's take" on Compare, and the chat tab.

The thinking lives in engine/coach.py; this file only handles the API key,
caching (the free Gemini tier has rate limits) and display.
"""

import json

import streamlit as st

from engine import coach

SUGGESTIONS = [
    "Why this pick?",
    "Which one is the safer start?",
    "What does consistency mean here?",
    "What is value over replacement?",
]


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


@st.cache_data(ttl=6 * 3600, show_spinner=False, max_entries=500)
def _cached_ask(facts_json: str, question: str) -> dict:
    """Same matchup + same question = same answer, without spending another API call."""
    reply = coach.ask(json.loads(facts_json), question, client=_client())
    return {"text": reply.text, "source": reply.source}


def _ask(facts: dict, question: str) -> dict:
    facts_json = json.dumps(facts, sort_keys=True, ensure_ascii=False, default=str)
    if _client() is None:  # don't cache "offline" forever once a key is added
        return {"text": coach.ask(facts, question).text, "source": "template"}
    reply = _cached_ask(facts_json, question.strip())
    if reply["source"] == "template":  # every model failed: let the next try reach Gemini again
        _cached_ask.clear(facts_json, question.strip())
    return reply


def _show(reply: dict) -> None:
    st.markdown(reply["text"].replace("$", r"\$"))  # "$" would start LaTeX in Streamlit
    if reply["source"] == "template":
        st.caption("📐 Built-in summary from Rookie's engine")
    else:
        st.caption(f"🤖 {reply['source']} · every number checked against Rookie's engine ✓")


def coach_take(facts: dict) -> None:
    """Compare tab: one button that explains the pick in plain English."""
    key = json.dumps(facts, sort_keys=True, ensure_ascii=False, default=str)  # new matchup → new button
    shown = st.session_state.setdefault("coach_explained", set())
    with st.container(border=True):
        if key in shown:
            st.markdown("**🤖 Coach's take**")
            with st.spinner("Coach is thinking..."):
                _show(_ask(facts, coach.EXPLAIN))
        elif st.button("🤖  Explain this pick in plain English", key="explain", width="stretch"):
            shown.add(key)
            st.rerun()


def coach_chat(facts: dict) -> None:
    """AI Coach tab: ask anything about the current matchup."""
    a, b = list(facts["players"])
    mode = "🏆 Pro (this week)" if facts["mode"] == "pro" else "🌱 Rookie (per game)"
    st.markdown(f"**Looking at:** {a} vs {b} · {mode}")
    st.caption("Change the players on the ⚖️ Compare tab. The coach only uses numbers from "
               "Rookie's engine, and every answer is checked before you see it.")

    history = st.session_state.setdefault("coach_chat", [])
    picked = None
    cols = st.columns(len(SUGGESTIONS))
    for col, text in zip(cols, SUGGESTIONS):
        if col.button(text, key=f"suggest_{text}", width="stretch"):
            picked = text

    for msg in history:
        with st.chat_message(msg["role"], avatar="🙋" if msg["role"] == "user" else "🏀"):
            if msg["role"] == "user":
                st.markdown(msg["text"])
            else:
                _show(msg)

    question = st.chat_input(f"Ask about {a.split(' ')[-1]} vs {b.split(' ')[-1]}...") or picked
    if question:
        history.append({"role": "user", "text": question})
        with st.chat_message("user", avatar="🙋"):
            st.markdown(question)
        with st.chat_message("assistant", avatar="🏀"):
            with st.spinner("Coach is thinking..."):
                reply = _ask(facts, question)
            _show(reply)
        history.append({"role": "assistant", **reply})
    elif history and st.button("Clear chat", key="clear_chat"):
        history.clear()
        st.rerun()
