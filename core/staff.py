"""Staff actions on cases. Every change is written to activity_log with time and staff name.

Nothing here sends anything by itself: a reply is saved (and emailed) only when the page calls
send_reply() after staff clicks Send.
"""

from datetime import datetime

from core import mailer
from core.cases import ts
from core.payments import payment_schedule

CASE_STATUSES = ["New", "Assigned", "In Progress", "Waiting for Customer", "Resolved", "Closed"]
BOOKING_STAGES = ["Contacted", "Quote Sent", "Booking Confirmed", "Completed", "Cancelled"]
OPEN_STATUSES = ("New", "Assigned", "In Progress", "Waiting for Customer")
VIEWS = ["New", "Assigned to me", "All open", "Waiting for customer", "Resolved"]


class ActionError(Exception):
    """A staff action that breaks a business rule (shown to staff as an error)."""


def _log(conn, case_id, action, old, new, by_user, now):
    conn.execute("INSERT INTO activity_log (case_id, action, old_value, new_value, by_user, at) "
                 "VALUES (?, ?, ?, ?, ?, ?)",
                 (case_id, action, None if old is None else str(old),
                  None if new is None else str(new), by_user, ts(now)))


def _case(conn, case_id):
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise ActionError("Case not found.")
    return row


# ---------- Reading ----------

def staff_list(conn, active_only=True):
    sql = "SELECT * FROM staff" + (" WHERE active = 1" if active_only else "") + " ORDER BY staff_id"
    return conn.execute(sql).fetchall()


def inbox(conn, view, me_id=None):
    """Rows for one inbox view. High priority first, then oldest first."""
    where = {
        "New": "k.status = 'New'",
        "Assigned to me": "k.assigned_staff_id = :me AND k.status IN ('New','Assigned','In Progress','Waiting for Customer')",
        "All open": "k.status IN ('New','Assigned','In Progress','Waiting for Customer')",
        "Waiting for customer": "k.status = 'Waiting for Customer'",
        "Resolved": "k.status IN ('Resolved','Closed')",
    }[view]
    sql = f"""
        SELECT k.case_id, k.reference, k.channel, c.customer_name, k.type, k.priority, k.status,
               k.booking_stage, k.created_at, k.after_hours, k.duplicate_flag, k.system_flag,
               s.name AS assigned_to
        FROM cases k
        LEFT JOIN contacts c ON c.case_id = k.case_id
        LEFT JOIN staff s ON s.staff_id = k.assigned_staff_id
        WHERE {where}
        ORDER BY CASE k.priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, k.created_at
    """
    return conn.execute(sql, {"me": me_id}).fetchall()


def count_new(conn):
    return conn.execute("SELECT count(*) FROM cases WHERE status = 'New'").fetchone()[0]


