"""Rookie: the web app.

Run locally:
    streamlit run app.py

This file is the page LAYOUT only. The math lives in engine/ (testable on its
own, reused by the AI coach), and the look-and-feel lives in ui/components.py.
"""

import pandas as pd
import streamlit as st

from engine.compare import compare_players
from engine.data import load_game_logs, load_players
from engine.scoring import SCORING
from ui import components as ui

st.set_page_config(page_title="Rookie · Fantasy basketball, explained", page_icon="🏀", layout="wide")
ui.inject_css()

STAT_NAMES = {"PTS": "Points", "REB": "Rebounds", "AST": "Assists",
              "STL": "Steals", "BLK": "Blocks", "TOV": "Turnovers"}

players = load_players()
logs = load_game_logs()

# Dropdown options, best fantasy players first so the obvious names are on top.
ranked = players.sort_values("FPTS", ascending=False)
NAMES = ranked["PLAYER_NAME"].tolist()
LABELS = {r.PLAYER_NAME: f"{r.PLAYER_NAME} ({r.TEAM} · {r.POSITION})" for r in ranked.itertuples()}
IDS = dict(zip(players["PLAYER_NAME"], players["PLAYER_ID"]))


def default_index(name: str, fallback: int) -> int:
    return NAMES.index(name) if name in NAMES else fallback


ui.hero()

tab_compare, tab_players, tab_learn, tab_coach = st.tabs(
    ["⚖️  Compare", "📋  All Players", "📚  Learn", "💬  AI Coach"]
)

# --- Compare -----------------------------------------------------------------

with tab_compare:
    col_a, col_b = st.columns(2)
    name_a = col_a.selectbox("🟠 Player 1", NAMES, index=default_index("Luka Dončić", 0),
                             format_func=LABELS.get)
    name_b = col_b.selectbox("🔵 Player 2", NAMES, index=default_index("Victor Wembanyama", 1),
                             format_func=LABELS.get)

    if name_a == name_b:
        st.info("Pick two different players to compare.")
        st.stop()

    result = compare_players(name_a, name_b, players, logs)
    a, b = result["players"][name_a], result["players"][name_b]
    pick_color = ui.COLOR_A if result["pick"] == name_a else ui.COLOR_B

    ui.verdict_banner(result, pick_color)

    card_a, card_b = st.columns(2, gap="medium")
    with card_a:
        ui.player_card(a, IDS[name_a], ui.COLOR_A, is_pick=result["pick"] == name_a)
    with card_b:
        ui.player_card(b, IDS[name_b], ui.COLOR_B, is_pick=result["pick"] == name_b)

    ui.section("Tale of the tape", "Head-to-head on every factor. The winner of each row is lit up.")
    ui.tale_of_the_tape(result, name_a, name_b)

    ui.section("Where the fantasy points come from",
               "Each stat × its fantasy value. This is why a player who scores fewer real points "
               "can still be the better fantasy pick.")
    breakdown = pd.DataFrame({
        p["name"]: {STAT_NAMES[s]: round(p["season_stats"][s] * w, 1) for s, w in SCORING.items()}
        for p in (a, b)
    })
    st.altair_chart(ui.points_breakdown_chart(breakdown, name_a, name_b), width="stretch")

    ui.section("Last 10 games", "Fantasy points in each recent game. A flatter line means a steadier player.")
    recent = {}
    for p in (a, b):
        games = logs[logs["PLAYER_ID"] == IDS[p["name"]]].sort_values("GAME_DATE")["FPTS"]
        recent[p["name"]] = games.reset_index(drop=True).set_axis(range(1, len(games) + 1))
    recent_df = pd.DataFrame(recent).rename_axis("Game")
    st.altair_chart(ui.recent_games_chart(recent_df, name_a, name_b), width="stretch")

    with st.expander("📖  New to this? What these terms mean"):
        st.markdown(f"""
- **Fantasy points**: every stat is worth points: {", ".join(f"{STAT_NAMES[s].lower()} {w:+g}" for s, w in SCORING.items())}.
- **Projected**: our best guess for next game. {result['method']}
- **Consistency**: how much a player's score swings from game to game. Steady players are safer; streaky players can win or lose you a week.
- **Floor / ceiling**: their worst and best game in the last 10.
- **Heating up / cooling off**: playing 3+ fantasy points above or below their season average lately.
""")

# --- All players -------------------------------------------------------------

with tab_players:
    ui.section("Every player, ranked", "Players with 5+ games this season. Click a column to sort.")
    query = st.text_input("Search by name or team", placeholder="e.g. Wembanyama or LAL",
                          label_visibility="collapsed")
    table = ranked.assign(PHOTO=ranked["PLAYER_ID"].map(ui.HEADSHOT_URL.format))[
        ["PHOTO", "PLAYER_NAME", "TEAM", "POSITION", "GP", "MIN", "FPTS",
         "PTS", "REB", "AST", "STL", "BLK", "TOV"]]
    if query:
        mask = (table["PLAYER_NAME"].str.contains(query, case=False, regex=False)
                | table["TEAM"].str.contains(query, case=False, regex=False))
        table = table[mask]
    st.dataframe(
        table, hide_index=True, width="stretch", height=640, row_height=48,
        column_config={
            "PHOTO": st.column_config.ImageColumn("", width="small"),
            "PLAYER_NAME": "Player", "TEAM": "Team", "POSITION": "Pos", "GP": "Games",
            **{c: st.column_config.NumberColumn(c.title() if c == "MIN" else c, format="%.1f")
               for c in ["MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV"]},
            "FPTS": st.column_config.ProgressColumn(
                "Fantasy pts / game", format="%.1f", min_value=0,
                max_value=float(players["FPTS"].max()), help="Fantasy points per game"),
        },
    )

# --- Coming soon -------------------------------------------------------------

with tab_learn:
    st.info("📚 Fantasy basketball 101 is coming soon: positions, scoring, drafting, and waivers in plain English.")

with tab_coach:
    st.info("💬 Your AI coach is coming soon: ask anything about players, strategy, or fantasy terms.")
