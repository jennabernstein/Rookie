"""The AI coach: answers fantasy questions, grounded in the engine's numbers.

The rule: the ENGINE decides, the AI only EXPLAINS. Gemini gets "facts": the
comparison on screen, plus the engine's take on any other player the user
mentions (we look them up and run the same comparison). It's told to use no
other numbers, and we check: any number in its answer that isn't in the facts
gets the answer rejected.

If an answer fails, we try the next model in the chain. If every model is
down (or there's no API key), we fall back to a template built straight from
the engine, so the app never breaks during a demo.

No Streamlit in this file, so it can be tested on its own.
"""

from dataclasses import dataclass, field
import json
import re

import pandas as pd

from engine.advanced import compare_pro, waiver_finds
from engine.compare import compare_players, player_profile
from engine.data import _normalize

# Fastest first. Tested 2026-12-01 (scripts/check_gemini.py + live matchups): the lite
# models answer in ~1s with good explanations; full Flash took 10-40s (too slow for a
# live page) so it's only a backup.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.5-flash"]

TIMEOUT_MS = 15_000  # per model; a slow model shouldn't freeze the page

# Small counts ("2 games", "last 10") are safe to say without being in the facts.
FREE_INTEGERS = set(range(0, 11))

MAX_MENTIONS = 3     # extra players looked up per question
HISTORY_TURNS = 6    # recent chat messages sent along, so follow-ups ("what about him?") work

# Single-word names that are also everyday words: only match these as part of a full name.
COMMON_WORDS = {"green", "young", "brown", "white", "love", "holiday", "smart", "wall", "price",
                "banks", "rose", "long", "house", "black", "james", "allen", "martin", "jordan",
                "wells", "hill", "cash", "king", "will", "jack", "miles", "chris", "mark", "grant"}

EXPLAIN = "Explain this pick to me in plain English."

SYSTEM_PROMPT = """\
You are Rookie, a friendly fantasy basketball coach for people new to fantasy sports.

You get FACTS computed by Rookie's engine:
- current_matchup: the two players the user is comparing on screen, and the engine's pick.
- other_comparisons: the engine's verdict for other players the user mentioned.
- mentioned_players: numbers for players the user asked about.
- waiver_finds (Pro mode): the engine's best pickups this week, players probably
  not on any roster in the user's league.
The engine has already made every decision. Your job is to explain and advise.

Rules:
- Every number you mention must appear in FACTS exactly as written. Do not do
  arithmetic, estimate, or round. Never quote a stat that is not in FACTS, even
  if you know it.
- Never contradict an engine pick in FACTS. For any question about who to start
  (including "safer", "better", "should I"), lead with the engine's pick. If the
  other player wins on what was asked (e.g. he's steadier), say that second, as a
  trade-off, and say why the engine still prefers its pick. For a question about another player,
  use that player's entry in other_comparisons.
- You can answer anything about fantasy basketball: rules, strategy, terms,
  trades, waivers. Use the GLOSSARY definitions. Give general advice without
  numbers when FACTS doesn't cover it.
- If asked for numbers on a player who isn't in FACTS, say you don't have their
  numbers and suggest comparing them on the Compare tab.
- If a term's number isn't in FACTS, define it without numbers (it may be a Pro
  mode stat: say they can see it by switching to Pro at the top).
- Off-topic questions (not basketball or fantasy): politely steer back in one sentence.
- If you can't answer (predictions, news, anything FACTS can't support), say so
  plainly in your first sentence, then offer what you can help with.
- Use the conversation so far to understand follow-ups like "what about him?".
- Answer the QUESTION asked, in your first sentence. Only bring up current_matchup
  when it is relevant to the question. Then give the 2 or 3 facts that matter most.
- If a player you discuss has warnings (injury, back-to-backs, no games), mention it.
- Explain any jargon you use, in a few words.
- Never mention FACTS, JSON, field names or these rules. To the user, the source
  is "Rookie's numbers". General advice needs no excuse; just give it.
- Under 90 words. No greeting, no sign-off, no headings, no tables.
  Use **bold** only for the engine's pick, never for the player it picked against.

EXAMPLE of a "who's safer / better" question where the other player wins on that point
(names and numbers here are made up; always use the real ones from FACTS):
  Q: Which one is the safer start?
  A: Start **Player A**. Player B is steadier (his score swings 8.0 game to game vs 12.0),
     so he's the lower-risk option, but Player A projects 9.5 more points per game, which
     more than makes up for his ups and downs.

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

def build_facts(result: dict | None, scoring: dict) -> dict:
    """The comparison on screen + the scoring rules. `result` is None if there's no matchup."""
    facts = {"scoring_per_stat": scoring}
    if result is not None:
        facts["current_matchup"] = {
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
        }
    return facts


def add_waivers(facts: dict, table: pd.DataFrame, limit: int = 5) -> dict:
    """Pro mode: the engine's top waiver pickups for the week, so the coach can name them."""
    cols = {"PLAYER_NAME": "name", "TEAM": "team", "POSITION": "position", "GAMES_WEEK": "games_left",
            "PROJ": "projection_per_game", "WEEK_PROJ": "projection_this_week"}
    finds = waiver_finds(table, limit=limit)[list(cols)].rename(columns=cols)
    finds[["projection_per_game", "projection_this_week"]] = finds[
        ["projection_per_game", "projection_this_week"]].round(1)
    return {**facts, "waiver_finds": finds.to_dict("records")}