def waiting_text(created_at, now):
    """'2 h 15 m' since the case was created."""
    minutes = int((now - datetime.fromisoformat(created_at)).total_seconds() // 60)
    days, rest = divmod(max(minutes, 0), 24 * 60)
    hours, mins = divmod(rest, 60)
    return f"{days} d {hours} h" if days else f"{hours} h {mins} m"


def case_detail(conn, case_id):
    """Case row, contact row, all messages (staff view includes internal notes), payments, log."""
    case = _case(conn, case_id)
    contact = conn.execute("SELECT * FROM contacts WHERE case_id = ?", (case_id,)).fetchone()
    messages = conn.execute(
        "SELECT m.*, s.name AS staff_name FROM messages m LEFT JOIN staff s ON s.staff_id = m.staff_id "
        "WHERE m.conversation_id = ? ORDER BY m.message_id", (case["conversation_id"],)).fetchall()
    payments = conn.execute(
        "SELECT * FROM payments WHERE case_id = ? ORDER BY CASE stage WHEN 'token' THEN 0 "
        "WHEN 'pickup' THEN 1 ELSE 2 END", (case_id,)).fetchall()
    log = conn.execute("SELECT * FROM activity_log WHERE case_id = ? ORDER BY log_id DESC",
                       (case_id,)).fetchall()
    return case, contact, messages, payments, log


def public_thread(conn, case_id):
    """What the customer may see (ticket page): customer messages and staff replies. No internal notes."""
    case = _case(conn, case_id)
    return conn.execute(
        "SELECT sender, text, created_at FROM messages WHERE conversation_id = ? AND internal = 0 "
        "AND sender IN ('customer', 'staff') ORDER BY message_id", (case["conversation_id"],)).fetchall()


# ---------- Actions ----------

def customer_answered(conn, case_id, text, now):
    """Log a customer message on a case (chat or ticket page). A waiting or resolved case goes back to staff."""
    case = _case(conn, case_id)
    with conn:
        _log(conn, case_id, "customer_reply", None, text[:100], "customer", now)
        if case["status"] in ("Waiting for Customer", "Resolved"):
            conn.execute("UPDATE cases SET status = 'In Progress', resolved_at = NULL WHERE case_id = ?",
                         (case_id,))
            _log(conn, case_id, "status", case["status"], "In Progress", "customer", now)


def send_reply(conn, case_id, text, staff_id, staff_name, now):
    """Save a staff reply to the customer. Status moves to Waiting for Customer.
    The reply always goes on the ticket page. If the customer gave an email, it is also emailed.
    Returns None (no email on the case) or a message about the email for the page."""
    text = (text or "").strip()
    if not text:
        raise ActionError("Reply is empty.")
    case = _case(conn, case_id)
    contact = conn.execute("SELECT customer_name, email FROM contacts WHERE case_id = ?", (case_id,)).fetchone()
    with conn:
        conn.execute("INSERT INTO messages (conversation_id, sender, text, internal, created_at, staff_id) "
                     "VALUES (?, 'staff', ?, 0, ?, ?)", (case["conversation_id"], text, ts(now), staff_id))
        if case["first_response_at"] is None:
            conn.execute("UPDATE cases SET first_response_at = ? WHERE case_id = ?", (ts(now), case_id))
        if case["status"] != "Waiting for Customer":
            conn.execute("UPDATE cases SET status = 'Waiting for Customer' WHERE case_id = ?", (case_id,))
            _log(conn, case_id, "status", case["status"], "Waiting for Customer", staff_name, now)
        _log(conn, case_id, "reply", None, text[:100], staff_name, now)

    if not (contact and contact["email"]):
        return None
    # Email after the reply is committed: a mail failure never loses the ticket-page reply.
    result = mailer.send_email(contact["email"], f"Reply on your enquiry {case['reference']} - Sourav Tours & Travels",
                               mailer.reply_body(contact["customer_name"], case["reference"], text))
    with conn:
        _log(conn, case_id, "email", None, result, staff_name, now)
    return {"sent": f"Reply sent. Email sent to {contact['email']}.",
            "failed": "Reply sent on the ticket page, but the email could not be sent. Please call the customer.",
            "off": "Reply sent on the ticket page. Email is not set up yet, so no email went out.",
            }[result]


def add_note(conn, case_id, text, staff_id, staff_name, now):
    """Internal note: staff only, never shown on the ticket page."""
    text = (text or "").strip()
    if not text:
        raise ActionError("Note is empty.")
    case = _case(conn, case_id)
    with conn:
        conn.execute("INSERT INTO messages (conversation_id, sender, text, internal, created_at, staff_id) "
                     "VALUES (?, 'staff', ?, 1, ?, ?)", (case["conversation_id"], text, ts(now), staff_id))
        _log(conn, case_id, "note", None, text[:100], staff_name, now)


def set_status(conn, case_id, status, staff_name, now):
    if status not in CASE_STATUSES:
        raise ActionError("Unknown status.")
    case = _case(conn, case_id)
    if case["status"] == status:
        return
    resolved_at = ts(now) if status in ("Resolved", "Closed") else None
    with conn:
        conn.execute("UPDATE cases SET status = ?, resolved_at = ? WHERE case_id = ?",
                     (status, resolved_at, case_id))
        _log(conn, case_id, "status", case["status"], status, staff_name, now)


def is_proprietor(conn, staff_name):
    row = conn.execute("SELECT role FROM staff WHERE name = ? AND active = 1", (staff_name,)).fetchone()
    return row is not None and row["role"] == "proprietor"


def assign(conn, case_id, staff_id, staff_name, now):
    """Assign or reassign. A New case moves to Assigned. Any staff member may assign a case nobody
    has yet; once a case has an owner, only the proprietor may move it to someone else."""
    case = _case(conn, case_id)
    if case["assigned_staff_id"] and not is_proprietor(conn, staff_name):
        raise ActionError("This case is already assigned. Only the proprietor can reassign it.")
    new = conn.execute("SELECT name FROM staff WHERE staff_id = ? AND active = 1", (staff_id,)).fetchone()
    if new is None:
        raise ActionError("Choose an active staff member.")
    if case["assigned_staff_id"] == staff_id:
        return
    old = conn.execute("SELECT name FROM staff WHERE staff_id = ?", (case["assigned_staff_id"],)).fetchone()
    with conn:
        conn.execute("UPDATE cases SET assigned_staff_id = ? WHERE case_id = ?", (staff_id, case_id))
        _log(conn, case_id, "assign", old["name"] if old else None, new["name"], staff_name, now)
        if case["status"] == "New":
            conn.execute("UPDATE cases SET status = 'Assigned' WHERE case_id = ?", (case_id,))
            _log(conn, case_id, "status", "New", "Assigned", staff_name, now)


def convert_to_booking(conn, case_id, staff_name, now):
    case = _case(conn, case_id)
    if case["type"] != "Query":
        raise ActionError("Only a Query can be converted to a booking.")
    with conn:
        conn.execute("UPDATE cases SET type = 'Booking' WHERE case_id = ?", (case_id,))
        _log(conn, case_id, "type", "Query", "Booking", staff_name, now)


def save_booking_details(conn, case_id, notes, staff_name, now):
    case = _case(conn, case_id)
    if (case["notes"] or "") == (notes or ""):
        return
    with conn:
        conn.execute("UPDATE cases SET notes = ? WHERE case_id = ?", (notes or None, case_id))
        _log(conn, case_id, "notes", case["notes"], notes, staff_name, now)


def set_quote(conn, case_id, amount, staff_name, now):
    """Staff sets the quote. Creates (or recalculates) the 20/20/60 payment rows."""
    case = _case(conn, case_id)
    if case["type"] != "Booking":
        raise ActionError("A quote can only be set on a Booking case.")
    schedule = payment_schedule(amount)  # raises ValueError for a bad amount
    paid = conn.execute("SELECT count(*) FROM payments WHERE case_id = ? AND status != 'Due'",
                        (case_id,)).fetchone()[0]
    if paid:
        raise ActionError("A payment is already recorded, so the quote cannot be changed here.")
    with conn:
        conn.execute("UPDATE cases SET quote_amount = ? WHERE case_id = ?", (amount, case_id))
        conn.execute("DELETE FROM payments WHERE case_id = ?", (case_id,))
        conn.executemany("INSERT INTO payments (case_id, stage, amount, status) VALUES (?, ?, ?, 'Due')",
                         [(case_id, s, a) for s, a in schedule.items()])
        _log(conn, case_id, "quote", case["quote_amount"], amount, staff_name, now)


def record_payment(conn, case_id, stage, staff_name, now):
    """Mark one payment stage as Paid (staff enters it after receiving the money)."""
    row = conn.execute("SELECT * FROM payments WHERE case_id = ? AND stage = ?", (case_id, stage)).fetchone()
    if row is None:
        raise ActionError("Set the quote first.")
    if row["status"] != "Due":
        raise ActionError(f"This payment is already {row['status']}.")
    with conn:
        conn.execute("UPDATE payments SET status = 'Paid', paid_on = ? WHERE payment_id = ?",
                     (ts(now), row["payment_id"]))
        _log(conn, case_id, "payment", "Due", f"{stage} Paid Rs {row['amount']}", staff_name, now)


def mark_refunded(conn, case_id, staff_name, now):
    row = conn.execute("SELECT * FROM payments WHERE case_id = ? AND stage = 'token'", (case_id,)).fetchone()
    if row is None or row["status"] != "Refund due":
        raise ActionError("No token refund is due.")
    with conn:
        conn.execute("UPDATE payments SET status = 'Refunded', paid_on = ? WHERE payment_id = ?",
                     (ts(now), row["payment_id"]))
        _log(conn, case_id, "payment", "Refund due", "token Refunded", staff_name, now)


def set_booking_stage(conn, case_id, stage, staff_name, now):
    """Booking Confirmed only after the token is Paid. Cancelled marks a paid token for full refund."""
    if stage not in BOOKING_STAGES:
        raise ActionError("Unknown booking stage.")
    case = _case(conn, case_id)
    if case["type"] != "Booking":
        raise ActionError("Booking stage is only for Booking cases.")
    if case["booking_stage"] == stage:
        return
    token = conn.execute("SELECT * FROM payments WHERE case_id = ? AND stage = 'token'", (case_id,)).fetchone()
    if stage == "Booking Confirmed" and (token is None or token["status"] != "Paid"):
        raise ActionError("Record the token payment before setting Booking Confirmed.")
    with conn:
        conn.execute("UPDATE cases SET booking_stage = ? WHERE case_id = ?", (stage, case_id))
        _log(conn, case_id, "booking_stage", case["booking_stage"], stage, staff_name, now)
        pickup = conn.execute("SELECT status FROM payments WHERE case_id = ? AND stage = 'pickup'",
                              (case_id,)).fetchone()
        trip_started = pickup is not None and pickup["status"] == "Paid"
        if stage == "Cancelled" and token is not None and token["status"] == "Paid" and not trip_started:
            # Policy: cancelled before the trip starts = full token refund.
            # If the pickup payment is already recorded the trip has started, so staff decides.
            conn.execute("UPDATE payments SET status = 'Refund due' WHERE payment_id = ?", (token["payment_id"],))
            _log(conn, case_id, "payment", "Paid", "token Refund due", staff_name, now)


def delete_customer_data(conn, case_id, typed_ref, staff_name, now):
    """Delete a customer's data for good: the case with its contact, payments and history (ON DELETE
    CASCADE), and the chat with its messages and feedback. Same as the 60-day clean-up, done early on
    request. Staff must type the case reference to confirm. One log line without personal data stays."""
    case = _case(conn, case_id)
    if typed_ref.strip().upper() != case["reference"]:
        raise ActionError(f"Type {case['reference']} to confirm.")
    with conn:
        conn.execute("DELETE FROM cases WHERE case_id = ?", (case_id,))
        conv = case["conversation_id"]
        if conv and not conn.execute("SELECT 1 FROM cases WHERE conversation_id = ?", (conv,)).fetchone():
            conn.execute("DELETE FROM conversations WHERE conversation_id = ?", (conv,))
        _log(conn, None, "delete", None, f"{case['reference']} customer data deleted", staff_name, now)
    return f"{case['reference']}: customer data deleted."
