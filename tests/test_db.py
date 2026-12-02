"""Postgres (Neon): migrations, the usage caps and the answer log, against a real database.

Skipped unless .env.local has a DATABASE_URL (run `neon checkout dev --create`).
Uses its own visitor ids and deletes its rows afterwards, so it's safe on a dev branch.
"""

from pathlib import Path
import uuid

import pytest

from api import db
from api.limits import PostgresLimiter

ENV = Path(__file__).parent.parent / ".env.local"


def _read_env() -> dict:
    if not ENV.exists():
        return {}
    pairs = (line.partition("=") for line in ENV.read_text().splitlines())
    return {k.strip(): v.strip().strip('"') for k, sep, v in pairs if sep}


URLS = _read_env()
pytestmark = pytest.mark.skipif(not URLS.get("DATABASE_URL"), reason="no DATABASE_URL in .env.local")


@pytest.fixture(scope="module")
def neon(request):
    mp = pytest.MonkeyPatch()
    mp.setenv("DATABASE_URL", URLS["DATABASE_URL"])
    if URLS.get("DATABASE_URL_UNPOOLED"):
        mp.setenv("DATABASE_URL_UNPOOLED", URLS["DATABASE_URL_UNPOOLED"])
    db.migrate()
    yield db.pool()
    db._pool.close()
    db._pool = None
    mp.undo()


@pytest.fixture
def visitors(neon):
    made = []

    def new():
        made.append(f"test-{uuid.uuid4().hex[:12]}")
        return made[-1]
    yield new
    with neon.connection() as conn:
        conn.execute("DELETE FROM coach_usage WHERE visitor = ANY(%s)", (made,))
        conn.execute("DELETE FROM coach_log WHERE visitor = ANY(%s)", (made,))


def test_migrations_are_idempotent(neon):
    assert db.migrate() == []  # the fixture already applied them


def test_caps_count_per_visitor(neon, visitors):
    lim = PostgresLimiter(db.pool, per_visitor=2, per_day=10_000)
    a, b = visitors(), visitors()
    assert lim.blocked(a) is None and lim.remaining(a) == 2
    lim.count(a)
    lim.count(a)
    assert lim.remaining(a) == 0 and "2 AI answers" in lim.blocked(a)
    assert lim.blocked(b) is None and lim.remaining(b) == 2  # someone else is unaffected


def test_caps_survive_a_new_limiter(neon, visitors):
    """What the in-memory limiter can't do: a server restart keeps the count."""
    v = visitors()
    PostgresLimiter(db.pool, per_visitor=3).count(v)
    assert PostgresLimiter(db.pool, per_visitor=3).remaining(v) == 2


def test_answers_are_logged(neon, visitors):
    v = visitors()
    db.log_answer(visitor=v, mode="rookie", player_a="A", player_b="B", question="Why?",
                  answer="Because.", source="template", rejected=0, ms=5)
    with neon.connection() as conn:
        row = conn.execute("SELECT question, source FROM coach_log WHERE visitor = %s", (v,)).fetchone()
    assert row == ("Why?", "template")


def test_visitor_ids_hide_the_ip():
    vid = db.visitor_id("203.0.113.7")
    assert len(vid) == 24 and "." not in vid and vid == db.visitor_id("203.0.113.7") != db.visitor_id("203.0.113.8")