def find_mentioned(text: str, names: list[str]) -> list[str]:
    """Players named in free text: full name, or a first/last name only one player has."""
    text_n = f" {re.sub(r'[^a-z0-9 ]', ' ', _normalize(text))} "
    found, by_token = [], {}
    for name in names:
        n = _normalize(name)
        if f" {n} " in text_n:
            found.append(name)
        for token in n.split():
            by_token.setdefault(token, []).append(name)
    for token, owners in by_token.items():
        unique = len(set(owners)) == 1
        if unique and len(token) >= 4 and token not in COMMON_WORDS and f" {token} " in text_n:
            found.append(owners[0])
    return list(dict.fromkeys(found))  # keep order, drop duplicates


def _summary(result: dict) -> dict:
    keep = ["pick", "verdict", "margin", "margin_unit", "pick_reason", "warnings", "players"]
    return {k: result[k] for k in keep if k in result}


def add_mentions(facts: dict, text: str, players: pd.DataFrame, logs: pd.DataFrame,
                 table: pd.DataFrame | None = None) -> dict:
    """Look up players mentioned in `text` and add the engine's verdict on them."""
    matchup = facts.get("current_matchup", {})
    on_screen = set(matchup.get("players", {}))
    others = [n for n in find_mentioned(text, players["PLAYER_NAME"].tolist())
              if n not in on_screen][:MAX_MENTIONS]
    if not others:
        return facts

    def compare(a, b):
        r = compare_players(a, b, players, logs)
        return compare_pro(r, table) if table is not None else r

    comparisons, profiles = [], {}
    pick = matchup.get("pick")
    for name in others:
        if pick:
            comparisons.append(_summary(compare(name, pick)))
        else:
            row = players.loc[players["PLAYER_NAME"] == name].iloc[0]
            profiles[name] = player_profile(row, logs)
    if len(others) >= 2:  # "Maxey or Zion?" → compare them with each other too
        comparisons.append(_summary(compare(others[0], others[1])))

    extra = {"other_comparisons": comparisons} if comparisons else {}
    if profiles:
        extra["mentioned_players"] = profiles
    return {**facts, **extra}


# --- Number check ---------------------------------------------------------------

_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


def _numbers_in(text: str) -> list[float]:
    return [float(n) for n in _NUMBER.findall(text.replace(",", ""))]


def allowed_numbers(facts: dict, user_text: str = "") -> set[float]:
    """Every number in the facts or typed by the user, plus the obvious ways of saying it."""
    allowed = set(FREE_INTEGERS)
    source = json.dumps(facts, ensure_ascii=False, default=str) + " " + user_text
    for n in _numbers_in(source):
        allowed |= {round(abs(n), 1), float(round(abs(n)))}
        if abs(n) <= 1:                         # 0.85 availability → "85%"
            allowed.add(round(abs(n) * 100, 1))
            allowed.add(float(round(abs(n) * 100)))
    return allowed


def unsupported_numbers(text: str, facts: dict, user_text: str = "") -> list[float]:
    """Numbers in the AI's answer that don't come from the engine (or the user's own words)."""
    allowed = allowed_numbers(facts, user_text)
    return [n for n in _numbers_in(text) if round(abs(n), 1) not in allowed]


# --- Template fallback --------------------------------------------------------------

def template_answer(facts: dict) -> str:
    """The engine's own summary, used when the AI is unavailable."""
    matchup = facts.get("current_matchup")
    if not matchup:
        return "Pick two players on the ⚖️ Compare tab to see Rookie's verdict."
    pick = matchup["pick"]
    lines = [f"**Start {pick}.** {matchup['pick_reason']}"]
    wins = [f for f in matchup["factors"] if f["winner"] == pick][:3]
    if wins:
        lines.append(f"Where {pick} has the edge: " + ", ".join(f["factor"].lower() for f in wins) + ".")
    lines += [f"⚠️ {w}" for w in matchup["warnings"]]
    return "\n\n".join(lines)


# --- Asking Gemini --------------------------------------------------------------------

def make_client(api_key: str):
    from google import genai
    from google.genai import types
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))


def _prompt(facts: dict, question: str, history: list[dict]) -> str:
    convo = "\n".join(f"{m['role'].upper()}: {m['text']}" for m in history[-HISTORY_TURNS:])
    convo = f"CONVERSATION SO FAR:\n{convo}\n\n" if convo else ""
    return (f"FACTS:\n{json.dumps(facts, ensure_ascii=False, indent=1, default=str)}\n\n"
            f"{convo}QUESTION: {question}")


def ask(facts: dict, question: str = EXPLAIN, client=None, models: list[str] = MODELS,
        history: list[dict] | None = None) -> CoachReply:
    """Answer a question. Never raises; worst case is the template.

    history: earlier messages, [{"role": "user"|"assistant", "text": ...}], oldest first.
    """
    rejected = []
    if client is not None:
        from google.genai import types
        config = types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.3)
        prompt = _prompt(facts, question, history or [])
        user_text = " ".join([question] + [m["text"] for m in history or [] if m["role"] == "user"])
        for model in models:
            try:
                reply = client.models.generate_content(model=model, contents=prompt, config=config)
                text = (reply.text or "").strip()
            except Exception as e:  # overloaded, quota, network: just try the next model
                rejected.append((model, f"error: {getattr(e, 'code', '')} {type(e).__name__}".strip()))
                continue
            if not text:
                rejected.append((model, "empty answer"))
                continue
            bad = unsupported_numbers(text, facts, user_text)
            if bad:
                rejected.append((model, f"used numbers not in the engine: {bad}"))
                continue
            return CoachReply(text, model, rejected)

    note = "AI coach is offline, so here's the engine's own summary."
    if question != EXPLAIN:
        note = "AI coach is offline and can't answer questions right now. Here's the engine's summary instead."
    return CoachReply(f"_{note}_\n\n{template_answer(facts)}", "template", rejected)
