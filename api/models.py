"""Request and response shapes for the API.

These are the contract with the frontend: FastAPI publishes them as an OpenAPI
schema, and the TypeScript app generates its types from that schema, so the two
sides can't drift apart silently.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


# --- Requests ----------------------------------------------------------------------------------

class LeagueSettings(BaseModel):
    pro: bool = False
    preset: str = Field("", description="A scoring preset name from /api/meta (Pro only)")
    week: date | None = Field(None, description="Monday of the week (Pro only); default this week")
    teams: int = Field(12, ge=6, le=20, description="Teams in the league (Pro only)")
    scoring: dict[str, float] | None = Field(None, description="Override points per stat (Pro only)")


class CompareRequest(LeagueSettings):
    player_a: str = Field(min_length=2, max_length=80)
    player_b: str = Field(min_length=2, max_length=80)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=4000)


class CoachRequest(LeagueSettings):
    question: str = Field(min_length=1, max_length=500)
    player_a: str | None = Field(None, max_length=80, description="The matchup on screen, if any")
    player_b: str | None = Field(None, max_length=80)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


# --- Responses -----------------------------------------------------------------------------------

class Week(BaseModel):
    monday: date
    sunday: date
    is_current: bool


class Meta(BaseModel):
    snapshot_date: date
    weeks: list[Week]
    scoring_presets: dict[str, dict[str, float]]
    default_teams: int
    session_limit: int


class PlayerRow(BaseModel):
    player_id: int
    name: str
    team: str
    position: str
    games_played: int
    minutes: float | None
    fpts: float | None
    pts: float | None
    reb: float | None
    ast: float | None
    stl: float | None
    blk: float | None
    tov: float | None
    # Pro mode only
    games_week: int | None = None
    week_dates: str | None = None
    projection: float | None = None
    week_projection: float | None = None
    vor: float | None = None
    availability: float | None = None
    minutes_trend: float | None = None
    status: str | None = None


class PlayerProfile(BaseModel):
    name: str
    team: str
    position: str
    games_played: int
    minutes: float
    season_fpts: float
    recent_fpts: float
    recent_games: int
    trend: float
    trend_label: Literal["heating up", "cooling off", "steady"]
    consistency_spread: float | None
    floor: float | None
    ceiling: float | None
    projection: float
    season_stats: dict[str, float]
    # Pro mode only
    games_week: int | None = None
    week_dates: str | None = None
    back_to_backs: int | None = None
    availability: float | None = None
    status: str | None = None
    expected_games: float | None = None
    week_projection: float | None = None
    minutes_recent: float | None = None
    minutes_trend: float | None = None
    vor: float | None = None


class Factor(BaseModel):
    factor: str
    winner: str | None
    difference: float
    values: dict[str, float] = Field(description="Each player's value, keyed by name")


class Verdict(BaseModel):
    mode: Literal["rookie", "pro"]
    pick: str
    verdict: Literal["clear edge", "toss-up"]
    margin: float
    margin_unit: str
    pick_reason: str
    method: str
    warnings: list[str]
    players: dict[str, PlayerProfile]
    factors: list[Factor]

    @classmethod
    def from_engine(cls, r: dict) -> "Verdict":
        names = list(r["players"])
        return cls(
            mode=r.get("mode", "rookie"), pick=r["pick"], verdict=r["verdict"], margin=r["margin"],
            margin_unit=r.get("margin_unit", "pts / game"), pick_reason=r["pick_reason"], method=r["method"],
            warnings=r.get("warnings", []), players=r["players"],
            factors=[Factor(factor=f["factor"], winner=f["winner"], difference=f["difference"],
                            values={n: f[n] for n in names}) for f in r["factors"]],
        )


class CompareResponse(BaseModel):
    result: Verdict
    player_ids: dict[str, int] = Field(description="NBA player id per name, for headshots")
    scoring: dict[str, float]
    points_breakdown: dict[str, dict[str, float]] = Field(description="Fantasy points per game from each stat")
    recent_games: dict[str, list[float]] = Field(description="Fantasy points per recent game, oldest first")


class CoachReply(BaseModel):
    text: str = Field(description="Markdown")
    source: str = Field(description="The Gemini model that answered, 'template' (AI offline) or 'limit'")
    remaining: int | None = Field(description="AI answers left for this visitor; null if AI is off")
