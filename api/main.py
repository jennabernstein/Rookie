"""Rookie's HTTP API: the engine and the coach behind JSON endpoints.

Run locally:
    python -m api.db migrate               # once, and after adding a migration
    uvicorn api.main:app --reload          # http://localhost:8000/docs for the interactive docs

Postgres (Neon) holds the coach's usage caps and answer log when DATABASE_URL is
set (`neon checkout` writes it to .env.local). Without it everything still works,
with caps kept in memory.

Same rule as the Streamlit app: the ENGINE decides, the AI only explains. This
file is thin glue. Every number comes from engine/, exactly as in app.py.

Endpoints (all under /api):
    GET  /health        is it up
    GET  /meta          data date, weeks you can pick, scoring presets
    GET  /players       every player, ranked (Pro fields included in Pro mode)
    GET  /waivers       Pro: best pickups for a week
    POST /compare       the verdict for two players, plus chart data
    POST /coach         ask the coach a question about the matchup
"""

from datetime import date, timedelta
from functools import lru_cache
import os
import time
from pathlib import Path
import tomllib

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import pandas as pd

from api import db
from api.limits import PostgresLimiter, UsageLimiter
from api.models import (
    CoachReply, CoachRequest, CompareRequest, CompareResponse, LeagueSettings, Meta,
    PlayerRow, Verdict, Week,
)
from engine import coach
from engine.advanced import DEFAULT_TEAMS, compare_pro, pro_table, upcoming_weeks, waiver_finds
from engine.compare import compare_players
from engine.data import load_game_logs, load_meta, load_players, load_schedule
from engine.scoring import SCORING, SCORING_PRESETS, add_fantasy_points

TODAY = date.fromisoformat(load_meta()["snapshot_date"])  # "today" = when the data was pulled

app = FastAPI(title="Rookie API", version="2.0.0",
              description="Fantasy basketball, explained. The engine decides; the AI explains.")

# The TypeScript frontend runs on a different port (or domain) than the API.
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["*"])

db.load_env()
limiter = PostgresLimiter(db.pool) if db.enabled() else UsageLimiter()


# --- Shared data -------------------------------------------------------------------------------

@lru_cache(maxsize=64)
def _scored(scoring_items: tuple, monday: date, teams: int):
    """Players, game logs and the Pro table under one league's settings (cached per setting)."""
    scoring = dict(scoring_items)
    players = add_fantasy_points(load_players(), scoring)
    logs = add_fantasy_points(load_game_logs(), scoring)
    table = pro_table(players, logs, load_schedule(), monday, teams=teams)
    return players, logs, table


def _league(s: LeagueSettings):
    """Resolve a request's league settings into the engine's inputs."""
    weeks = upcoming_weeks(load_schedule(), TODAY)
    monday = s.week or weeks[0]
    if monday not in weeks:
        raise HTTPException(422, f"Week must be one of: {', '.join(map(str, weeks))}")
    scoring = dict(SCORING_PRESETS.get(s.preset, SCORING)) if s.pro else dict(SCORING)
    if s.pro and s.scoring:
        unknown = set(s.scoring) - set(scoring)
        if unknown:
            raise HTTPException(422, f"Unknown stats in scoring: {', '.join(sorted(unknown))}")
        scoring.update(s.scoring)
    teams = s.teams if s.pro else DEFAULT_TEAMS
    players, logs, table = _scored(tuple(scoring.items()), monday, teams)
    return scoring, monday, players, logs, table


def _result(req: CompareRequest, scoring, players, logs, table) -> dict:
    try:
        result = compare_players(req.player_a, req.player_b, players, logs)
    except ValueError as e:  # unknown or ambiguous name, or the same player twice
        raise HTTPException(422, str(e))
    return compare_pro(result, table) if req.pro else result


# --- Endpoints --------------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "ai": coach_client() is not None, "database": _db_ok()}


def _db_ok() -> bool | None:
    """True if Postgres answers, False if it's configured but down, None if not configured."""
    if not db.enabled():
        return None
    try:
        with db.pool().connection() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:  # noqa: BLE001
        return False


@app.get("/api/meta", response_model=Meta)
def meta() -> Meta:
    weeks = upcoming_weeks(load_schedule(), TODAY)
    return Meta(
        snapshot_date=TODAY,
        weeks=[Week(monday=m, sunday=m + timedelta(days=6), is_current=m <= TODAY <= m + timedelta(days=6))
               for m in weeks],
        scoring_presets={name: dict(p) for name, p in SCORING_PRESETS.items()},
        default_teams=DEFAULT_TEAMS,
        session_limit=limiter.session_limit,
    )


@app.get("/api/players", response_model=list[PlayerRow])
def players(pro: bool = False, preset: str = "", week: date | None = None, teams: int = DEFAULT_TEAMS,
            search: str = "") -> list[PlayerRow]:
    _, _, ps, _, table = _league(LeagueSettings(pro=pro, preset=preset, week=week, teams=teams))
    df = (table if pro else ps).sort_values("WEEK_PROJ" if pro else "FPTS", ascending=False)
    if search:
        mask = (df["PLAYER_NAME"].str.contains(search, case=False, regex=False)
                | df["TEAM"].str.contains(search, case=False, regex=False))
        df = df[mask]
    return [_row(r, pro) for r in df.itertuples()]


