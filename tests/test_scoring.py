import pandas as pd
import pytest

from engine.scoring import SCORING, fantasy_points


def test_hand_calculated_stat_line():
    # 25 pts + 10 reb*1.2 + 8 ast*1.5 + 2 stl*3 + 1 blk*3 - 4 tov
    # = 25 + 12 + 12 + 6 + 3 - 4 = 54
    line = pd.Series({"PTS": 25, "REB": 10, "AST": 8, "STL": 2, "BLK": 1, "TOV": 4})
    assert fantasy_points(line) == 54


def test_turnovers_reduce_score():
    clean = pd.Series({"PTS": 10, "REB": 0, "AST": 0, "STL": 0, "BLK": 0, "TOV": 0})
    sloppy = clean.copy()
    sloppy["TOV"] = 5
    assert fantasy_points(sloppy) == fantasy_points(clean) - 5


def test_all_zero_line_scores_zero():
    assert fantasy_points(pd.Series({stat: 0 for stat in SCORING})) == 0


def test_custom_scoring_rules():
    line = pd.Series({"PTS": 10, "REB": 10})
    assert fantasy_points(line, scoring={"PTS": 1, "REB": 1}) == 20


def test_works_on_many_rows_at_once():
    df = pd.DataFrame({"PTS": [10, 20], "REB": [0, 5], "AST": [0, 0],
                       "STL": [0, 0], "BLK": [0, 0], "TOV": [0, 0]})
    assert list(fantasy_points(df)) == [10, 26]


def test_missing_stat_column_fails_loudly():
    with pytest.raises(KeyError):
        fantasy_points(pd.Series({"PTS": 10}))
