"""Pro mode: the analysis experienced managers actually use.

Rookie mode compares players per game. But fantasy matchups are decided by the
WEEK, so Pro mode adds:

  * Games this week   - NBA teams play 1-4 games a week; more games = more points
  * Back-to-backs     - games on consecutive days, when stars often rest
  * Availability      - share of their team's games a player has actually played
  * Missed streak     - team games missed in a row (a free injury warning sign)
  * Minutes trend     - playing time lately vs. season (role changes)
  * Value over replacement (VOR) - how much better than the best free agent
                        at their position, i.e. what you could get for nothing

Every number is computed here; nothing is guessed by the AI.
"""

from datetime import date, timedelta

import pandas as pd

from engine.compare import RECENT_WEIGHT, SEASON_WEIGHT, _edge

# Typical league shape: 12 teams x 13 roster spots = 156 players rostered.
DEFAULT_TEAMS = 12
DEFAULT_ROSTER_SIZE = 13

# Missed this many team games in a row -> treat as likely out this week.
LIKELY_OUT_STREAK = 3

# Weekly projections within this many points count as a toss-up.
WEEKLY_TOSS_UP_MARGIN = 5.0


# --- Schedule ----------------------------------------------------------------

def week_monday(d: date) -> date:
    """Fantasy weeks run Monday through Sunday."""
    return d - timedelta(days=d.weekday())


def team_games(schedule: pd.DataFrame) -> pd.DataFrame:
    """One row per team per game (each game appears twice: home and away)."""
    home = schedule[["GAME_DATE", "HOME", "FINAL"]].rename(columns={"HOME": "TEAM"})
    away = schedule[["GAME_DATE", "AWAY", "FINAL"]].rename(columns={"AWAY": "TEAM"})
    # Drop TBD matchups (e.g. NBA Cup knockout games before teams are known).
    return pd.concat([home, away], ignore_index=True).dropna(subset=["TEAM"])


def upcoming_weeks(schedule: pd.DataFrame, today: date, count: int = 6) -> list[date]:
    """Mondays of this week and the next few weeks that still have games."""
    first = week_monday(today)
    last_game = schedule["GAME_DATE"].max()
    weeks = [first + timedelta(weeks=i) for i in range(count)]
    return [w for w in weeks if w <= last_game]


def week_schedule(schedule: pd.DataFrame, monday: date) -> pd.DataFrame:
    """Per team: games left to play in this week, their dates, and back-to-backs.

    Only unplayed games count, so mid-week this answers "how many games are
    still available to me?", which is the decision a manager actually faces.
    """
    sunday = monday + timedelta(days=6)
    tg = team_games(schedule)
    week = tg[(tg["GAME_DATE"] >= monday) & (tg["GAME_DATE"] <= sunday) & ~tg["FINAL"]]

    rows = []
    for team in sorted(tg["TEAM"].unique()):
        dates = sorted(week.loc[week["TEAM"] == team, "GAME_DATE"])
        b2b = sum(1 for d1, d2 in zip(dates, dates[1:]) if (d2 - d1).days == 1)
        rows.append({"TEAM": team, "GAMES_WEEK": len(dates), "B2B": b2b,
                     "WEEK_DATES": ", ".join(d.strftime("%a") for d in dates)})
    return pd.DataFrame(rows)


# --- Availability -------------------------------------------------------------

