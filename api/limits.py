"""Usage caps for the coach, so one visitor (or a busy day) can't use up the free Gemini quota.

Keyed by visitor (IP address for now; a user id once there are accounts), so a
page refresh no longer resets the count the way the Streamlit session cap does.

Two versions with the same interface (blocked / count / remaining):
    PostgresLimiter  counts in Neon, so they survive restarts and are shared by every server
    UsageLimiter     counts in memory; used when there's no DATABASE_URL (local dev, tests)
"""

from datetime import date, datetime
import threading
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")  # Gemini's daily quota resets at midnight Pacific


class UsageLimiter:
    def __init__(self, per_visitor: int = 15, per_day: int = 400):
        self.session_limit, self.daily_limit = per_visitor, per_day
        self._day: date | None = None
        self._total = 0
        self._by_visitor: dict[str, int] = {}
        self._lock = threading.Lock()

    def _roll(self) -> None:
        today = datetime.now(PACIFIC).date()
        if self._day != today:  # a new day: everyone starts fresh
            self._day, self._total, self._by_visitor = today, 0, {}

    def blocked(self, visitor: str) -> str | None:
        """Why this visitor's next question can't use Gemini, or None if it can."""
        with self._lock:
            self._roll()
            if self._by_visitor.get(visitor, 0) >= self.session_limit:
                return f"You've used today's {self.session_limit} AI answers"
            if self._total >= self.daily_limit:
                return "The coach has hit today's AI limit"
            return None

    def count(self, visitor: str) -> None:
        with self._lock:
            self._roll()
            self._by_visitor[visitor] = self._by_visitor.get(visitor, 0) + 1
            self._total += 1

    def remaining(self, visitor: str) -> int:
        with self._lock:
            self._roll()
            return max(0, self.session_limit - self._by_visitor.get(visitor, 0))


class PostgresLimiter:
    """The same caps, counted in the coach_usage table (see api/migrations)."""

    def __init__(self, pool_factory, per_visitor: int = 15, per_day: int = 400):
        self.session_limit, self.daily_limit = per_visitor, per_day
        self._pool = pool_factory

    @staticmethod
    def _today() -> date:
        return datetime.now(PACIFIC).date()

    def blocked(self, visitor: str) -> str | None:
        with self._pool().connection() as conn:
            mine, total = conn.execute(
                """SELECT coalesce(sum(answers) FILTER (WHERE visitor = %s), 0), coalesce(sum(answers), 0)
                   FROM coach_usage WHERE day = %s""", (visitor, self._today())).fetchone()
        if mine >= self.session_limit:
            return f"You've used today's {self.session_limit} AI answers"
        if total >= self.daily_limit:
            return "The coach has hit today's AI limit"
        return None

    def count(self, visitor: str) -> None:
        with self._pool().connection() as conn:
            conn.execute(
                """INSERT INTO coach_usage (day, visitor, answers) VALUES (%s, %s, 1)
                   ON CONFLICT (day, visitor) DO UPDATE SET answers = coach_usage.answers + 1""",
                (self._today(), visitor))

    def remaining(self, visitor: str) -> int:
        with self._pool().connection() as conn:
            row = conn.execute("SELECT answers FROM coach_usage WHERE day = %s AND visitor = %s",
                               (self._today(), visitor)).fetchone()
        return max(0, self.session_limit - (row[0] if row else 0))
