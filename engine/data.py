"""Load the committed CSV snapshots and look players up by name."""

from functools import lru_cache
from pathlib import Path
import json
import unicodedata

import pandas as pd

from engine.scoring import add_fantasy_points

DATA_DIR = Path(__file__).parent.parent / "data"


@lru_cache(maxsize=1)
def load_players() -> pd.DataFrame:
    """Season per-game averages, one row per player, with FPTS added."""
    return add_fantasy_points(pd.read_csv(DATA_DIR / "players.csv"))


@lru_cache(maxsize=1)
def load_game_logs() -> pd.DataFrame:
    """Each player's most recent games (newest first), with FPTS added."""
    return add_fantasy_points(pd.read_csv(DATA_DIR / "game_logs.csv"))


@lru_cache(maxsize=1)
def load_schedule() -> pd.DataFrame:
    """Every regular-season game: GAME_DATE, HOME, AWAY, FINAL (already played)."""
    df = pd.read_csv(DATA_DIR / "schedule.csv", dtype={"GAME_ID": str})
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"]).dt.date
    return df


@lru_cache(maxsize=1)
def load_meta() -> dict:
    """Snapshot info, e.g. {"season": "2026-27", "snapshot_date": "2026-12-01"}."""
    return json.loads((DATA_DIR / "meta.json").read_text())


def _normalize(name: str) -> str:
    """Lowercase and strip accents, so 'luka doncic' matches 'Luka Dončić'."""
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def find_player(name: str, players: pd.DataFrame | None = None) -> pd.Series:
    """Find one player by full or partial name. Raises ValueError if not exactly one match."""
    players = load_players() if players is None else players
    query = _normalize(name)
    names = players["PLAYER_NAME"].map(_normalize)

    exact = players[names == query]
    if len(exact) == 1:
        return exact.iloc[0]

    partial = players[names.str.contains(query, regex=False)]
    if len(partial) == 1:
        return partial.iloc[0]
    if partial.empty:
        raise ValueError(f"No player found matching '{name}'.")
    options = ", ".join(partial["PLAYER_NAME"].head(5))
    raise ValueError(f"'{name}' matches several players: {options}. Be more specific.")
