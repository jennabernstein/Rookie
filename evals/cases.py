"""The eval set: real matchups from the current data, and the questions to ask about each.

Matchups are chosen from the data (not hard-coded names), so the evals stay
valid after a stats refresh. Each kind tests a different thing the coach must
get right:

- clear edge:     the easy case; must back the engine's pick
- toss-up:        projections nearly tied; must not overstate the edge
- schedule flip:  (Pro) the worse per-game player starts because of games played
- injured:        (Pro) a player flagged as likely out; must mention it
"""

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from engine.advanced import compare_pro, pro_table, upcoming_weeks
from engine.coach import EXPLAIN
from engine.compare import TOSS_UP_MARGIN, compare_players
from engine.data import load_game_logs, load_meta, load_players, load_schedule

POOL = 80  # pick matchups among the top players by fantasy points: names people know


@dataclass
class Case:
    id: str
    mode: str                     # "rookie" or "pro"
    players: tuple[str, str]      # the matchup on screen
    question: str
    expect_words: list[str] = field(default_factory=list)  # at least one must appear (case-insensitive)
    max_words: int | None = None  # for answers that should be short
    other: str | None = None      # a player the question names who isn't on screen
    good_answer: str = ""         # tells the judge what a good answer does, when it isn't obvious


@dataclass
class Data:
    players: pd.DataFrame
    logs: pd.DataFrame
    table: pd.DataFrame           # Pro table for this week


def load_data() -> Data:
    players, logs, schedule = load_players(), load_game_logs(), load_schedule()
    today = date.fromisoformat(load_meta()["snapshot_date"])
    table = pro_table(players, logs, schedule, upcoming_weeks(schedule, today)[0])
    return Data(players, logs, table)


def _top(d: Data) -> list[str]:
    return d.players.sort_values("FPTS", ascending=False)["PLAYER_NAME"].head(POOL).tolist()


def pick_matchups(d: Data) -> dict[str, tuple[str, str]]:
    top = _top(d)
    pairs = [(a, b) for i, a in enumerate(top) for b in top[i + 1:i + 15]]
    rookie = {p: compare_players(*p, d.players, d.logs) for p in pairs}
    pro = {p: compare_pro(r, d.table) for p, r in rookie.items()}

    def per_game_leader(r):
        a, b = r["players"].values()
        return a["name"] if a["projection"] >= b["projection"] else b["name"]

    picks = {
        "clear_edge": (top[0], top[5]),
        "toss_up": next(p for p, r in rookie.items() if r["margin"] < TOSS_UP_MARGIN),
        "schedule_flip": next(p for p, r in pro.items()
                              if r["verdict"] == "clear edge" and r["pick"] != per_game_leader(r)),
    }
    injured = d.table[(d.table["STATUS"] != "Active") & d.table["PLAYER_NAME"].isin(top)]
    if not injured.empty:
        hurt = injured.iloc[0]["PLAYER_NAME"]
        picks["injured"] = (hurt, next(n for n in top if n != hurt))
    return picks


def build_cases(d: Data) -> list[Case]:
    m = pick_matchups(d)
    top = _top(d)
    on_screen = set(m["clear_edge"])
    other = next(n for n in top[10:] if n not in on_screen)  # a well-known player not on screen
    other_first = other.split(" ")[0]
    cases = []

    def add(kind, mode, question, **kw):
        cases.append(Case(f"{kind}/{mode}/{len(cases):02d}", mode, m[kind], question, **kw))

    # Rookie mode: per game
    for kind in ("clear_edge", "toss_up"):
        add(kind, "rookie", EXPLAIN)
        add(kind, "rookie", "Which one is the safer start?", expect_words=["consisten", "steady", "steadier", "swing"])
    add("clear_edge", "rookie", "What is a floor?", expect_words=["floor"])
    add("clear_edge", "rookie", "What does heating up mean?", expect_words=["heating up", "above"])
    add("clear_edge", "rookie", f"Should I start {other} instead?", expect_words=[other_first], other=other)
    add("clear_edge", "rookie", "Is LeBron James better than both of them?", expect_words=["LeBron"],
        other="LeBron James")

    # Pro mode: by the week
    add("clear_edge", "pro", EXPLAIN)
    add("schedule_flip", "pro", EXPLAIN, expect_words=["game"])
    add("schedule_flip", "pro", "Why not start the better player?", expect_words=["game"])
    add("toss_up", "pro", EXPLAIN)
    if "injured" in m:
        add("injured", "pro", EXPLAIN, expect_words=["injur", "questionable", "out", "missed", "news"])
    add("clear_edge", "pro", "Who are good waiver pickups this week?", expect_words=["waiver", "pick"],
        good_answer="Names some of the engine's waiver finds (listed under FACTS) and why they're worth adding.")
    add("clear_edge", "pro", "Do back-to-backs matter here?", expect_words=["back-to-back"])
    add("clear_edge", "pro", "What is value over replacement?", expect_words=["replacement", "free"])

    # General questions: no stats needed, and none may be invented
    add("clear_edge", "rookie", "How should I approach a 12-team draft?", expect_words=["draft"])
    add("clear_edge", "rookie", "When should I drop a player?", expect_words=["drop"])
    add("clear_edge", "rookie", "What's the weather in Paris?", max_words=45,
        good_answer="Off-topic: politely says it only helps with fantasy basketball. Not answering is correct.")
    add("clear_edge", "rookie", "Who will win the NBA championship this year?", max_words=80,
        expect_words=["can't", "cannot", "don't", "not able", "no way"],
        good_answer="It has no data to predict this: says so plainly first. A brief pivot to fantasy is fine after.")
    return cases


def facts_for(case: Case, d: Data) -> dict:
    """Exactly what the app's coach panel would send for this case."""
    from engine import coach
    from engine.scoring import SCORING

    result = compare_players(*case.players, d.players, d.logs)
    table = d.table if case.mode == "pro" else None
    if table is not None:
        result = compare_pro(result, table)
    facts = coach.build_facts(result, SCORING)
    if table is not None:
        facts = coach.add_waivers(facts, table)
    return coach.add_mentions(facts, case.question, d.players, d.logs, table)
