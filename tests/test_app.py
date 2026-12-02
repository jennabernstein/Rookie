"""Smoke test: the Streamlit app runs end to end without errors."""

from streamlit.testing.v1 import AppTest


def _page_html(at) -> str:
    return " ".join(m.value for m in at.markdown)


def test_app_renders_default_comparison():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception
    html = _page_html(at)
    assert "ROOKIE" in html
    assert "Start " in html          # verdict banner
    assert "Tale of the tape" in html
    assert len(at.selectbox) == 2


def test_app_handles_same_player_twice():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    at.selectbox[1].set_value(at.selectbox[0].value).run()
    assert not at.exception
    assert any("two different" in i.value for i in at.info)


def test_pro_mode_renders_weekly_view():
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    at.session_state["mode"] = "🏆 Pro"
    at.run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Pts this week" in html
    assert "Projected points this week" in html


def test_pro_mode_espn_scoring_runs():
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    at.session_state["mode"] = "🏆 Pro"
    at.run()
    at.selectbox(key="preset").set_value("Shooting-weighted points (ESPN-style)").run()
    assert not at.exception


def test_learn_quiz_scores_answers():
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    at.radio(key="learn_lesson").set_value("✏️ Quick quiz").run()
    at.radio(key="quiz_1").set_value("Player A").run()
    assert any("Correct" in s.value for s in at.success)
    assert not at.exception


def test_coach_panel_suggestion_is_sent_and_suggestions_hide():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["GEMINI_API_KEY"] = ""  # offline: engine summary, no API call
    at.run()
    first = next(b for b in at.button if b.key.startswith("suggest_"))
    first.click().run()
    assert not at.exception
    assert not any(b.key.startswith("suggest_") for b in at.button)   # suggestions gone
    assert len(at.chat_message) == 2                                   # question + answer
    assert at.chat_message[0].markdown[0].value == first.label


def test_coach_panel_closes_and_reopens():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["GEMINI_API_KEY"] = ""
    at.run()
    next(b for b in at.button if b.key == "coach_close").click().run()
    assert not any(b.key == "coach_close" for b in at.button)
    next(b for b in at.button if b.key == "coach_open_btn").click().run()
    assert any(b.key == "coach_close" for b in at.button)
    assert not at.exception


def test_used_suggestion_stays_gone_after_clear_chat():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["GEMINI_API_KEY"] = ""
    at.run()
    first = next(b for b in at.button if b.key.startswith("suggest_"))
    label = first.label
    first.click().run()
    next(b for b in at.button if b.key == "clear_chat").click().run()
    shown = [b.label for b in at.button if b.key.startswith("suggest_")]
    assert label not in shown and len(shown) == 3
    assert not at.exception


def test_input_example_disappears_after_first_question():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["GEMINI_API_KEY"] = ""
    at.run()
    assert "LeBron" in at.chat_input[0].placeholder
    at.chat_input[0].set_value("What is a floor?").run()
    assert at.chat_input[0].placeholder == "Ask a follow-up…"


def test_visitor_cap_switches_to_built_in_summary():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["GEMINI_API_KEY"] = "test-key-never-called"   # a client exists, but the cap stops any call
    at.session_state["coach_ai_used"] = 15
    at.run()
    at.chat_input[0].set_value("What is a floor?").run()
    assert not at.exception
    answer = at.chat_message[1]
    assert "visit's 15 AI answers" in answer.markdown[0].value
    assert any("0 AI answers left" in c.value for c in at.caption)
