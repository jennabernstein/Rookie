"""Postgres (Neon) for the API: a connection pool, migrations, and the answer log.

Two connection strings, both written to .env.local by `neon deploy` / `neon checkout`:
    DATABASE_URL           pooled (PgBouncer, transaction mode): the app's normal queries
    DATABASE_URL_UNPOOLED  direct: migrations only

With no DATABASE_URL the API still runs: caps fall back to memory and nothing is logged.

Apply migrations:
    python -m api.db migrate
"""

import hashlib
import hmac
import os
from pathlib import Path
import sys

ROOT = Path(__file__).parent.parent
MIGRATIONS = Path(__file__).parent / "migrations"

_pool = None


def load_env(path: Path = ROOT / ".env.local") -> None:
    """Read KEY=VALUE lines into os.environ, without overriding anything already set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def enabled() -> bool:
    return bool(os.environ.get("DATABASE_URL"))


def pool():
    """One shared pool per process, opened on first use."""
    global _pool
    if _pool is None:
        from psycopg_pool import ConnectionPool
        _pool = ConnectionPool(
            os.environ["DATABASE_URL"],
            min_size=0,   # hold nothing open while idle, so Neon can scale to zero
            max_size=5,
            max_idle=60,
            check=ConnectionPool.check_connection,  # Neon may close idle connections; test before use
            kwargs={"prepare_threshold": None},     # PgBouncer transaction mode: no prepared statements
            open=True,
        )
    return _pool


def visitor_id(ip: str) -> str:
    """A keyed hash of the IP, so the database never stores addresses."""
    key = os.environ.get("VISITOR_SALT", "rookie-local-dev").encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()[:24]


def log_answer(**row) -> None:
    """Record one coach answer. Never let logging break the answer itself."""
    if not enabled():
        return
    try:
        with pool().connection() as conn:
            conn.execute(
                """INSERT INTO coach_log (visitor, mode, player_a, player_b, question, answer, source, rejected, ms)
                   VALUES (%(visitor)s, %(mode)s, %(player_a)s, %(player_b)s, %(question)s, %(answer)s,
                           %(source)s, %(rejected)s, %(ms)s)""",
                row,
            )
    except Exception as e:  # noqa: BLE001
        print(f"coach_log insert failed: {e}", file=sys.stderr)


def migrate() -> list[str]:
    """Apply any migrations not yet applied, in filename order, over the direct connection."""
    import psycopg
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ["DATABASE_URL"]
    applied = []
    with psycopg.connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                     "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name in done:
                continue
            with conn.transaction():
                conn.execute(f.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
            applied.append(f.name)
    return applied


if __name__ == "__main__":
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m api.db migrate")
    load_env()
    if not enabled():  # fine: the API then counts caps in memory
        print("No DATABASE_URL, so no migrations to run.")
        sys.exit(0)
    names = migrate()
    print("Applied: " + ", ".join(names) if names else "Already up to date.")
