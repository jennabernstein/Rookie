"""Pro-mode engine tests on a tiny hand-made schedule.

Week under test: Mon 2026-12-07 .. Sun 2026-12-13.
  AAA plays 4 games (Mon, Tue, Thu, Sat): one back-to-back (Mon-Tue)
  BBB plays 2 games (Wed, Fri)
"""

from datetime import date

import pandas as pd
import pytest

from engine.advanced import (
    availability, compare_pro, eligible_positions, pro_table, replacement_levels,
    value_over_replacement, waiver_finds, week_monday, week_schedule,
)
from engine.compare import compare_players
from engine.scoring import SCORING_PRESETS, add_fantasy_points

MON = date(2026, 12, 7)


def _game(d, home, away, final=False):
    return {"GAME_ID": f"{d}{home}", "GAME_DATE": d, "HOME": home, "AWAY": away, "FINAL": final}


@pytest.fixture
def schedule():
    past = [  # 4 played games for each team before the week
        _game(date(2026, 12, 1), "AAA", "CCC", True), _game(date(2026, 12, 2), "BBB", "CCC", True),
        _game(date(2026, 12, 3), "AAA", "DDD", True), _game(date(2026, 12, 4), "BBB", "DDD", True),
        _game(date(2026, 12, 5), "AAA", "CCC", True), _game(date(2026, 12, 5), "BBB", "DDD", True),
        _game(date(2026, 12, 6), "AAA", "DDD", True), _game(date(2026, 12, 6), "BBB", "CCC", True),
    ]
    week = [
        _game(date(2026, 12, 7), "AAA", "CCC"), _game(date(2026, 12, 8), "DDD", "AAA"),
        _game(date(2026, 12, 9), "BBB", "CCC"), _game(date(2026, 12, 10), "AAA", "DDD"),
        _game(date(2026, 12, 11), "BBB", "DDD"), _game(date(2026, 12, 12), "CCC", "AAA"),
        {"GAME_ID": "TBD", "GAME_DATE": date(2026, 12, 8), "HOME": None, "AWAY": None, "FINAL": False},
    ]
    return pd.DataFrame(past + week)


@pytest.fixture
def pro_players():
    def p(pid, name, team, pos, gp, pts):
        return {"PLAYER_ID": pid, "PLAYER_NAME": name, "TEAM": team, "GP": gp, "POSITION": pos,
                "PTS": pts, "REB": 0.0, "AST": 0.0, "STL": 0.0, "BLK": 0.0, "TOV": 0.0,
                "FG3M": 0.0, "FGM": 0.0, "FGA": 0.0, "FTM": 0.0, "FTA": 0.0, "MIN": 30.0}
    return add_fantasy_points(pd.DataFrame([
        p(1, "Volume Guy", "AAA", "G", 4, 30),   # 30/game, team plays 4 this week
        p(2, "Star Guy", "BBB", "F", 4, 40),     # 40/game, team plays 2 this week
        p(3, "Hurt Guy", "AAA", "C", 1, 45),     # only played the first team game
        p(4, "Bench Guy", "BBB", "F-C", 4, 10),
    ]))


@pytest.fixture
def pro_logs(pro_players):
    rows = []
    games = {"AAA": [date(2026, 12, d) for d in (1, 3, 5, 6)], "BBB": [date(2026, 12, d) for d in (2, 4, 5, 6)]}
    for p in pro_players.itertuples():
        for d in games[p.TEAM][: p.GP]:
            rows.append({"PLAYER_ID": p.PLAYER_ID, "GAME_DATE": d, "MATCHUP": "x", "PTS": p.PTS,
                         "REB": 0, "AST": 0, "STL": 0, "BLK": 0, "TOV": 0, "FG3M": 0,
                         "FGM": 0, "FGA": 0, "FTM": 0, "FTA": 0, "MIN": 30})
    return add_fantasy_points(pd.DataFrame(rows))


def test_week_runs_monday_to_sunday():
    assert week_monday(date(2026, 12, 10)) == MON   # Thursday -> Monday
    assert week_monday(MON) == MON


