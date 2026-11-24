"""Step 6: auto-routing, reminders and the after-hours queue.

Working hours are 9 AM to 6 PM (cases.OPEN_HOUR / CLOSE_HOUR), every day.
Streamlit has no background jobs, so route_new_cases() runs when a case is created and
each time the staff dashboard refreshes (every 30 seconds). That is how the after-hours
queue goes out from 9 AM.
"""

from datetime import datetime, time, timedelta

from core import staff as S
from core.cases import CLOSE_HOUR, OPEN_HOUR, is_after_hours

NEW_REMINDER_WORK_MINUTES = 2 * 60   # no staff reply within 2 working hours
WAITING_REMINDER = timedelta(hours=24)  # customer has not answered for 24 hours


def pick_staff(conn):
    """Active staff (role 'staff', not the proprietor) with the fewest open cases. Tie: lowest id."""
    placeholders = ",".join("?" * len(S.OPEN_STATUSES))
    return conn.execute(
        f"SELECT s.staff_id, s.name FROM staff s "
        f"LEFT JOIN cases k ON k.assigned_staff_id = s.staff_id AND k.status IN ({placeholders}) "
        f"WHERE s.active = 1 AND s.role = 'staff' "
        f"GROUP BY s.staff_id ORDER BY count(k.case_id), s.staff_id LIMIT 1", S.OPEN_STATUSES).fetchone()


def route_new_cases(conn, now):
    """Assign every unassigned New case, High priority and oldest first. Outside working hours
    nothing moves: cases wait in New (flagged After hours). Returns the routed references."""
    if is_after_hours(now):
        return []
    rows = conn.execute(
        "SELECT case_id, reference FROM cases WHERE status = 'New' AND assigned_staff_id IS NULL "
        "ORDER BY CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, created_at").fetchall()
    routed = []
    for row in rows:
        who = pick_staff(conn)
        if who is None:  # no active staff: cases stay in New for manual assignment
            break
        S.assign(conn, row["case_id"], who["staff_id"], "system", now)
        routed.append(row["reference"])
    return routed


def working_minutes(start, end):
    """Minutes between start and end that fall inside 9 AM to 6 PM."""
    total, day = 0.0, start.date()
    while day <= end.date():
        a = max(start, datetime.combine(day, time(OPEN_HOUR)))
        b = min(end, datetime.combine(day, time(CLOSE_HOUR)))
        total += max((b - a).total_seconds(), 0) / 60
        day += timedelta(days=1)
    return total


def reminders(conn, now):
    """List of (reference, text) for the dashboard."""
    out = []
    for r in conn.execute(
            "SELECT k.reference, k.created_at, s.name FROM cases k LEFT JOIN staff s "
            "ON s.staff_id = k.assigned_staff_id WHERE k.status IN ('New', 'Assigned') "
            "AND k.first_response_at IS NULL ORDER BY k.created_at"):
        if working_minutes(datetime.fromisoformat(r["created_at"]), now) >= NEW_REMINDER_WORK_MINUTES:
            out.append((r["reference"], f"No reply yet after 2 working hours ({r['name'] or 'not assigned'})."))

    # Waiting clock starts at the last staff reply or the last move to Waiting for Customer.
    for r in conn.execute(
            "SELECT k.reference, max(l.at) AS since FROM cases k JOIN activity_log l ON l.case_id = k.case_id "
            "WHERE k.status = 'Waiting for Customer' AND (l.action = 'reply' OR "
            "(l.action = 'status' AND l.new_value = 'Waiting for Customer')) GROUP BY k.case_id ORDER BY since"):
        if now - datetime.fromisoformat(r["since"]) >= WAITING_REMINDER:
            out.append((r["reference"], "Customer has not replied for 24 hours. Follow up or close the case."))
    return out
