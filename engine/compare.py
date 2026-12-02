"""Compare two players and explain why one is the better fantasy pick.

The output is plain data (dicts), not prose. The AI coach later turns this
data into a friendly explanation, but every number and every decision comes
from here, so the AI never has to invent anything.
"""

import pandas as pd

from engine.data import find_player, load_game_logs, load_players

# How much to trust the full season vs. the last 10 games when projecting.
# Season = bigger sample (more reliable); recent = captures role changes/injuries.
SEASON_WEIGHT = 0.6
RECENT_WEIGHT = 0.4

# If projections are within this many fantasy points, call it a toss-up.
TOSS_UP_MARGIN = 1.5

# A recent average this far above/below the season average counts as a trend.
TREND_THRESHOLD = 3.0


def player_profile(player: pd.Series, logs: pd.DataFrame) -> dict:
    """All the fantasy-relevant numbers for one player."""
    games = logs[logs["PLAYER_ID"] == player["PLAYER_ID"]]
    season = float(player["FPTS"])

    if games.empty:  # no recent logs: fall back to season numbers only
        recent, spread, floor, ceiling = season, None, None, None
    else:
        recent = float(games["FPTS"].mean())
        spread = float(games["FPTS"].std(ddof=0))  # game-to-game swing
        floor, ceiling = float(games["FPTS"].min()), float(games["FPTS"].max())

    trend = recent - season
    return {
        "name": player["PLAYER_NAME"],
        "team": player["TEAM"],
        "position": player["POSITION"],
        "games_played": int(player["GP"]),
        "minutes": round(float(player["MIN"]), 1),
        "season_fpts": round(season, 1),
        "recent_fpts": round(recent, 1),
        "recent_games": len(games),
        "trend": round(trend, 1),
        "trend_label": "heating up" if trend >= TREND_THRESHOLD
        else "cooling off" if trend <= -TREND_THRESHOLD else "steady",
        "consistency_spread": None if spread is None else round(spread, 1),
        "floor": None if floor is None else round(floor, 1),
        "ceiling": None if ceiling is None else round(ceiling, 1),
        "projection": round(SEASON_WEIGHT * season + RECENT_WEIGHT * recent, 1),
        "season_stats": {s: float(player[s]) for s in ["PTS", "REB", "AST", "STL", "BLK", "TOV"]},
    }


def _edge(factor: str, a: dict, b: dict, key: str, higher_is_better: bool = True) -> dict | None:
    """Which player wins on one factor, and by how much."""
    va, vb = a[key], b[key]
    if va is None or vb is None:
        return None
    if va == vb:
        winner = None
    else:
        a_wins = (va > vb) if higher_is_better else (va < vb)
        winner = a["name"] if a_wins else b["name"]
    return {
        "factor": factor,
        "winner": winner,
        a["name"]: va,
        b["name"]: vb,
        "difference": round(abs(va - vb), 1),
    }


def compare_players(
    name_a: str,
    name_b: str,
    players: pd.DataFrame | None = None,
    logs: pd.DataFrame | None = None,
) -> dict:
    """Head-to-head comparison: who to pick, and the factors behind it."""
    players = load_players() if players is None else players
    logs = load_game_logs() if logs is None else logs

    a = player_profile(find_player(name_a, players), logs)
    b = player_profile(find_player(name_b, players), logs)
    if a["name"] == b["name"]:
        raise ValueError("Pick two different players to compare.")

    factors = [
        _edge("Projected fantasy points", a, b, "projection"),
        _edge("Season average", a, b, "season_fpts"),
        _edge("Last 10 games average", a, b, "recent_fpts"),
        _edge("Consistency (lower swing is steadier)", a, b, "consistency_spread", higher_is_better=False),
        _edge("Floor (worst recent game)", a, b, "floor"),
        _edge("Ceiling (best recent game)", a, b, "ceiling"),
    ]
    factors = [f for f in factors if f is not None]

    margin = round(abs(a["projection"] - b["projection"]), 1)
    leader, other = (a, b) if a["projection"] >= b["projection"] else (b, a)

    if margin < TOSS_UP_MARGIN:
        verdict = "toss-up"
        # Tiebreaker: the steadier player is the safer start.
        spreads_known = a["consistency_spread"] is not None and b["consistency_spread"] is not None
        if spreads_known and a["consistency_spread"] != b["consistency_spread"]:
            pick = a if a["consistency_spread"] < b["consistency_spread"] else b
            pick_reason = "Projections are nearly tied, so the steadier player is the safer start."
        else:
            pick = leader
            pick_reason = "Projections are nearly tied; either is a reasonable choice."
    else:
        verdict = "clear edge"
        pick = leader
        pick_reason = f"Projects {margin} more fantasy points per game than {other['name']}."

    return {
        "pick": pick["name"],
        "verdict": verdict,
        "margin": margin,
        "pick_reason": pick_reason,
        "players": {a["name"]: a, b["name"]: b},
        "factors": factors,
        "method": (
            f"Projection = {SEASON_WEIGHT:.0%} season average + {RECENT_WEIGHT:.0%} last-10-game "
            f"average. Within {TOSS_UP_MARGIN} points counts as a toss-up."
        ),
    }
