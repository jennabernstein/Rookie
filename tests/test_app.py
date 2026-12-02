"""Smoke test: the Streamlit app runs end to end without errors."""

from streamlit.testing.v1 import AppTest


def test_app_renders_default_comparison():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "🏀 HerLeague"
    assert len(at.selectbox) == 2
    verdict = (at.success or at.warning)[0].value
    assert "Start" in verdict or "Toss-up" in verdict


def test_app_handles_same_player_twice():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    at.selectbox[1].set_value(at.selectbox[0].value).run()
    assert not at.exception
    assert any("two different" in i.value for i in at.info)
