"""The AI coach: turns the engine's comparison into a friendly explanation.

The rule: the ENGINE decides, the AI only EXPLAINS. Gemini gets the finished
comparison as "facts" and is told to use no other numbers. Then we check its
answer: any number in it that isn't in the facts gets the answer rejected.

If an answer fails, we try the next model in the chain. If every model is
down (or there's no API key), we fall back to a template built straight from
the engine, so the app never breaks during a demo.

No Streamlit in this file, so it can be tested on its own.
"""

from dataclasses import dataclass, field
import json
import re

# Fastest first. Tested 2026-12-01 (scripts/check_gemini.py + live matchups): the lite
# models answer in ~1s with good explanations; full Flash took 10-40s (too slow for a
# live page) so it's only a backup.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.5-flash"]

TIMEOUT_MS = 15_000  # per model; a slow model shouldn't freeze the page

# Small counts ("2 games", "last 10") are safe to say without being in the facts.
FREE_INTEGERS = set(range(0, 11))

EXPLAIN = "Explain this pick to me in plain English."

SYSTEM_PROMPT = """\
You are Rookie, a friendly fantasy basketball coach for people new to fantasy sports.

You get FACTS: a comparison of two NBA players computed by Rookie's engine.
The engine has already decided who to start. Your job is to explain it.

Rules:
- Every number you mention must appear in FACTS exactly as written. Do not do
  arithmetic, estimate, or round. Do not mention any stat that is not in FACTS.
- Never contradict the engine's pick.
- Players: only discuss the two in FACTS. If asked about another NBA player, say
  you can only see this matchup and suggest picking them on the Compare tab.
- Terms and strategy: always answer. Use the GLOSSARY definitions. If a term's
  number isn't in FACTS, define it without numbers (it may be a Pro mode stat:
  say they can see it by switching to Pro at the top).
- Explain any jargon you use, in a few words.
- Answer the QUESTION asked, in your first sentence. If it asks what a term
  means, define the term first, then tie it to these two players if FACTS allows.
  Then give the 2 or 3 facts that matter most for that question, not every fact.
- If FACTS has warnings (injury, back-to-backs, no games), mention the relevant one.
- Under 90 words. No greeting, no sign-off, no headings, no tables.
  Use **bold** for the player you recommend.

GLOSSARY (Rookie's own definitions; match them):
- Fantasy points: a player's real stats converted into one score using the league's scoring rules.
- Projection: Rookie's per-game estimate, blending season average with the last 10 games.
- Consistency / swing: how much a player's score jumps around game to game. Lower is steadier and safer.
- Floor / ceiling: a player's worst / best game in the last 10.
- Heating up / cooling off: scoring well above / below their season average lately.
- Toss-up: projections so close that either is a fine start; Rookie leans to the steadier player.
- Games this week: in weekly leagues, more games means more chances to score, so it can beat a better player.
- Back-to-back: a team playing on two days in a row; stars sometimes rest one of the games.
- Availability: the share of their team's games a player has actually played.
- Value over replacement (VOR): how many more points per game a player scores than the best
  player at his position you could probably still pick up for free.
- Waiver wire: players not on any team in your league, free to add.
- Streaming: picking up a free agent for a week just because his team plays a lot of games.
"""


@dataclass
class CoachReply:
    text: str
    source: str                      # model name, or "template"
    rejected: list = field(default_factory=list)  # (model, reason) for each model that failed


# --- Facts --------------------------------------------------------------------

def build_facts(result: dict, scoring: dict) -> dict:
    """Everything the AI is allowed to know: the engine's result + the scoring rules."""
    return {
        "mode": result.get("mode", "rookie"),
        "pick": result["pick"],
        "verdict": result["verdict"],
        "margin": result["margin"],
        "margin_unit": result.get("margin_unit", "pts per game"),
        "pick_reason": result["pick_reason"],
        "method": result["method"],
        "warnings": result.get("warnings", []),
        "factors": result["factors"],
        "players": result["players"],
        "scoring_per_stat": scoring,
    }


# --- Number check ---------------------------------------------------------------

_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


def _numbers_in(text: str) -> list[float]:
    return [float(n) for n in _NUMBER.findall(text.replace(",", ""))]


def allowed_numbers(facts: dict) -> set[float]:
    """Every number in the facts, plus the obvious ways of saying it."""
    allowed = set(FREE_INTEGERS)
    for n in _numbers_in(json.dumps(facts, ensure_ascii=False)):
        allowed |= {round(abs(n), 1), float(round(abs(n)))}
        if abs(n) <= 1:                         # 0.85 availability → "85%"
            allowed.add(round(abs(n) * 100, 1))
            allowed.add(float(round(abs(n) * 100)))
    return allowed


def unsupported_numbers(text: str, facts: dict) -> list[float]:
    """Numbers in the AI's answer that don't come from the engine."""
    allowed = allowed_numbers(facts)
    return [n for n in _numbers_in(text) if round(abs(n), 1) not in allowed]


# --- Template fallback --------------------------------------------------------------

def template_answer(facts: dict) -> str:
    """The engine's own summary, used when the AI is unavailable."""
    pick = facts["pick"]
    lines = [f"**Start {pick}.** {facts['pick_reason']}"]
    wins = [f for f in facts["factors"] if f["winner"] == pick][:3]
    if wins:
        lines.append(f"Where {pick} has the edge: " + ", ".join(f["factor"].lower() for f in wins) + ".")
    lines += [f"⚠️ {w}" for w in facts["warnings"]]
    return "\n\n".join(lines)


# --- Asking Gemini --------------------------------------------------------------------

def make_client(api_key: str):
    from google import genai
    from google.genai import types
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))


def _prompt(facts: dict, question: str) -> str:
    return f"FACTS:\n{json.dumps(facts, ensure_ascii=False, indent=1)}\n\nQUESTION: {question}"


def ask(facts: dict, question: str = EXPLAIN, client=None, models: list[str] = MODELS) -> CoachReply:
    """Answer a question about this comparison. Never raises; worst case is the template."""
    rejected = []
    if client is not None:
        from google.genai import types
        config = types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.3)
        for model in models:
            try:
                reply = client.models.generate_content(model=model, contents=_prompt(facts, question),
                                                       config=config)
                text = (reply.text or "").strip()
            except Exception as e:  # overloaded, quota, network: just try the next model
                rejected.append((model, f"error: {getattr(e, 'code', '')} {type(e).__name__}".strip()))
                continue
            if not text:
                rejected.append((model, "empty answer"))
                continue
            bad = unsupported_numbers(text, facts)
            if bad:
                rejected.append((model, f"used numbers not in the engine: {bad}"))
                continue
            return CoachReply(text, model, rejected)

    note = "AI coach is offline, so here's the engine's own summary."
    if question != EXPLAIN:
        note = "AI coach is offline and can't answer questions right now. Here's the engine's summary instead."
    return CoachReply(f"_{note}_\n\n{template_answer(facts)}", "template", rejected)
