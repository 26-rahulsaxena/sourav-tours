"""Database connection and set-up for Sourav Tours & Travels.

Local and tests: SQLite file (data/sourav.db, or DB_PATH).
Online: Supabase Postgres, when DATABASE_URL is set (core/pg.py makes it behave like SQLite).
"""

import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
# On a host with a persistent disk, set DB_PATH (for example /data/sourav.db) so data survives redeploys.
DB_PATH = Path(os.environ.get("DB_PATH") or ROOT / "data" / "sourav.db")
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def is_postgres(conn):
    return type(conn).__name__ == "PgConn"


def get_conn(db_path=None):
    """Open the database. Rows behave like dicts (row['name']) and tuples (row[0]).
    Postgres is used only when DATABASE_URL is set and no SQLite path is asked for."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url and db_path is None:
        from core.pg import PgConn  # psycopg is needed only for Postgres
        return PgConn(url)
    db_path = db_path or DB_PATH
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn):
    """Create all tables if they do not exist yet."""
    script = SCHEMA_PATH.read_text(encoding="utf-8")
    if is_postgres(conn):
        from core.pg import schema_to_pg
        script = schema_to_pg(script)
    conn.executescript(script)
    conn.commit()


# All chat, contact, case and payment data is deleted after this many days (decided 24 Nov 2026).
RETENTION_DAYS = 60


def purge_old_data(conn, today=None):
    """Delete conversations and cases older than RETENTION_DAYS.

    Deleting a conversation also deletes its messages and feedback.
    Deleting a case also deletes its contact, payments and activity log (ON DELETE CASCADE).
    `today` is 'YYYY-MM-DD' (only passed in tests). Returns rows deleted per table.
    """
    today = date.fromisoformat(today) if today else datetime.now(ZoneInfo("Asia/Kolkata")).date()
    # Times are ISO text ('2026-11-24 19:30:00'), so "before the cutoff day" is a plain text compare.
    cutoff = (today - timedelta(days=RETENTION_DAYS)).isoformat()

    deleted = {}
    for table, col in (("cases", "created_at"), ("conversations", "started_at"),
                       ("activity_log", "at")):
        cur = conn.execute(f"DELETE FROM {table} WHERE {col} < ?", (cutoff,))
        deleted[table] = cur.rowcount
    conn.commit()
    return deleted


def table_names(conn):
    if is_postgres(conn):
        sql = "SELECT table_name AS name FROM information_schema.tables WHERE table_schema = current_schema()"
    else:
        sql = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    return sorted(r["name"] for r in conn.execute(sql).fetchall())


if __name__ == "__main__":
    # Run:  python -m core.db   (creates the tables and seeds them)
    from core.seed import seed_all

    c = get_conn()
    init_db(c)
    seed_all(c)
    print("Database ready:", "Postgres (DATABASE_URL)" if is_postgres(c) else DB_PATH)
    print("Tables:", ", ".join(table_names(c)))
