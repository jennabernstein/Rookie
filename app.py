"""Rookie: the web app.

Run locally:
    streamlit run app.py

This file is the page LAYOUT only. The math lives in engine/ (testable on its
own, reused by the AI coach), and the look-and-feel lives in ui/.
"""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from engine.advanced import DEFAULT_TEAMS, compare_pro, pro_table, upcoming_weeks, waiver_finds
from engine.compare import compare_players
from engine.data import load_game_logs, load_meta, load_players, load_schedule
from engine.scoring import SCORING, SCORING_PRESETS, add_fantasy_points
from engine.coach import build_facts
from ui import coach as coach_ui
from ui import components as ui
from ui import learn

st.set_page_config(page_title="Rookie · Fantasy basketball, explained", page_icon="🏀", layout="wide")
ui.inject_css()

STAT_NAMES = {"PTS": "Points", "REB": "Rebounds", "AST": "Assists", "STL": "Steals",
              "BLK": "Blocks", "TOV": "Turnovers", "FG3M": "3-pointers", "FGM": "Shots made",
              "FGA": "Shots taken", "FTM": "Free throws made", "FTA": "Free throws taken"}

META = load_meta()
TODAY = date.fromisoformat(META["snapshot_date"])  # "today" = when the data was pulled


@st.cache_data(show_spinner=False)
def scored_data(scoring_items: tuple, monday: date, teams: int):
    """Players, logs and the Pro table under one scoring system (cached per setting)."""
    scoring = dict(scoring_items)
    players = add_fantasy_points(load_players(), scoring)
    logs = add_fantasy_points(load_game_logs(), scoring)
    table = pro_table(players, logs, load_schedule(), monday, teams=teams)
    return players, logs, table


def week_label(monday: date) -> str:
    sunday = monday + timedelta(days=6)
    prefix = "This week" if monday <= TODAY <= sunday else "Week of"
    return f"{prefix} · {monday:%b} {monday.day} – {sunday:%b} {sunday.day}"


# --- Header + mode ----------------------------------------------------------------

# The coach panel docks to the right edge of the window (see ui/coach.py); the page
# makes room for it while it's open and takes the full width when it's closed.
main = st.container()

