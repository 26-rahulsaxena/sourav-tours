"""Shared start-up code for the Streamlit pages (chat, staff, and later the ticket page)."""

import hmac
import json
import os

import streamlit as st

from core.db import get_conn, init_db, purge_old_data
from core.seed import seed_all


def load_settings():
    """Copy [ai], [staff], [email] and [database] values from .streamlit/secrets.toml into env vars
    ([database] url becomes DATABASE_URL). core/ code reads env only, so it also works in tests.
    A sub-table such as [staff.passcodes] is stored as JSON (STAFF_PASSCODES)."""
    try:
        for section in ("ai", "staff", "email", "database"):
            for key, value in st.secrets.get(section, {}).items():
                text = json.dumps(dict(value)) if hasattr(value, "items") else str(value)
                os.environ.setdefault(f"{section.upper()}_{key.upper()}", text)
    except Exception:
        pass  # no secrets file: AI offline, staff page locked


@st.cache_resource(ttl=24 * 60 * 60)  # seconds: once a day
def setup_database():
    """Create tables, seed, delete data older than 60 days. Runs at app start and then once a day
    (ttl), so the 60-day rule also holds on a server that runs for months without a restart."""
    c = get_conn()
    init_db(c)
    seed_all(c)
    purge_old_data(c)
    c.close()
    return True


def start():
    """Call at the top of every page. Returns a database connection."""
    load_settings()
    setup_database()
    if os.environ.get("DATABASE_URL"):
        # Supabase: one connection per visitor session, reused on every rerun (opening a new
        # network connection on each click would be slow). core/pg.py reopens it if it drops.
        if "_db" not in st.session_state:
            st.session_state._db = get_conn()
        return st.session_state._db
    return get_conn()


def passcode_ok(name, entered):
    """Each staff member has their own passcode in [staff.passcodes] ("Name" = "passcode").
    A name with no passcode set cannot log in."""
    try:
        expected = str(json.loads(os.environ.get("STAFF_PASSCODES") or "{}").get(name, ""))
    except (ValueError, AttributeError):
        expected = ""  # broken setting: nobody gets in
    return bool(expected) and hmac.compare_digest(entered.encode(), expected.encode())
