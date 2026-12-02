"""HerLeague: the web app.

Run locally:
    streamlit run app.py

This file is ONLY the interface. All the math lives in engine/, so the same
logic can be tested on its own and reused by the AI coach.
"""

import pandas as pd
import streamlit as st

from engine.compare import compare_players
from engine.data import load_game_logs, load_players
from engine.scoring import SCORING

st.set_page_config(page_title="HerLeague", page_icon="🏀", layout="wide")

STAT_NAMES = {"PTS": "Points", "REB": "Rebounds", "AST": "Assists",
              "STL": "Steals", "BLK": "Blocks", "TOV": "Turnovers"}

players = load_players()
logs = load_game_logs()

# Dropdown options, best fantasy players first so the obvious names are on top.
ranked = players.sort_values("FPTS", ascending=False)
NAMES = ranked["PLAYER_NAME"].tolist()
LABELS = {r.PLAYER_NAME: f"{r.PLAYER_NAME} ({r.TEAM} · {r.POSITION})" for r in ranked.itertuples()}


def default_index(name: str, fallback: int) -> int:
    return NAMES.index(name) if name in NAMES else fallback


# --- Header ------------------------------------------------------------------

st.title("🏀 HerLeague")
st.markdown("##### You don't have to be a sports expert to be a great fantasy manager.")

tab_compare, tab_players, tab_learn, tab_coach = st.tabs(
    ["⚖️ Compare Players", "📋 All Players", "📚 Learn", "💬 AI Coach"]
)

# --- Compare -----------------------------------------------------------------

with tab_compare:
    st.markdown("Pick two players. We'll tell you who's the better fantasy pick, **and why**.")

    col_a, col_b = st.columns(2)
    name_a = col_a.selectbox("Player 1", NAMES, index=default_index("Luka Dončić", 0),
                             format_func=LABELS.get)
    name_b = col_b.selectbox("Player 2", NAMES, index=default_index("Victor Wembanyama", 1),
                             format_func=LABELS.get)

    if name_a == name_b:
        st.info("Pick two different players to compare.")
        st.stop()

    result = compare_players(name_a, name_b, players, logs)
    a, b = result["players"][name_a], result["players"][name_b]

    # Verdict
    if result["verdict"] == "clear edge":
        st.success(f"### ✅ Start **{result['pick']}**\n{result['pick_reason']}")
    else:
        st.warning(f"### 🤝 Toss-up, slight lean: **{result['pick']}**\n{result['pick_reason']}")

    # Headline numbers for each player
    for col, p in zip(st.columns(2), (a, b)):
        with col.container(border=True):
            st.subheader(p["name"])
            st.caption(f"{p['team']} · {p['position']} · {p['games_played']} games · {p['minutes']} min/game")
            m1, m2, m3 = st.columns(3)
            m1.metric("Projected", f"{p['projection']}", help="Our estimate of fantasy points next game.")
            m2.metric("Season avg", f"{p['season_fpts']}")
            m3.metric("Last 10 avg", f"{p['recent_fpts']}", delta=f"{p['trend']:+} ({p['trend_label']})",
                      help="Compared with their season average.")

    # Factor-by-factor breakdown
    st.markdown("#### How they stack up")
    factor_rows = [{
        "Factor": f["factor"],
        name_a: f[name_a],
        name_b: f[name_b],
        "Edge": f"✅ {f['winner']}" if f["winner"] else "Even",
    } for f in result["factors"]]
    st.dataframe(pd.DataFrame(factor_rows), hide_index=True, width="stretch")

    # Where fantasy points come from: the "aha" moment for beginners
    st.markdown("#### Where their fantasy points come from")
    st.caption("Each stat × its fantasy value. This is why a player who scores fewer real points "
               "can still be the better fantasy pick.")
    breakdown = pd.DataFrame({
        p["name"]: {STAT_NAMES[s]: round(p["season_stats"][s] * w, 1) for s, w in SCORING.items()}
        for p in (a, b)
    })
    left, right = st.columns([3, 2])
    left.bar_chart(breakdown.T, horizontal=True, stack=True)
    right.dataframe(breakdown, width="stretch")

    # Recent games
    st.markdown("#### Last 10 games")
    st.caption("Fantasy points in each recent game, oldest to newest. A flatter line means a steadier player.")
    recent = {}
    for p in (a, b):
        pid = players.loc[players["PLAYER_NAME"] == p["name"], "PLAYER_ID"].iloc[0]
        series = logs[logs["PLAYER_ID"] == pid].sort_values("GAME_DATE")["FPTS"].reset_index(drop=True)
        series.index = series.index + 1
        recent[p["name"]] = series
    recent_df = pd.DataFrame(recent)
    recent_df.index.name = "Game"
    st.line_chart(recent_df)

    with st.expander("📖 What do these terms mean?"):
        st.markdown(f"""
- **Fantasy points**: every stat is worth points: {", ".join(f"{STAT_NAMES[s].lower()} {w:+g}" for s, w in SCORING.items())}.
- **Projected**: our best guess for next game. {result['method']}
- **Consistency**: how much a player's score swings from game to game. Steady players are safer; streaky players can win or lose you a week.
- **Floor / ceiling**: their worst and best game in the last 10.
- **Heating up / cooling off**: playing 3+ fantasy points above or below their season average lately.
""")

# --- All players -------------------------------------------------------------

with tab_players:
    st.markdown("Every player with 5+ games this season. Click a column to sort.")
    query = st.text_input("Search by name or team", placeholder="e.g. Wembanyama or LAL")
    table = ranked[["PLAYER_NAME", "TEAM", "POSITION", "GP", "MIN", "FPTS",
                    "PTS", "REB", "AST", "STL", "BLK", "TOV"]]
    if query:
        mask = (table["PLAYER_NAME"].str.contains(query, case=False)
                | table["TEAM"].str.contains(query, case=False))
        table = table[mask]
    st.dataframe(
        table, hide_index=True, width="stretch", height=600,
        column_config={
            "PLAYER_NAME": "Player", "POSITION": "Pos", "GP": "Games",
            "FPTS": st.column_config.NumberColumn("Fantasy pts", format="%.1f",
                                                  help="Fantasy points per game"),
        },
    )

# --- Coming soon -------------------------------------------------------------

with tab_learn:
    st.info("📚 Fantasy basketball 101 is coming soon: positions, scoring, drafting, and waivers in plain English.")

with tab_coach:
    st.info("💬 Your AI coach is coming soon: ask anything about players, strategy, or fantasy terms.")
