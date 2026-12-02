"""The Learn tab: fantasy basketball in plain English.

Short lessons, each with a "try it" moment that uses the same engine as the
rest of the app, so what you learn here matches what the app recommends.
"""

import pandas as pd
import streamlit as st

from engine.scoring import SCORING, fantasy_points
from ui.components import section

STAT_NAMES = {"PTS": "Points", "REB": "Rebounds", "AST": "Assists",
              "STL": "Steals", "BLK": "Blocks", "TOV": "Turnovers"}


def _basics():
    st.markdown("""
**Fantasy basketball is a game where you manage a team of real NBA players.**

1. You join a **league** with friends, coworkers, or strangers (usually 8–12 teams).
2. Everyone **drafts** a roster of real players. Each player can only be on one team in your league.
3. When your players play real NBA games, their stats earn **fantasy points** for you.
4. Each week you face one other team **head-to-head**. Whoever's players score more that week wins.
5. The best records make the **playoffs** at the end of the season.

You don't need to know every player. You need to know **what earns points**, and **who's going to play**.
That's what the rest of these lessons (and this app) are for.
""")


def _scoring():
    st.markdown("Every stat a player records is worth a set number of fantasy points. "
                "Here's a common setup:")
    st.dataframe(pd.DataFrame([{"Stat": STAT_NAMES[s], "Fantasy points each": w} for s, w in SCORING.items()]),
                 hide_index=True)
    st.markdown("**Try it:** type in a stat line and watch the fantasy points add up.")
    cols = st.columns(6)
    defaults = {"PTS": 25, "REB": 8, "AST": 6, "STL": 1, "BLK": 1, "TOV": 3}
    line = {s: cols[i].number_input(STAT_NAMES[s], min_value=0, max_value=100, value=defaults[s],
                                    key=f"learn_calc_{s}")
            for i, s in enumerate(SCORING)}
    total = fantasy_points(pd.Series(line))
    parts = " + ".join(f"{line[s]}×{w:g}" for s, w in SCORING.items() if line[s])
    st.success(f"**{total:g} fantasy points**  \n{parts}")
    st.info("💡 **Notice:** steals and blocks are worth 3× a point. A big man who blocks 4 shots "
            "earns as much from blocks as from 12 points of scoring. That's why the best fantasy "
            "players aren't always the best scorers.")


def _positions():
    st.markdown("""
Every player is listed at one or more positions:

| Position | Who they are | What they usually give you |
|---|---|---|
| **G** (Guard) | Ball handlers and shooters | Points, assists, 3-pointers, steals |
| **F** (Forward) | All-around wings | A bit of everything |
| **C** (Center) | Tall players near the basket | Rebounds, blocks |

Your **starting lineup** has slots to fill, for example: G, G, F, F, C, plus **UTIL**
("utility": any position). The rest of your roster sits on the **bench** and doesn't score.

💡 **Multi-position players are valuable.** Someone listed as **F-C** can fill a forward *or*
center slot, which makes setting your lineup much easier when someone's injured.
""")


def _weekly():
    st.markdown("""
This is the lesson most beginners never hear, and it changes everything.

Matchups are usually decided over a **week** (Monday to Sunday). But NBA teams don't play the same
number of games each week: some play **2**, some play **4**. Every game is another chance to score.
""")
    st.markdown("**Try it:** who helps your team more this week?")
    c1, c2 = st.columns(2)
    with c1:
        a_ppg = st.slider("Star: fantasy points per game", 20, 70, 50, key="learn_a_ppg")
        a_games = st.slider("Star: games this week", 1, 4, 2, key="learn_a_g")
    with c2:
        b_ppg = st.slider("Solid starter: fantasy points per game", 20, 70, 35, key="learn_b_ppg")
        b_games = st.slider("Solid starter: games this week", 1, 4, 4, key="learn_b_g")
    a_total, b_total = a_ppg * a_games, b_ppg * b_games
    winner = "the star" if a_total > b_total else "the solid starter" if b_total > a_total else "neither, it's a tie"
    st.success(f"Star: {a_ppg} × {a_games} = **{a_total}**  ·  Solid starter: {b_ppg} × {b_games} = "
               f"**{b_total}** → **{winner}** wins the week.")
    st.info("💡 Turn on **Pro mode** at the top of the app and Rookie does this math for every player, "
            "using the real NBA schedule.")


def _availability():
    st.markdown("""
A player only scores if he plays. Three things to watch:

- **Injuries.** An injured player scores zero. Check the news before your lineup locks.
- **Rest days.** Stars often sit out one game of a **back-to-back** (games on two days in a row).
- **Minutes.** Fantasy points come from playing time. If a starter gets hurt, his backup's minutes
  (and fantasy value) can jump overnight.

💡 **Pro mode flags these for you:** it counts back-to-backs, tracks how often each player actually
suits up, and warns you when someone has missed several games in a row.
""")


