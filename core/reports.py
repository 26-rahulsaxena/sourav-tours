"""Step 7: canned replies, summary metrics and feedback summary (read-only numbers for staff)."""

from collections import Counter
from datetime import datetime, timedelta

from core.staff import ActionError


# ---------- Canned replies ----------

def canned_replies(conn):
    return conn.execute("SELECT reply_id, title, text FROM canned_replies WHERE active = 1 ORDER BY title").fetchall()


def add_canned_reply(conn, title, text):
    title, text = (title or "").strip(), (text or "").strip()
    if not title or not text:
        raise ActionError("A canned reply needs a title and a text.")
    with conn:
        conn.execute("INSERT INTO canned_replies (title, text) VALUES (?, ?)", (title, text))


# ---------- Summary metrics ----------

def _counts(conn, column):
    return {r[0]: r[1] for r in conn.execute(
        f"SELECT {column}, count(*) FROM cases WHERE {column} IS NOT NULL GROUP BY {column} ORDER BY count(*) DESC")}


def summary(conn):
    """Numbers for all cases still in the database (the last 60 days)."""
    one = lambda sql: conn.execute(sql).fetchone()[0]
    # Worked out in Python, so the same code runs on SQLite and Postgres (no julianday in Postgres).
    gaps = [(datetime.fromisoformat(r["first_response_at"]) - datetime.fromisoformat(r["created_at"]))
            .total_seconds() / 60
            for r in conn.execute("SELECT created_at, first_response_at FROM cases "
                                  "WHERE first_response_at IS NOT NULL").fetchall()]
    avg_first = sum(gaps) / len(gaps) if gaps else None
    return {
        "total": one("SELECT count(*) FROM cases"),
        "open": one("SELECT count(*) FROM cases WHERE status NOT IN ('Resolved', 'Closed')"),
        "after_hours": one("SELECT count(*) FROM cases WHERE after_hours = 1"),
        "confirmed": one("SELECT count(*) FROM cases WHERE booking_stage IN ('Booking Confirmed', 'Completed')"),
        "avg_first_reply_min": None if avg_first is None else round(avg_first),
        "conversations": one("SELECT count(*) FROM conversations"),
        "handed_over": one("SELECT count(*) FROM conversations WHERE status = 'Handed over'"),
        "by_status": _counts(conn, "status"),
        "by_type": _counts(conn, "type"),
        "by_reason": _counts(conn, "handoff_reason"),
    }


# ---------- Feedback ----------

def feedback_summary(conn, limit=10):
    """Thumbs up/down on bot answers, plus the latest thumbs-down answers to improve the FAQs."""
    # count(CASE ...) works on both databases (Postgres cannot sum a true/false comparison).
    up, down = conn.execute("SELECT count(CASE WHEN rating = 'up' THEN 1 END), "
                            "count(CASE WHEN rating = 'down' THEN 1 END) FROM feedback").fetchone()
    recent_down = conn.execute(
        "SELECT m.text, f.created_at FROM feedback f JOIN messages m ON m.message_id = f.message_id "
        "WHERE f.rating = 'down' ORDER BY f.feedback_id DESC LIMIT ?", (limit,)).fetchall()
    total = up + down
    return {"up": up, "down": down, "up_percent": round(100 * up / total) if total else None,
            "recent_down": recent_down}


# ---------- Charts on the staff dashboard ----------

def new_cases_by_day(conn, today, days=14):
    """New cases per day for the last `days` days up to `today`, oldest first: [(\"YYYY-MM-DD\", count), ...].
    Days without cases are 0. Grouped in Python so it runs on SQLite and Postgres alike."""
    start = today - timedelta(days=days - 1)
    counts = Counter(r[0][:10] for r in conn.execute(
        "SELECT created_at FROM cases WHERE created_at >= ?", (start.isoformat(),)))
    return [(d, counts.get(d, 0)) for d in ((start + timedelta(days=i)).isoformat() for i in range(days))]