def availability(players: pd.DataFrame, logs: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    """How reliably each player suits up, and whether they've missed games lately."""
    played = team_games(schedule)
    played = played[played["FINAL"]]
    team_gp = played.groupby("TEAM").size()
    last_game = logs.groupby("PLAYER_ID")["GAME_DATE"].max().map(
        lambda d: d if isinstance(d, date) else date.fromisoformat(str(d)))

    rows = []
    for p in players.itertuples():
        tgp = int(team_gp.get(p.TEAM, 0))
        avail = min(p.GP / tgp, 1.0) if tgp else 1.0
        last = last_game.get(p.PLAYER_ID)
        if last is None:
            streak = 0
        else:
            team_dates = played.loc[played["TEAM"] == p.TEAM, "GAME_DATE"]
            streak = int((team_dates > last).sum())

        if streak >= LIKELY_OUT_STREAK:
            status = f"Likely out: missed last {streak} games"
        elif streak > 0:
            status = f"Questionable: missed last {streak}"
        else:
            status = "Active"
        rows.append({"PLAYER_ID": p.PLAYER_ID, "TEAM_GP": tgp, "AVAILABILITY": round(avail, 2),
                     "MISSED_STREAK": streak, "STATUS": status})
    return pd.DataFrame(rows)


# --- Value over replacement -----------------------------------------------------

def eligible_positions(position: str) -> list[str]:
    """'F-C' -> ['F', 'C']."""
    return [p for p in str(position).split("-") if p in {"G", "F", "C"}]


def replacement_levels(players: pd.DataFrame, teams: int, roster_size: int) -> tuple[dict, set]:
    """Fantasy points of the best FREE AGENT at each position.

    Assume the top (teams x roster_size) players by fantasy points are on
    someone's roster. The best player left at each position is what you could
    pick up for free; that's the bar every rostered player is measured against.
    """
    ranked = players.sort_values("FPTS", ascending=False)
    rostered = set(ranked["PLAYER_ID"].head(teams * roster_size))
    free = ranked[~ranked["PLAYER_ID"].isin(rostered)]

    levels = {}
    for pos in ("G", "F", "C"):
        eligible = free[free["POSITION"].map(lambda p: pos in eligible_positions(p))]
        levels[pos] = float(eligible["FPTS"].iloc[0]) if not eligible.empty else 0.0
    return levels, rostered


def value_over_replacement(fpts: float, position: str, levels: dict) -> float:
    """Points above the best free agent at the player's most valuable position."""
    positions = eligible_positions(position) or ["G", "F", "C"]
    return round(fpts - min(levels[p] for p in positions), 1)


# --- Pro table: everything per player -----------------------------------------

def pro_table(players: pd.DataFrame, logs: pd.DataFrame, schedule: pd.DataFrame,
              monday: date, teams: int = DEFAULT_TEAMS,
              roster_size: int = DEFAULT_ROSTER_SIZE) -> pd.DataFrame:
    """One row per player with every Pro-mode number. `players`/`logs` must already have FPTS."""
    recent = logs.groupby("PLAYER_ID").agg(RECENT_FPTS=("FPTS", "mean"), RECENT_MIN=("MIN", "mean"))
    df = (players.merge(recent, on="PLAYER_ID", how="left")
          .merge(availability(players, logs, schedule), on="PLAYER_ID", how="left")
          .merge(week_schedule(schedule, monday), on="TEAM", how="left"))

    df["RECENT_FPTS"] = df["RECENT_FPTS"].fillna(df["FPTS"])
    df["RECENT_MIN"] = df["RECENT_MIN"].fillna(df["MIN"])
    df[["GAMES_WEEK", "B2B"]] = df[["GAMES_WEEK", "B2B"]].fillna(0).astype(int)
    df["WEEK_DATES"] = df["WEEK_DATES"].fillna("")

    df["PROJ"] = (SEASON_WEIGHT * df["FPTS"] + RECENT_WEIGHT * df["RECENT_FPTS"]).round(1)
    df["MIN_TREND"] = (df["RECENT_MIN"] - df["MIN"]).round(1)

    # Expected games = games on the schedule x how often they actually play.
    # A player who looks injured is projected for zero until they're back.
    likely_out = df["MISSED_STREAK"] >= LIKELY_OUT_STREAK
    df["EXP_GAMES"] = (df["GAMES_WEEK"] * df["AVAILABILITY"]).where(~likely_out, 0.0).round(1)
    df["WEEK_PROJ"] = (df["PROJ"] * df["EXP_GAMES"]).round(1)

    levels, rostered = replacement_levels(players, teams, roster_size)
    df["VOR"] = [value_over_replacement(f, p, levels) for f, p in zip(df["FPTS"], df["POSITION"])]
    df["LIKELY_ROSTERED"] = df["PLAYER_ID"].isin(rostered)
    return df


def waiver_finds(table: pd.DataFrame, limit: int = 15) -> pd.DataFrame:
    """Players probably on the waiver wire, ranked by what they'll score THIS week."""
    free = table[~table["LIKELY_ROSTERED"] & (table["STATUS"] == "Active")]
    return free.sort_values("WEEK_PROJ", ascending=False).head(limit)


# --- Pro comparison ---------------------------------------------------------------

def _pro_profile(row: pd.Series, base: dict) -> dict:
    return {
        **base,
        "games_week": int(row["GAMES_WEEK"]),
        "week_dates": row["WEEK_DATES"],
        "back_to_backs": int(row["B2B"]),
        "availability": float(row["AVAILABILITY"]),
        "status": row["STATUS"],
        "expected_games": float(row["EXP_GAMES"]),
        "week_projection": float(row["WEEK_PROJ"]),
        "minutes_recent": round(float(row["RECENT_MIN"]), 1),
        "minutes_trend": float(row["MIN_TREND"]),
        "vor": float(row["VOR"]),
    }


def compare_pro(base_result: dict, table: pd.DataFrame) -> dict:
    """Upgrade a Rookie-mode comparison to Pro: decide by the WEEK, not the game.

    Takes compare_players() output (same scoring) and the pro_table(), and
    returns the same shape, so the UI and AI coach handle both modes alike.
    """
    names = list(base_result["players"])
    rows = {n: table.loc[table["PLAYER_NAME"] == n].iloc[0] for n in names}
    profiles = {n: _pro_profile(rows[n], base_result["players"][n]) for n in names}
    a, b = profiles[names[0]], profiles[names[1]]

    factors = [f for f in [
        _edge("Projected points this week", a, b, "week_projection"),
        _edge("Games left this week", a, b, "games_week"),
        _edge("Expected games played", a, b, "expected_games"),
        _edge("Projected fantasy points", a, b, "projection"),
        _edge("Value over replacement", a, b, "vor"),
        _edge("Availability (share of team games played)", a, b, "availability"),
        _edge("Minutes trend (last 10 vs season)", a, b, "minutes_trend"),
        _edge("Consistency (lower swing is steadier)", a, b, "consistency_spread", higher_is_better=False),
    ] if f is not None]

    leader, other = (a, b) if a["week_projection"] >= b["week_projection"] else (b, a)
    margin = round(leader["week_projection"] - other["week_projection"], 1)
    per_game_leader = a if a["projection"] >= b["projection"] else b

    if margin < WEEKLY_TOSS_UP_MARGIN:
        verdict = "toss-up"
        pick = per_game_leader  # same week total: take the better player per game
        pick_reason = (f"Both project about the same this week ({a['week_projection']} vs "
                       f"{b['week_projection']}), so take the better per-game player.")
    else:
        verdict = "clear edge"
        pick = leader
        if leader is not per_game_leader:
            pick_reason = (f"{other['name']} is better per game, but {leader['name']} is expected to "
                           f"play {leader['expected_games']:g} games vs {other['expected_games']:g} this week, "
                           f"so projects {margin} more points.")
        else:
            pick_reason = f"Projects {margin} more fantasy points this week than {other['name']}."

    warnings = []
    for p in (a, b):
        if p["status"] != "Active":
            warnings.append(f"{p['name']}: {p['status'].lower()}. Check injury news before locking your lineup.")
        if p["back_to_backs"]:
            warnings.append(f"{p['name']} has {p['back_to_backs']} back-to-back(s) this week; "
                            "stars sometimes rest one of those games.")
        if p["games_week"] == 0:
            warnings.append(f"{p['name']}'s team has no games scheduled for the rest of this week. "
                            "Newly added games (like NBA Cup knockouts) may not be in our data yet.")

    return {
        **base_result,
        "mode": "pro",
        "pick": pick["name"],
        "verdict": verdict,
        "margin": margin,
        "margin_unit": "pts this week",
        "pick_reason": pick_reason,
        "players": profiles,
        "factors": factors,
        "warnings": warnings,
        "method": (
            f"Weekly projection = per-game projection ({SEASON_WEIGHT:.0%} season + {RECENT_WEIGHT:.0%} "
            f"last 10) × expected games (games left this week × share of games they've played). "
            f"Players who missed {LIKELY_OUT_STREAK}+ straight games are projected for 0 games. "
            f"Within {WEEKLY_TOSS_UP_MARGIN:g} points counts as a toss-up."
        ),
    }
