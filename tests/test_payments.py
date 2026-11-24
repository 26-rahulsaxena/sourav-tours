import pytest

from core.payments import create_payment_rows, payment_schedule


def test_T11_schedule_for_14350():
    s = payment_schedule(14350)
    assert s == {"token": 2870, "pickup": 2870, "final": 8610}


def test_parts_always_add_up():
    for total in (1, 999, 4801, 14351, 18000, 123457):
        s = payment_schedule(total)
        assert s["token"] + s["pickup"] + s["final"] == total


def test_bad_total_rejected():
    for bad in (0, -100, 1000.5, "14350"):
        with pytest.raises(ValueError):
            payment_schedule(bad)


def test_payment_rows_saved_as_due(conn):
    conn.execute(
        "INSERT INTO cases (reference, type, created_at) VALUES ('STS-0001', 'Booking', '2026-11-24 10:00:00')"
    )
    create_payment_rows(conn, 1, 14350)
    rows = conn.execute("SELECT stage, amount, status FROM payments ORDER BY payment_id").fetchall()
    assert [tuple(r) for r in rows] == [
        ("token", 2870, "Due"),
        ("pickup", 2870, "Due"),
        ("final", 8610, "Due"),
    ]