with main:
    ui.hero()

    # Mode gets its own row so it never gets squeezed (the coach panel takes room on the right).
    mode = st.segmented_control(
        "Mode", ["🌱 Rookie", "🏆 Pro"], default="🌱 Rookie", key="mode",
        help="Rookie: simple per-game comparisons. Pro: weekly schedule, injuries, value over "
             "replacement, and your league's scoring.") or "🌱 Rookie"
    pro = mode == "🏆 Pro"

    weeks = upcoming_weeks(load_schedule(), TODAY)
    if pro:
        setting_cols = st.columns([1.5, 1.3, 0.9])
        preset_name = setting_cols[0].selectbox("Scoring style", list(SCORING_PRESETS), key="preset")
        monday = setting_cols[1].selectbox("Week", weeks, format_func=week_label, key="week")
        teams = setting_cols[2].number_input("League size", 6, 20, DEFAULT_TEAMS, key="teams",
                                             help="Teams in your league. Used to guess who's on the waiver wire.")
        scoring = dict(SCORING_PRESETS[preset_name])
        with st.expander("✏️ Edit scoring to match your league exactly"):
            cols = st.columns(len(scoring))
            for col, (stat, weight) in zip(cols, list(scoring.items())):
                scoring[stat] = col.number_input(STAT_NAMES[stat], value=float(weight), step=0.5,
                                                 key=f"w_{preset_name}_{stat}")
    else:
        scoring, monday, teams = dict(SCORING), weeks[0], DEFAULT_TEAMS

    players, logs, table = scored_data(tuple(scoring.items()), monday, int(teams))
    st.caption(f"📊 NBA stats through {TODAY:%b} {TODAY.day}, {TODAY.year} · {len(players)} players")

    ranked = players.sort_values("FPTS", ascending=False)
    NAMES = ranked["PLAYER_NAME"].tolist()
    LABELS = {r.PLAYER_NAME: f"{r.PLAYER_NAME} ({r.TEAM} · {r.POSITION})" for r in ranked.itertuples()}
    IDS = dict(zip(players["PLAYER_NAME"], players["PLAYER_ID"]))


    def default_index(name: str, fallback: int) -> int:
        return NAMES.index(name) if name in NAMES else fallback


    tab_compare, tab_players, tab_learn = st.tabs(["⚖️  Compare", "📋  All Players", "📚  Learn"])

    # --- Compare -----------------------------------------------------------------

    with tab_compare:
        col_a, col_b = st.columns(2)
        name_a = col_a.selectbox("🟠 Player 1", NAMES, index=default_index("Luka Dončić", 0),
                                 format_func=LABELS.get, key="player_a")
        name_b = col_b.selectbox("🔵 Player 2", NAMES, index=default_index("Victor Wembanyama", 1),
                                 format_func=LABELS.get, key="player_b")

        facts = build_facts(None, scoring)  # what the coach panel can see
        if name_a == name_b:
            st.info("Pick two different players to compare.")
        else:
            result = compare_players(name_a, name_b, players, logs)
            if pro:
                result = compare_pro(result, table)
            a, b = result["players"][name_a], result["players"][name_b]
            pick_color = ui.COLOR_A if result["pick"] == name_a else ui.COLOR_B

            ui.verdict_banner(result, pick_color)
            for w in result.get("warnings", []):
                st.warning(w, icon="⚠️")
            facts = build_facts(result, scoring)
            coach_ui.coach_take(facts)

            card_a, card_b = st.columns(2, gap="medium")
            with card_a:
                ui.player_card(a, IDS[name_a], ui.COLOR_A, is_pick=result["pick"] == name_a, pro=pro)
            with card_b:
                ui.player_card(b, IDS[name_b], ui.COLOR_B, is_pick=result["pick"] == name_b, pro=pro)

            ui.section("Tale of the tape", "Head-to-head on every factor. The winner of each row is lit up.")
            ui.tale_of_the_tape(result, name_a, name_b)

            ui.section("Where the fantasy points come from",
                       "Each stat × its fantasy value, per game. This is why a player who scores fewer "
                       "real points can still be the better fantasy pick.")
            rows = players.set_index("PLAYER_NAME")
            breakdown = pd.DataFrame({
                n: {STAT_NAMES[s]: round(float(rows.loc[n, s]) * w, 1) for s, w in scoring.items()}
                for n in (name_a, name_b)
            })
            st.altair_chart(ui.points_breakdown_chart(breakdown, name_a, name_b), width="stretch")

            ui.section("Last 10 games", "Fantasy points in each recent game. A flatter line means a steadier player.")
            recent = {}
            for n in (name_a, name_b):
                games = logs[logs["PLAYER_ID"] == IDS[n]].sort_values("GAME_DATE")["FPTS"]
                recent[n] = games.reset_index(drop=True).set_axis(range(1, len(games) + 1))
            recent_df = pd.DataFrame(recent).rename_axis("Game")
            st.altair_chart(ui.recent_games_chart(recent_df, name_a, name_b), width="stretch")

            with st.expander("📖  How this was calculated"):
                st.markdown(f"""
    - **Scoring**: {", ".join(f"{STAT_NAMES[s].lower()} {w:+g}" for s, w in scoring.items())}.
    - **Method**: {result['method']}
    - **Consistency**: how much a player's score swings from game to game. Steady players are safer; streaky players can win or lose you a week.
    - **Heating up / cooling off**: playing 3+ fantasy points above or below their season average lately.
    """ + ("""- **Value over replacement**: fantasy points per game above the best player at the same position who's probably still a free agent in your league.
    - **Limits**: no official injury feed (we infer from missed games), and TBD games (like NBA Cup knockouts) aren't counted until they're scheduled.
    """ if pro else "- Want the weekly view with schedules and injuries? Switch to **🏆 Pro** at the top."))

    # --- All players -------------------------------------------------------------

    with tab_players:
        if pro:
            ui.section(f"Waiver wire finds · {week_label(monday)}",
                       f"Players probably NOT on a roster in a {int(teams)}-team league, ranked by what "
                       "they'll score this week. Great for streaming.")
            finds = waiver_finds(table, limit=10)
            st.dataframe(
                finds.assign(PHOTO=finds["PLAYER_ID"].map(ui.HEADSHOT_URL.format))[
                    ["PHOTO", "PLAYER_NAME", "TEAM", "POSITION", "GAMES_WEEK", "WEEK_DATES", "PROJ", "WEEK_PROJ"]],
                hide_index=True, width="stretch", row_height=48,
                column_config={
                    "PHOTO": st.column_config.ImageColumn("", width="small"),
                    "PLAYER_NAME": "Player", "TEAM": "Team", "POSITION": "Pos",
                    "GAMES_WEEK": "Games", "WEEK_DATES": "Days",
                    "PROJ": st.column_config.NumberColumn("Per game", format="%.1f"),
                    "WEEK_PROJ": st.column_config.NumberColumn("This week", format="%.1f"),
                },
            )

        ui.section("Every player, ranked", "Players with 5+ games this season. Click a column to sort.")
        query = st.text_input("Search by name or team", placeholder="e.g. Wembanyama or LAL",
                              label_visibility="collapsed")
        source = table if pro else players
        source = source.sort_values("WEEK_PROJ" if pro else "FPTS", ascending=False)
        cols = ["PHOTO", "PLAYER_NAME", "TEAM", "POSITION", "GP", "MIN", "FPTS"]
        if pro:
            cols += ["GAMES_WEEK", "WEEK_PROJ", "VOR", "AVAILABILITY", "MIN_TREND", "STATUS"]
        cols += ["PTS", "REB", "AST", "STL", "BLK", "TOV"]
        view = source.assign(PHOTO=source["PLAYER_ID"].map(ui.HEADSHOT_URL.format))[cols]
        if query:
            mask = (view["PLAYER_NAME"].str.contains(query, case=False, regex=False)
                    | view["TEAM"].str.contains(query, case=False, regex=False))
            view = view[mask]
        st.dataframe(
            view, hide_index=True, width="stretch", height=640, row_height=48,
            column_config={
                "PHOTO": st.column_config.ImageColumn("", width="small"),
                "PLAYER_NAME": "Player", "TEAM": "Team", "POSITION": "Pos", "GP": "Games",
                **{c: st.column_config.NumberColumn(c.title() if c == "MIN" else c, format="%.1f")
                   for c in ["MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV"]},
                "FPTS": st.column_config.ProgressColumn(
                    "Fantasy pts / game", format="%.1f", min_value=0,
                    max_value=float(players["FPTS"].max()), help="Fantasy points per game"),
                "GAMES_WEEK": st.column_config.NumberColumn("Games wk", help="Games left this week"),
                "WEEK_PROJ": st.column_config.NumberColumn("Proj. week", format="%.1f",
                                                           help="Projected fantasy points this week"),
                "VOR": st.column_config.NumberColumn("VOR", format="%.1f",
                                                     help="Points per game above the best free agent at his position"),
                "AVAILABILITY": st.column_config.ProgressColumn("Plays", format="percent", min_value=0, max_value=1,
                                                                help="Share of his team's games he's played"),
                "MIN_TREND": st.column_config.NumberColumn("Min trend", format="%+.1f",
                                                           help="Minutes per game, last 10 vs season"),
                "STATUS": "Status",
            },
        )

    # --- Learn ---------------------------------------------------------------------

    with tab_learn:
        learn.render()


# --- AI coach panel (visible from every tab) ----------------------------------------

coach_ui.open_button()  # floating "Ask the coach" bubble, only shown while the panel is closed
if coach_ui.is_open():
    coach_ui.coach_panel(facts, players, logs, table if pro else None)
