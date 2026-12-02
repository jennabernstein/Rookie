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
