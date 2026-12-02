"""Usage caps for the coach, so one visitor (or a busy day) can't use up the free Gemini quota.

Keyed by visitor (IP address for now; a user id once there are accounts), so a
page refresh no longer resets the count the way the Streamlit session cap does.

Counts live in memory here, which resets when the server restarts and doesn't
share across several servers. Step 2 moves them into Postgres; the interface
(blocked / count / remaining) stays the same.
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
