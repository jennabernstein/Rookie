"""AI coach: model fallback, the number check, and the offline template.

Uses a fake Gemini client, so these run offline and cost nothing.
"""

from types import SimpleNamespace

import pytest

from engine import coach
from engine.compare import compare_players
from engine.scoring import SCORING


class FakeClient:
    """Pretends to be genai.Client. `answers` maps model -> text, or an Exception to raise."""

    def __init__(self, answers: dict):
        self.answers, self.calls = answers, []
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, model, contents, config):
        self.calls.append(model)
        answer = self.answers.get(model, RuntimeError("503 overloaded"))
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=answer)


@pytest.fixture
def facts(players, logs):
    return coach.build_facts(compare_players("Steady Star", "Bench Guy", players, logs), SCORING)


def test_facts_carry_the_engines_pick(facts):
    assert facts["pick"] == "Steady Star"
    assert set(facts["players"]) == {"Steady Star", "Bench Guy"}
    assert facts["scoring_per_stat"] == SCORING


def test_numbers_from_the_engine_pass(facts):
    proj = facts["players"]["Steady Star"]["projection"]
    assert coach.unsupported_numbers(f"Start him: he projects {proj} points over his last 10 games.", facts) == []


def test_invented_numbers_are_caught(facts):
    assert coach.unsupported_numbers("He's averaging 47.3 points.", facts) == [47.3]


def test_percent_of_a_fraction_is_allowed():
    facts = {"players": {"A": {"availability": 0.85}}}
    assert coach.unsupported_numbers("He's played 85% of games.", facts) == []


def test_first_working_model_answers(facts):
    first = coach.MODELS[0]
    client = FakeClient({first: "Steady Star is the safer start."})
    reply = coach.ask(facts, client=client)
    assert reply.source == first
    assert client.calls == [first]


def test_falls_back_when_a_model_is_down(facts):
    first, second = coach.MODELS[:2]
    client = FakeClient({second: "Start Steady Star."})  # first one raises
    reply = coach.ask(facts, client=client)
    assert reply.source == second
    assert client.calls == [first, second]


def test_answer_with_made_up_stats_is_rejected(facts):
    first, second = coach.MODELS[:2]
    client = FakeClient({
        first: "Steady Star averages 99.9 fantasy points!",   # invented
        second: "Steady Star is the steadier pick.",
    })
    reply = coach.ask(facts, client=client)
    assert reply.source == second
    assert "99.9" in reply.rejected[0][1]


def test_everything_down_uses_the_template(facts):
    reply = coach.ask(facts, client=FakeClient({}))
    assert reply.source == "template"
    assert "Start Steady Star" in reply.text
    assert len(reply.rejected) == len(coach.MODELS)


def test_no_key_uses_the_template_without_calling_anything(facts):
    reply = coach.ask(facts, "What's a waiver wire?", client=None)
    assert reply.source == "template"
    assert "can't answer questions" in reply.text


def test_template_only_uses_engine_numbers(facts):
    assert coach.unsupported_numbers(coach.template_answer(facts), facts) == []