def test_week_schedule_counts_games_and_back_to_backs(schedule):
    ws = week_schedule(schedule, MON).set_index("TEAM")
    assert ws.loc["AAA", "GAMES_WEEK"] == 4
    assert ws.loc["AAA", "B2B"] == 1
    assert ws.loc["BBB", "GAMES_WEEK"] == 2
    assert ws.loc["BBB", "B2B"] == 0


def test_tbd_games_are_ignored(schedule):
    assert "TBD" not in set(week_schedule(schedule, MON)["TEAM"])


def test_played_games_do_not_count_as_left_this_week(schedule):
    schedule.loc[schedule["GAME_DATE"] == MON, "FINAL"] = True  # Monday's game is over
    assert week_schedule(schedule, MON).set_index("TEAM").loc["AAA", "GAMES_WEEK"] == 3


def test_availability_and_missed_streak(pro_players, pro_logs, schedule):
    av = availability(pro_players, pro_logs, schedule).set_index("PLAYER_ID")
    assert av.loc[1, "AVAILABILITY"] == 1.0 and av.loc[1, "STATUS"] == "Active"
    assert av.loc[3, "AVAILABILITY"] == 0.25
    assert av.loc[3, "MISSED_STREAK"] == 3
    assert av.loc[3, "STATUS"].startswith("Likely out")


def test_more_games_can_beat_a_better_player(pro_players, pro_logs, schedule):
    # Star: 40 x 2 games = 80. Volume: 30 x 4 games = 120. Volume wins the week.
    table = pro_table(pro_players, pro_logs, schedule, MON, teams=1, roster_size=2)
    base = compare_players("Volume Guy", "Star Guy", pro_players, pro_logs)
    assert base["pick"] == "Star Guy"                  # better per game...
    result = compare_pro(base, table)
    assert result["pick"] == "Volume Guy"              # ...but loses the week
    assert result["verdict"] == "clear edge"
    assert "4 games vs 2" in result["pick_reason"]


def test_likely_out_player_projects_zero(pro_players, pro_logs, schedule):
    table = pro_table(pro_players, pro_logs, schedule, MON, teams=1, roster_size=2).set_index("PLAYER_NAME")
    assert table.loc["Hurt Guy", "EXP_GAMES"] == 0
    assert table.loc["Hurt Guy", "WEEK_PROJ"] == 0


def test_warnings_mention_back_to_backs_and_injuries(pro_players, pro_logs, schedule):
    table = pro_table(pro_players, pro_logs, schedule, MON, teams=1, roster_size=2)
    result = compare_pro(compare_players("Volume Guy", "Hurt Guy", pro_players, pro_logs), table)
    text = " ".join(result["warnings"])
    assert "back-to-back" in text and "injury news" in text


def test_eligible_positions():
    assert eligible_positions("F-C") == ["F", "C"]
    assert eligible_positions("G") == ["G"]


def test_replacement_level_is_best_free_agent(pro_players):
    # 1 team x 2 roster spots: Hurt Guy (45) and Star Guy (40) are rostered.
    levels, rostered = replacement_levels(pro_players, teams=1, roster_size=2)
    assert rostered == {3, 2}
    assert levels["G"] == 30   # Volume Guy is the best free guard
    assert levels["C"] == 10   # Bench Guy (F-C) is the best free center
    assert value_over_replacement(45, "C", levels) == 35


def test_waiver_finds_excludes_rostered_and_injured(pro_players, pro_logs, schedule):
    table = pro_table(pro_players, pro_logs, schedule, MON, teams=1, roster_size=2)
    finds = waiver_finds(table)
    assert list(finds["PLAYER_NAME"]) == ["Volume Guy", "Bench Guy"]


def test_espn_style_scoring_rewards_efficiency():
    preset = SCORING_PRESETS["Shooting-weighted points (ESPN-style)"]
    line = pd.Series({"PTS": 20, "FG3M": 2, "FGM": 8, "FGA": 16, "FTM": 2, "FTA": 2,
                      "REB": 5, "AST": 5, "STL": 1, "BLK": 1, "TOV": 2})
    # 20 + 2 + 16 - 16 + 2 - 2 + 5 + 10 + 4 + 4 - 4 = 41
    from engine.scoring import fantasy_points
    assert fantasy_points(line, preset) == 41
