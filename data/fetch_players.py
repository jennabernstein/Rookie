"""Download NBA player stats and the season schedule, and save them as files.

Run this on your laptop, NOT in the deployed app:
    python data/fetch_players.py

Why: stats.nba.com often blocks requests from cloud servers (like Streamlit
Cloud). So we fetch the data locally, commit the files, and the deployed app
just reads them. Re-run this whenever you want fresher stats.

Outputs:
    data/players.csv    one row per player: season per-game averages + position
    data/game_logs.csv  each player's most recent games (recent form, consistency)
    data/schedule.csv   every regular-season game (games-per-week, back-to-backs)
    data/meta.json      when this snapshot was taken
"""

from datetime import date
from pathlib import Path
import json
import time

import pandas as pd
from nba_api.stats.endpoints import (
    leaguedashplayerstats,
    playergamelogs,
    playerindex,
    scheduleleaguev2,
)

SEASON = "2026-27"
MIN_GAMES = 5          # skip players with too few games to judge
RECENT_GAMES = 10      # how many recent games to keep per player
DATA_DIR = Path(__file__).parent

# The stat columns our scoring engine needs. Shooting makes/attempts are
# included because some leagues (e.g. ESPN-style) reward makes and penalize misses.
STAT_COLS = ["PTS", "REB", "AST", "STL", "BLK", "TOV", "FG3M",
             "FGM", "FGA", "FTM", "FTA", "MIN"]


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


def fetch_schedule() -> pd.DataFrame:
    df = scheduleleaguev2.ScheduleLeagueV2(season=SEASON, timeout=60).get_data_frames()[0]
    df = df[df["gameId"].str.startswith("002")]  # 002 = regular season (no preseason)
    out = pd.DataFrame({
        "GAME_ID": df["gameId"],
        "GAME_DATE": pd.to_datetime(df["gameDateEst"]).dt.date,
        "HOME": df["homeTeam_teamTricode"],
        "AWAY": df["awayTeam_teamTricode"],
        "FINAL": df["gameStatus"] == 3,
    })
    return out.sort_values(["GAME_DATE", "GAME_ID"])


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
    time.sleep(1)

    print("Fetching schedule...")
    schedule = fetch_schedule()

    players.to_csv(DATA_DIR / "players.csv", index=False)
    logs.to_csv(DATA_DIR / "game_logs.csv", index=False)
    schedule.to_csv(DATA_DIR / "schedule.csv", index=False)
    (DATA_DIR / "meta.json").write_text(json.dumps(
        {"season": SEASON, "snapshot_date": date.today().isoformat()}, indent=2) + "\n")
    print(f"Saved {len(players)} players, {len(logs)} game log rows, "
          f"{len(schedule)} scheduled games.")


if __name__ == "__main__":
    main()