@app.get("/api/waivers", response_model=list[PlayerRow])
def waivers(preset: str = "", week: date | None = None, teams: int = DEFAULT_TEAMS, limit: int = 10):
    _, _, _, _, table = _league(LeagueSettings(pro=True, preset=preset, week=week, teams=teams))
    return [_row(r, True) for r in waiver_finds(table, limit=min(limit, 50)).itertuples()]


@app.post("/api/compare", response_model=CompareResponse)
def compare(req: CompareRequest) -> CompareResponse:
    scoring, _, players, logs, table = _league(req)
    result = _result(req, scoring, players, logs, table)
    names = list(result["players"])  # the engine's canonical spelling (accents, full names)
    rows = players.set_index("PLAYER_NAME")
    ids = {n: int(rows.loc[n, "PLAYER_ID"]) for n in names}
    breakdown = {n: {s: round(float(rows.loc[n, s]) * w, 1) for s, w in scoring.items()} for n in names}
    recent = {n: [round(float(v), 1) for v in
                  logs[logs["PLAYER_ID"] == ids[n]].sort_values("GAME_DATE")["FPTS"]] for n in names}
    return CompareResponse(result=Verdict.from_engine(result), player_ids=ids, scoring=scoring, points_breakdown=breakdown,
                           recent_games=recent)


@app.post("/api/coach", response_model=CoachReply)
def ask_coach(req: CoachRequest, request: Request) -> CoachReply:
    scoring, _, players, logs, table = _league(req)
    result = _result(req, scoring, players, logs, table) if req.player_a and req.player_b else None
    facts = coach.build_facts(result, scoring)
    if req.pro:
        facts = coach.add_waivers(facts, table)
    # Look up anyone named in this question (or the last one, for "what about him?").
    recent = " ".join(m.text for m in req.history[-2:] if m.role == "user")
    facts = coach.add_mentions(facts, f"{recent} {req.question}", players, logs, table if req.pro else None)

    started = time.monotonic()
    client = coach_client()
    visitor = db.visitor_id(request.client.host if request.client else "unknown")
    rejected = 0
    if client is None:
        reply = CoachReply(text=coach.ask(facts, req.question).text, source="template", remaining=None)
    elif reason := limiter.blocked(visitor):
        note = f"{reason}, so here's Rookie's built-in summary instead. Everything else still works."
        reply = CoachReply(text=f"_{note}_\n\n{coach.template_answer(facts)}", source="limit",
                           remaining=limiter.remaining(visitor))
    else:
        history = [{"role": m.role, "text": m.text} for m in req.history[-coach.HISTORY_TURNS:]]
        answer = coach.ask(facts, req.question, client=client, history=history)
        if answer.source != "template":
            limiter.count(visitor)
        rejected = len(answer.rejected)
        reply = CoachReply(text=answer.text, source=answer.source, remaining=limiter.remaining(visitor))
    db.log_answer(visitor=visitor, mode="pro" if req.pro else "rookie", player_a=req.player_a,
                  player_b=req.player_b, question=req.question, answer=reply.text, source=reply.source,
                  rejected=rejected, ms=round((time.monotonic() - started) * 1000))
    return reply


# --- Helpers --------------------------------------------------------------------------------------

def _num(v, digits=1):
    return None if pd.isna(v) else round(float(v), digits)


def _row(r, pro: bool) -> PlayerRow:
    row = PlayerRow(player_id=int(r.PLAYER_ID), name=r.PLAYER_NAME, team=r.TEAM, position=r.POSITION,
                    games_played=int(r.GP), minutes=_num(r.MIN), fpts=_num(r.FPTS),
                    pts=_num(r.PTS), reb=_num(r.REB), ast=_num(r.AST), stl=_num(r.STL), blk=_num(r.BLK),
                    tov=_num(r.TOV))
    if pro:
        row.games_week, row.week_dates, row.projection = int(r.GAMES_WEEK), r.WEEK_DATES, _num(r.PROJ)
        row.week_projection, row.vor = _num(r.WEEK_PROJ), _num(r.VOR)
        row.availability, row.minutes_trend, row.status = _num(r.AVAILABILITY, 3), _num(r.MIN_TREND), r.STATUS
    return row


@lru_cache(maxsize=1)
def coach_client():
    """Gemini client from the GEMINI_API_KEY env var (or the local Streamlit secrets file), else None."""
    key = os.environ.get("GEMINI_API_KEY", "")
    secrets = Path(__file__).parent.parent / ".streamlit" / "secrets.toml"
    if not key and secrets.exists():
        key = tomllib.loads(secrets.read_text()).get("GEMINI_API_KEY", "")
    if not key or key == "paste-your-key-here":
        return None
    return coach.make_client(key)


# --- The website ------------------------------------------------------------------------------------
# In production one service serves both: /api/* above, and the built React app (web/dist) for
# everything else. Same origin, so no CORS. Mounted last so the API routes win.
WEB = Path(__file__).parent.parent / "web" / "dist"
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
