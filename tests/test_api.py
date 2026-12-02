"""The HTTP API: same answers as the engine, sensible errors, and the coach's caps.

Offline: Gemini is replaced by a fake client.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from api import main
from api.limits import UsageLimiter
from engine import coach

client = TestClient(main.app)


class FakeGemini:
    def __init__(self, text="Start **Victor Wembanyama**."):
        self.calls = 0
        self.models = SimpleNamespace(generate_content=self._generate)
        self.text = text

    def _generate(self, model, contents, config):
        self.calls += 1
        return SimpleNamespace(text=self.text)


@pytest.fixture
def fake_ai(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(main, "coach_client", lambda: fake)
    monkeypatch.setattr(main, "limiter", UsageLimiter(per_visitor=2, per_day=100))
    return fake


@pytest.fixture
def no_ai(monkeypatch):
    monkeypatch.setattr(main, "coach_client", lambda: None)


MATCHUP = {"player_a": "Luka Dončić", "player_b": "Victor Wembanyama"}


def test_meta_lists_weeks_and_presets():
    m = client.get("/api/meta").json()
    assert m["weeks"] and m["weeks"][0]["monday"] <= m["weeks"][-1]["monday"]
    assert len(m["scoring_presets"]) >= 2


def test_players_ranked_by_fantasy_points():
    rows = client.get("/api/players").json()
    fpts = [r["fpts"] for r in rows]
    assert fpts == sorted(fpts, reverse=True)
    assert rows[0]["week_projection"] is None          # Pro fields only in Pro mode
    pro = client.get("/api/players", params={"pro": True}).json()
    assert pro[0]["week_projection"] is not None


def test_player_search():
    rows = client.get("/api/players", params={"search": "wembanyama"}).json()
    assert [r["name"] for r in rows] == ["Victor Wembanyama"]


def test_compare_matches_the_engine():
    from engine.compare import compare_players
    expected = compare_players(*MATCHUP.values())
    r = client.post("/api/compare", json=MATCHUP).json()
    assert r["result"]["pick"] == expected["pick"]
    assert r["result"]["margin"] == expected["margin"]
    assert set(r["player_ids"]) == set(MATCHUP.values())
    assert all(len(games) > 0 for games in r["recent_games"].values())


def test_compare_accepts_loose_names():
    r = client.post("/api/compare", json={"player_a": "luka doncic", "player_b": "wembanyama"})
    assert r.status_code == 200
    assert set(r.json()["result"]["players"]) == set(MATCHUP.values())


def test_pro_compare_decides_by_the_week():
    r = client.post("/api/compare", json={**MATCHUP, "pro": True}).json()["result"]
    assert r["mode"] == "pro" and r["margin_unit"] == "pts this week"
    assert all(p["week_projection"] is not None for p in r["players"].values())


def test_bad_requests_get_clear_errors():
    ambiguous = client.post("/api/compare", json={"player_a": "Jalen", "player_b": "Victor Wembanyama"})
    assert ambiguous.status_code == 422 and "Be more specific" in ambiguous.json()["detail"]
    assert client.post("/api/compare", json={**MATCHUP, "player_b": "Luka Dončić"}).status_code == 422
    assert client.post("/api/compare", json={**MATCHUP, "pro": True, "week": "1999-01-04"}).status_code == 422
    assert client.post("/api/compare", json={**MATCHUP, "pro": True, "scoring": {"DUNKS": 5}}).status_code == 422


def test_custom_scoring_changes_the_numbers():
    base = client.post("/api/compare", json={**MATCHUP, "pro": True}).json()
    custom = client.post("/api/compare", json={**MATCHUP, "pro": True, "scoring": {"BLK": 10}}).json()
    assert custom["scoring"]["BLK"] == 10
    assert custom["points_breakdown"] != base["points_breakdown"]


def test_coach_without_a_key_uses_the_engine_summary(no_ai):
    r = client.post("/api/coach", json={**MATCHUP, "question": "Why?"}).json()
    assert r["source"] == "template" and r["remaining"] is None
    assert "Start Victor Wembanyama" in r["text"]


def test_coach_answers_and_counts(fake_ai):
    r = client.post("/api/coach", json={**MATCHUP, "question": "Why start Wemby?"}).json()
    assert r["source"] == coach.MODELS[0]
    assert r["remaining"] == 1 and fake_ai.calls == 1


def test_coach_cap_stops_calling_gemini(fake_ai):
    for _ in range(2):
        client.post("/api/coach", json={**MATCHUP, "question": "Why?"})
    r = client.post("/api/coach", json={**MATCHUP, "question": "And now?"}).json()
    assert r["source"] == "limit" and r["remaining"] == 0
    assert fake_ai.calls == 2  # the third question never reached Gemini


def test_coach_works_without_a_matchup(fake_ai):
    r = client.post("/api/coach", json={"question": "What is a waiver wire?"})
    assert r.status_code == 200


def test_coach_rejects_oversized_input():
    assert client.post("/api/coach", json={**MATCHUP, "question": "x" * 501}).status_code == 422


def test_limiter_resets_each_day(monkeypatch):
    from datetime import date
    lim = UsageLimiter(per_visitor=1, per_day=5)
    lim.count("ip")
    assert lim.blocked("ip")
    lim._day = date(2000, 1, 1)  # pretend the count is from an earlier day
    assert lim.blocked("ip") is None and lim.remaining("ip") == 1
