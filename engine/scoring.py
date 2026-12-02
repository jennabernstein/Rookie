"""Fantasy scoring: turn a stat line into fantasy points.

Every fantasy league scores a little differently, so the weights live in one
dictionary. Swap SCORING (or pass your own) to support a different league.
"""

import pandas as pd

# Standard "points league" scoring (similar to ESPN/Yahoo defaults).
# Each stat is multiplied by its weight, then everything is added up.
SCORING: dict[str, float] = {
    "PTS": 1.0,   # points
    "REB": 1.2,   # rebounds
    "AST": 1.5,   # assists
    "STL": 3.0,   # steals
    "BLK": 3.0,   # blocks
    "TOV": -1.0,  # turnovers count AGAINST you
}

# Common league scoring styles. Every league can customize these, so the app
# labels them "-style" and lets users edit the numbers to match their league.
SCORING_PRESETS: dict[str, dict[str, float]] = {
    "Standard points (Yahoo-style)": SCORING,
    "Shooting-weighted points (ESPN-style)": {
        "PTS": 1.0, "FG3M": 1.0, "FGM": 2.0, "FGA": -1.0, "FTM": 1.0, "FTA": -1.0,
        "REB": 1.0, "AST": 2.0, "STL": 4.0, "BLK": 4.0, "TOV": -2.0,
    },
}


def fantasy_points(stats: pd.Series | pd.DataFrame, scoring: dict[str, float] = SCORING):
    """Fantasy points for one stat line (Series) or many rows (DataFrame).

    Works on season averages and single games alike: a player averaging
    20 PTS / 5 REB / 5 AST scores 20 + 6 + 7.5 = 33.5 fantasy points per game.
    """
    total = sum(stats[stat] * weight for stat, weight in scoring.items())
    return round(total, 2)


def add_fantasy_points(df: pd.DataFrame, scoring: dict[str, float] = SCORING) -> pd.DataFrame:
    """Return a copy of df with an FPTS column added."""
    out = df.copy()
    out["FPTS"] = fantasy_points(out, scoring)
    return out
