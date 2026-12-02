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
    assert facts["current_matchup"]["pick"] == "Steady Star"
    assert set(facts["current_matchup"]["players"]) == {"Steady Star", "Bench Guy"}
    assert facts["scoring_per_stat"] == SCORING


def test_numbers_from_the_engine_pass(facts):
    proj = facts["current_matchup"]["players"]["Steady Star"]["projection"]
    assert coach.unsupported_numbers(f"Start him: he projects {proj} points over his last 10 games.", facts) == []


def test_invented_numbers_are_caught(facts):
    assert coach.unsupported_numbers("He's averaging 47.3 points.", facts) == [47.3]


def test_numbers_the_user_typed_are_allowed(facts):
    assert coach.unsupported_numbers("In a 47-team league...", facts, "How do I draft in a 47-team league?") == []
    assert coach.unsupported_numbers("In a 47-team league...", facts) == [47.0]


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


def test_no_matchup_template_points_to_compare_tab():
    assert "Compare tab" in coach.template_answer(coach.build_facts(None, SCORING))


def test_history_is_sent_to_the_model(facts):
    seen = {}

    class Spy(FakeClient):
        def _generate(self, model, contents, config):
            seen["prompt"] = contents
            return SimpleNamespace(text="Same answer as before: Steady Star.")

    history = [{"role": "user", "text": "Is Boom Bust good?"}, {"role": "assistant", "text": "Streaky."}]
    coach.ask(facts, "What about him?", client=Spy({}), history=history)
    assert "Is Boom Bust good?" in seen["prompt"] and "QUESTION: What about him?" in seen["prompt"]


# --- Finding players mentioned in a question ---------------------------------------

NAMES = ["LeBron James", "Luka Dončić", "Jalen Green", "Jalen Brunson", "Draymond Green", "Bench Guy"]


def test_full_name_and_accents():
    assert coach.find_mentioned("is luka doncic better?", NAMES) == ["Luka Dončić"]


def test_unique_first_name_matches():
    assert coach.find_mentioned("Should I start LeBron instead?", NAMES) == ["LeBron James"]


def test_shared_or_common_names_need_the_full_name():
    assert coach.find_mentioned("Is Jalen good? He's young and green.", NAMES) == []
    assert coach.find_mentioned("What about Jalen Green?", NAMES) == ["Jalen Green"]


def test_unique_last_name_matches():
    assert coach.find_mentioned("brunson or doncic?", NAMES) == ["Luka Dončić", "Jalen Brunson"]


def test_mentioned_player_is_compared_to_the_pick(facts, players, logs):
    grounded = coach.add_mentions(facts, "Should I start Boom Bust instead?", players, logs)
    [comp] = grounded["other_comparisons"]
    assert set(comp["players"]) == {"Boom Bust", "Steady Star"}
    assert comp["pick"] in comp["players"]
    # the AI may now quote Boom Bust's numbers
    proj = comp["players"]["Boom Bust"]["projection"]
    assert coach.unsupported_numbers(f"Boom Bust projects {proj}.", grounded) == []


def test_players_on_screen_are_not_looked_up_again(facts, players, logs):
    assert coach.add_mentions(facts, "Why Steady Star?", players, logs) == facts


def test_two_mentions_are_compared_with_each_other(players, logs):
    facts = coach.build_facts(None, SCORING)
    grounded = coach.add_mentions(facts, "Boom Bust or Bench Guy?", players, logs)
    assert set(grounded["other_comparisons"][0]["players"]) == {"Boom Bust", "Bench Guy"}
    assert set(grounded["mentioned_players"]) == {"Boom Bust", "Bench Guy"}


# --- Panel helpers -----------------------------------------------------------------

def test_suggestions_fit_the_mode(facts):
    from ui.coach import suggestions
    rookie = suggestions(facts)
    assert rookie[0] == "Why start Star?"  # names the engine's pick
    pro = {**facts, "current_matchup": {**facts["current_matchup"], "mode": "pro"}}
    assert any("waiver" in s for s in suggestions(pro))
    assert not any("waiver" in s for s in rookie)
    assert len(suggestions(coach.build_facts(None, SCORING))) == 4


def test_used_suggestions_are_not_offered_again(facts):
    from ui.coach import _norm, suggestions
    first, *rest = suggestions(facts)
    assert suggestions(facts, {_norm(first)}) == rest
    assert "Which one is the safer start?" not in suggestions(facts, {_norm("which one is the SAFER start")})
