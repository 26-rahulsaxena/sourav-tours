import sqlite3

import pytest

from core.db import table_names
from core.seed import seed_all

EXPECTED_TABLES = [
    "activity_log", "canned_replies", "cases", "contacts", "conversations", "faqs",
    "feedback", "messages", "payments", "staff", "vehicles",
]
NOW = "2026-11-24 10:00:00"


def test_all_tables_created(conn):
    assert table_names(conn) == EXPECTED_TABLES


def test_seed_counts_and_rates(conn):
    assert conn.execute("SELECT count(*) FROM vehicles").fetchone()[0] == 7
    assert conn.execute("SELECT count(*) FROM faqs").fetchone()[0] == 16  # 14 from doc + 2 fare examples
    assert conn.execute("SELECT count(*) FROM staff WHERE role='staff'").fetchone()[0] == 2
    assert conn.execute("SELECT name FROM staff WHERE role='proprietor'").fetchone()[0] == "Virender Yadav"
    row = conn.execute("SELECT standard_rate, beyond_rate FROM vehicles WHERE name='Fortuner'").fetchone()
    assert tuple(row) == (45, 46)


def test_seed_twice_keeps_owner_edits(conn):
    conn.execute("UPDATE vehicles SET standard_rate = 25 WHERE name = 'Innova Crysta'")
    seed_all(conn)
    assert conn.execute("SELECT count(*) FROM vehicles").fetchone()[0] == 7
    rate = conn.execute("SELECT standard_rate FROM vehicles WHERE name='Innova Crysta'").fetchone()[0]
    assert rate == 25


def test_customer_message_over_500_chars_blocked(conn):
    conn.execute("INSERT INTO conversations (started_at) VALUES (?)", (NOW,))
    conn.execute(
        "INSERT INTO messages (conversation_id, sender, text, created_at) VALUES (1, 'customer', ?, ?)",
        ("a" * 500, NOW),
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO messages (conversation_id, sender, text, created_at) VALUES (1, 'customer', ?, ?)",
            ("a" * 501, NOW),
        )


def test_contact_needs_consent_and_mobile_or_email(conn):
    conn.execute("INSERT INTO cases (reference, type, created_at) VALUES ('STS-0001', 'Query', ?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):  # no consent
        conn.execute(
            "INSERT INTO contacts (case_id, mobile, consent_given, consent_at) VALUES (1, '+919999999999', 0, ?)",
            (NOW,),
        )
    with pytest.raises(sqlite3.IntegrityError):  # no mobile and no email
        conn.execute("INSERT INTO contacts (case_id, consent_given, consent_at) VALUES (1, 1, ?)", (NOW,))


def test_status_and_booking_stage_values(conn):
    with pytest.raises(sqlite3.IntegrityError):  # old draft status no longer valid as case status
        conn.execute(
            "INSERT INTO cases (reference, type, status, created_at) VALUES ('STS-0002', 'Query', 'Contacted', ?)",
            (NOW,),
        )
    with pytest.raises(sqlite3.IntegrityError):  # booking stage only on Booking cases
        conn.execute(
            "INSERT INTO cases (reference, type, booking_stage, created_at) VALUES ('STS-0003', 'Query', 'Quote Sent', ?)",
            (NOW,),
        )


def test_purge_deletes_data_older_than_60_days(conn):
    from core.db import purge_old_data

    # Old: 61 days before 2026-11-24. New: today.
    for ref, when in (("STS-0001", "2026-09-24 10:00:00"), ("STS-0002", NOW)):
        conn.execute("INSERT INTO conversations (started_at) VALUES (?)", (when,))
        conv_id = conn.execute("SELECT max(conversation_id) FROM conversations").fetchone()[0]
        conn.execute("INSERT INTO messages (conversation_id, sender, text, created_at) VALUES (?, 'customer', 'hi', ?)", (conv_id, when))
        conn.execute("INSERT INTO cases (reference, conversation_id, type, created_at) VALUES (?, ?, 'Booking', ?)", (ref, conv_id, when))
        case_id = conn.execute("SELECT case_id FROM cases WHERE reference = ?", (ref,)).fetchone()[0]
        conn.execute("INSERT INTO contacts (case_id, mobile, consent_given, consent_at) VALUES (?, '+919999999999', 1, ?)", (case_id, when))
        conn.execute("INSERT INTO payments (case_id, stage, amount) VALUES (?, 'token', 2870)", (case_id,))

    purge_old_data(conn, today="2026-11-24")

    for table in ("conversations", "messages", "cases", "contacts", "payments"):
        assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 1, table
    assert conn.execute("SELECT reference FROM cases").fetchone()[0] == "STS-0002"


def test_local_rental_faq_has_no_etios(conn):
    answer = conn.execute("SELECT answer FROM faqs WHERE question LIKE '%local rental%'").fetchone()[0]
    assert "Etios" not in answer


def test_db_path_can_point_to_a_persistent_disk(monkeypatch, tmp_path):
    # Hosts with a persistent disk (Render, Railway, a VPS) set DB_PATH so data survives redeploys.
    import importlib
    import core.db
    monkeypatch.setenv("DB_PATH", str(tmp_path / "disk" / "sourav.db"))
    try:
        importlib.reload(core.db)
        assert core.db.DB_PATH == tmp_path / "disk" / "sourav.db"
        core.db.get_conn().close()
        assert (tmp_path / "disk" / "sourav.db").exists()
    finally:
        monkeypatch.delenv("DB_PATH")
        importlib.reload(core.db)
    assert core.db.DB_PATH == core.db.ROOT / "data" / "sourav.db"
