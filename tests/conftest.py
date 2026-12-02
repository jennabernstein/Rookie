"""Shared test data: tiny hand-made datasets so results are easy to verify by hand."""

import os

import pandas as pd
import pytest

# Keep the API tests offline: an empty DATABASE_URL stops api.db.load_env() from
# reading .env.local, so the API counts caps in memory and logs nothing.
# tests/test_db.py reads the real URL itself when you want to hit Neon.
os.environ["DATABASE_URL"] = ""

from engine.scoring import add_fantasy_points


def _player(pid, name, pos, pts, reb, ast, stl=0.0, blk=0.0, tov=0.0):
    return {"PLAYER_ID": pid, "PLAYER_NAME": name, "TEAM": "TST", "GP": 10, "POSITION": pos,
            "PTS": pts, "REB": reb, "AST": ast, "STL": stl, "BLK": blk, "TOV": tov,
            "FG3M": 0.0, "FGM": 0.0, "FGA": 0.0, "FTM": 0.0, "FTA": 0.0, "MIN": 30.0}


@pytest.fixture
def players():
    return add_fantasy_points(pd.DataFrame([
        _player(1, "Steady Star", "G", pts=20, reb=5, ast=5),        # 20 + 6 + 7.5 = 33.5
        _player(2, "Boom Bust", "F", pts=18, reb=6, ast=4, blk=1),   # 18 + 7.2 + 6 + 3 = 34.2
        _player(3, "Bench Guy", "C", pts=6, reb=4, ast=1),           # 6 + 4.8 + 1.5 = 12.3
        _player(4, "Zoë Ángel", "G", pts=10, reb=2, ast=6),          # accented name for lookup tests
        _player(5, "Zoe Smith", "F", pts=8, reb=3, ast=1),
    ]))


def _games(pid, fpts_list):
    # One game per value; all points so FPTS equals the PTS value exactly.
    return [{"PLAYER_ID": pid, "GAME_DATE": f"2026-11-{30 - i:02d}", "MATCHUP": "TST vs. OPP",
             "PTS": v, "REB": 0, "AST": 0, "STL": 0, "BLK": 0, "TOV": 0, "FG3M": 0, "MIN": 30}
            for i, v in enumerate(fpts_list)]


@pytest.fixture
def logs():
    rows = (
        _games(1, [34, 33, 34, 33, 34, 33])        # steady: avg 33.5, tiny swing
        + _games(2, [60, 10, 55, 12, 58, 15])      # streaky: avg 35.0, huge swing
        + _games(3, [25, 24, 26, 25, 24, 26])      # bench guy heating up: avg 25 vs 12.3 season
    )
    return add_fantasy_points(pd.DataFrame(rows))
