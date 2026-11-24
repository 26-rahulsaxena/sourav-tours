"""Ticket page logic (step 5): find a case by reference + mobile (or email), show the thread, take replies.

The customer never sees internal notes: the thread comes from staff.public_thread(), which reads
only internal = 0 rows.
"""

from core import cases, rules
from core import staff as S

NOT_FOUND = "We could not find a ticket with these details. Please check your reference number and mobile."


def find_case(conn, reference, mobile_or_email, tries, now):
    """Return (case row, None) if the reference matches the mobile or email given at handoff,
    else (None, error text). tries = this session's lookup times, so guessing is rate limited."""
    if rules.rate_limited(tries, now):
        return None, "Too many tries. Please wait a few minutes and try again."
    tries.append(now)
    reference = (reference or "").strip().upper()
    value = (mobile_or_email or "").strip()
    mobile = cases.normalise_mobile(value)
    if not reference or not value:
        return None, NOT_FOUND
    row = conn.execute(
        "SELECT k.* FROM cases k JOIN contacts c ON c.case_id = k.case_id "
        "WHERE k.reference = ? AND k.conversation_id IS NOT NULL "
        "AND (c.mobile = ? OR lower(c.email) = lower(?))",
        (reference, mobile, value)).fetchone()
    return (row, None) if row else (None, NOT_FOUND)


def customer_reply(conn, case_id, text, sent_at, now):
    """Add a customer reply to the case. Same limits as the chat: 500 characters, 20 per 10 minutes.
    sent_at is this session's list of message times (the page keeps it). Returns an error text or None."""
    text = (text or "").strip()
    if not text:
        return "Please type a message."
    if rules.too_long(text):
        return f"Please keep your message under {rules.MAX_CHARS} characters."
    if rules.rate_limited(sent_at, now):
        return "You have sent too many messages. Please wait a few minutes and try again."
    sent_at.append(now)
    case = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if case["status"] == "Closed":
        return "This case is closed. Please start a new chat or call us."
    cases.add_message(conn, case["conversation_id"], "customer", text, now)
    with conn:
        S._log(conn, case_id, "customer_reply", None, text[:100], "customer", now)
        # The customer answered, so the case is back with staff.
        if case["status"] in ("Waiting for Customer", "Resolved"):
            conn.execute("UPDATE cases SET status = 'In Progress', resolved_at = NULL WHERE case_id = ?",
                         (case_id,))
            S._log(conn, case_id, "status", case["status"], "In Progress", "customer", now)
    return None
