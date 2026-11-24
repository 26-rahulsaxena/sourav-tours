import sys
from pathlib import Path

import pytest

# Let tests import the "core" package from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.db import get_conn, init_db  # noqa: E402
from core.seed import seed_all  # noqa: E402


@pytest.fixture(autouse=True)
def never_use_live_database(monkeypatch):
    """Tests always use SQLite. Page tests read .streamlit/secrets.toml, and its [database] url
    would otherwise point them at the live Supabase database. An empty DATABASE_URL counts as
    "not set", and load_settings() never overwrites a value that is already there.
    (tests/test_postgres.py uses its own TEST_DATABASE_URL and a throw-away schema.)"""
    monkeypatch.setenv("DATABASE_URL", "")


@pytest.fixture
def conn():
    """Fresh in-memory database with schema and seed data for each test."""
    c = get_conn(":memory:")
    init_db(c)
    seed_all(c)
    yield c
    c.close()
