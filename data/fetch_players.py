"""Download NBA player stats and save them as CSV files.

Run this on your laptop, NOT in the deployed app:
    python data/fetch_players.py

Why: stats.nba.com often blocks requests from cloud servers (like Streamlit
Cloud). So we fetch the data locally, commit the CSVs, and the deployed app
just reads files. Re-run this whenever you want fresher stats.

Outputs:
    data/players.csv    one row per player: season per-game averages + position
    data/game_logs.csv  each player's most recent games (for "recent form"
                        and consistency calculations)
"""

from pathlib import Path
import time

import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats, playergamelogs, playerindex

SEASON = "2026-27"
MIN_GAMES = 5          # skip players with too few games to judge
RECENT_GAMES = 10      # how many recent games to keep per player
DATA_DIR = Path(__file__).parent

# The stat columns our fantasy scoring engine needs.
STAT_COLS = ["PTS", "REB", "AST", "STL", "BLK", "TOV", "FG3M", "MIN"]


def fetch_season_averages() -> pd.DataFrame:
    df = leaguedashplayerstats.LeagueDashPlayerStats(
        season=SEASON, per_mode_detailed="PerGame", timeout=60
    ).get_data_frames()[0]
    cols = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GP"] + STAT_COLS
    return df[cols].rename(columns={"TEAM_ABBREVIATION": "TEAM"})


def fetch_positions() -> pd.DataFrame:
    # Season stats don't include position, so we join it in from the player index.
    df = playerindex.PlayerIndex(season=SEASON, timeout=60).get_data_frames()[0]
    return df[["PERSON_ID", "POSITION"]].rename(columns={"PERSON_ID": "PLAYER_ID"})


def fetch_recent_games() -> pd.DataFrame:
    df = playergamelogs.PlayerGameLogs(
        season_nullable=SEASON, timeout=60
    ).get_data_frames()[0]
    cols = ["PLAYER_ID", "GAME_DATE", "MATCHUP"] + STAT_COLS
    df = df[cols].copy()
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"]).dt.date
    df = df.sort_values(["PLAYER_ID", "GAME_DATE"], ascending=[True, False])
    return df.groupby("PLAYER_ID").head(RECENT_GAMES)


def main() -> None:
    print(f"Fetching {SEASON} season averages...")
    players = fetch_season_averages()
    time.sleep(1)  # be polite to the NBA's servers

    print("Fetching positions...")
    players = players.merge(fetch_positions(), on="PLAYER_ID", how="left")
    time.sleep(1)

    players = players[players["GP"] >= MIN_GAMES].sort_values("PLAYER_NAME")

    print("Fetching recent game logs...")
    logs = fetch_recent_games()
    logs = logs[logs["PLAYER_ID"].isin(players["PLAYER_ID"])]

    players.to_csv(DATA_DIR / "players.csv", index=False)
    logs.to_csv(DATA_DIR / "game_logs.csv", index=False)
    print(f"Saved {len(players)} players and {len(logs)} game log rows.")


if __name__ == "__main__":
    main()
