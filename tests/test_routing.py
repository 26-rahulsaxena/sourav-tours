"""Step 6: auto-routing, after-hours queue, New and Waiting reminders."""

from datetime import datetime, timedelta

import pytest

from core import routing
from core import staff as S
from tests.test_staff import NIGHT, NOW, new_case


@pytest.fixture(autouse=True)
def offline_ai(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "offline")


def assigned_name(conn, case_id):
    return conn.execute("SELECT s.name FROM cases k LEFT JOIN staff s ON s.staff_id = k.assigned_staff_id "
                        "WHERE k.case_id = ?", (case_id,)).fetchone()[0]


def test_routes_to_fewest_open_cases_never_proprietor(conn):
    first, second, third = (new_case(conn) for _ in range(3))
    assert [assigned_name(conn, c) for c in (first, second, third)] == ["Staff A", "Staff B", "Staff A"]
    # Staff B resolves nothing, Staff A resolves both: next one goes to A (0 open) instead of B (1 open).
    S.set_status(conn, first, "Resolved", "Staff A", NOW)
    S.set_status(conn, third, "Resolved", "Staff A", NOW)
    assert assigned_name(conn, new_case(conn)) == "Staff A"
    log = conn.execute("SELECT by_user FROM activity_log WHERE action='assign'").fetchall()
    assert {r[0] for r in log} == {"system"}


def test_inactive_staff_not_routed(conn):
    conn.execute("UPDATE staff SET active = 0 WHERE name = 'Staff A'")
    assert assigned_name(conn, new_case(conn)) == "Staff B"
    conn.execute("UPDATE staff SET active = 0 WHERE name = 'Staff B'")
    case_id = new_case(conn)
    assert assigned_name(conn, case_id) is None  # no active staff: waits in New
    assert conn.execute("SELECT status FROM cases WHERE case_id=?", (case_id,)).fetchone()[0] == "New"


def test_after_hours_queue_goes_out_at_9am(conn):
    case_id = new_case(conn, now=NIGHT)
    row = conn.execute("SELECT status, after_hours FROM cases WHERE case_id=?", (case_id,)).fetchone()
    assert tuple(row) == ("New", 1)
    assert routing.route_new_cases(conn, datetime(2026, 11, 25, 8, 59)) == []
    assert routing.route_new_cases(conn, datetime(2026, 11, 25, 9, 0)) == ["STS-0001"]
    assert assigned_name(conn, case_id) == "Staff A"


def test_working_minutes():
    wm = routing.working_minutes
    assert wm(datetime(2026, 11, 24, 10, 0), datetime(2026, 11, 24, 12, 0)) == 120
    assert wm(datetime(2026, 11, 24, 17, 0), datetime(2026, 11, 25, 10, 0)) == 120  # 5-6 PM + 9-10 AM
    assert wm(datetime(2026, 11, 24, 22, 0), datetime(2026, 11, 25, 9, 30)) == 30


def test_new_reminder_after_2_working_hours(conn):
    new_case(conn, now=NIGHT)  # 10 PM
    assert routing.reminders(conn, datetime(2026, 11, 25, 10, 59)) == []
    [(ref, text)] = routing.reminders(conn, datetime(2026, 11, 25, 11, 0))
    assert ref == "STS-0001" and "2 working hours" in text


def test_new_reminder_stops_after_reply(conn):
    case_id = new_case(conn)
    S.send_reply(conn, case_id, "Hello", 1, "Staff A", NOW + timedelta(minutes=10))
    assert all("2 working hours" not in t for _, t in routing.reminders(conn, NOW + timedelta(hours=5)))


def test_waiting_reminder_after_24_hours(conn):
    case_id = new_case(conn)
    S.send_reply(conn, case_id, "Which date?", 1, "Staff A", NOW)
    assert routing.reminders(conn, NOW + timedelta(hours=23)) == []
    [(ref, text)] = routing.reminders(conn, NOW + timedelta(hours=24))
    assert "24 hours" in text
    # A second staff reply restarts the 24-hour clock.
    S.send_reply(conn, case_id, "Any update?", 1, "Staff A", NOW + timedelta(hours=24))
    assert routing.reminders(conn, NOW + timedelta(hours=30)) == []