def _waivers():
    st.markdown("""
Players nobody drafted sit on the **waiver wire**, a free agent pool anyone in your league can claim.

- **Waivers:** after a player is dropped, there's usually a short waiting period, then claims are
  awarded by priority (often worst record first).
- **Streaming:** a strategy where you keep one or two roster spots for rotating pickups: grab a
  free agent whose team plays **4 games this week**, then swap him out next week. Free extra games!
- **Don't panic-drop.** One bad game from a good player is normal. Look at the last 10 games, not
  last night.

💡 **Pro mode's "Waiver wire finds"** lists players who probably aren't rostered in a 12-team league,
ranked by what they'll score *this week*.
""")


def _draft():
    st.markdown("""
In the draft, teams take turns picking players. The big idea: **value over replacement**.

Don't ask *"who's the best player?"* Ask *"how much better is he than what I could get later,
or for free?"* If there are 20 good centers and only 5 good guards, a slightly worse guard can
be the smarter pick, because you can still find a decent center in a later round.

**Beginner draft tips:**
- Draft players who play a lot of **minutes** and rarely miss games.
- Grab some **multi-position** players for flexibility.
- Don't draft based on name recognition. Check their fantasy points, not their highlight reels.
""")


def _formats():
    st.markdown("""
There are two main kinds of fantasy basketball leagues:

| | **Points leagues** | **Category leagues** |
|---|---|---|
| How you win | Total fantasy points for the week | Win the most of ~9 stat categories (points, rebounds, assists, steals, blocks, 3s, FG%, FT%, turnovers) |
| What matters | Overall production | Balance, or deliberately giving up ("punting") a category to dominate others |
| Good for | Beginners (one number to watch) | Strategy lovers |

**Rookie currently supports points leagues.** In Pro mode you can switch between common scoring
styles, because every platform (ESPN, Yahoo, Sleeper…) weights stats differently. Always check
your own league's settings.
""")


def _glossary():
    terms = {
        "ADP": "Average draft position: where a player usually gets picked.",
        "Back-to-back": "A team playing on two days in a row. Stars sometimes rest one.",
        "Bench": "Roster spots that don't score. Your backups.",
        "Ceiling / floor": "A player's best-case and worst-case games.",
        "DNP": "Did not play.",
        "Handcuff": "The backup to an important player, held in case of injury.",
        "Lock": "When your lineup can no longer be changed (usually at tip-off).",
        "Punt": "In category leagues, ignoring one stat on purpose to win the others.",
        "Sleeper": "An under-the-radar player who outperforms expectations.",
        "Streaming": "Repeatedly picking up free agents for their games this week.",
        "UTIL": "Utility slot: any position can play there.",
        "VOR": "Value over replacement: points above the best free agent at that position.",
        "Waiver wire": "The pool of unrostered players anyone can claim.",
    }
    st.dataframe(pd.DataFrame([{"Term": k, "Meaning": v} for k, v in terms.items()]),
                 hide_index=True, width="stretch")


def _quiz():
    st.markdown("Three quick questions. No pressure, nobody's watching. 😉")
    questions = [
        ("Player A averages 30 fantasy points and plays 4 games this week. Player B averages 45 and "
         "plays 2. Who scores more this week?",
         ["Player A", "Player B", "They tie"], "Player A",
         "A: 30 × 4 = 120. B: 45 × 2 = 90. More games beat a better average."),
        ("In the scoring above, which is worth more: 1 block or 2 points?",
         ["1 block", "2 points", "Same"], "1 block",
         "A block is worth 3 fantasy points; 2 points are worth 2."),
        ("Your star is listed as having missed his team's last 3 games. What should you do?",
         ["Start him anyway, he's a star", "Check injury news before your lineup locks", "Drop him immediately"],
         "Check injury news before your lineup locks",
         "He may be injured, but don't panic-drop a star; find out first."),
    ]
    score = 0
    for i, (q, options, answer, why) in enumerate(questions, 1):
        choice = st.radio(f"**{i}. {q}**", options, index=None, key=f"quiz_{i}")
        if choice is not None:
            if choice == answer:
                score += 1
                st.success(f"✅ Correct! {why}")
            else:
                st.error(f"Not quite. {why}")
    if all(st.session_state.get(f"quiz_{i}") is not None for i in range(1, len(questions) + 1)):
        st.markdown(f"### You got {score}/{len(questions)}. " +
                    ("You're ready for Pro mode. 🏆" if score == len(questions) else "Nice work. Every pro was a rookie once."))


LESSONS = {
    "1 · What is fantasy basketball?": _basics,
    "2 · How scoring works": _scoring,
    "3 · Positions & your lineup": _positions,
    "4 · Why games per week matter": _weekly,
    "5 · Injuries, rest & minutes": _availability,
    "6 · Waivers & streaming": _waivers,
    "7 · Drafting smart": _draft,
    "8 · Points vs category leagues": _formats,
    "9 · Glossary": _glossary,
    "✏️ Quick quiz": _quiz,
}


def render() -> None:
    section("Fantasy basketball 101", "Short lessons in plain English. Start at 1, or jump to what you need.")
    nav, body = st.columns([1, 3], gap="large")
    with nav:
        lesson = st.radio("Lesson", list(LESSONS), label_visibility="collapsed", key="learn_lesson")
    with body:
        st.markdown(f"### {lesson.split(' · ', 1)[-1]}")
        LESSONS[lesson]()
