"""Conversations, messages, feedback and case creation (all saved in SQLite)."""

import re
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
OPEN_HOUR, CLOSE_HOUR = 9, 18  # working hours 9 AM to 6 PM

SERVICE_TYPES = [
    "Local rental", "Airport transfer", "Railway transfer", "Outstation trip",
    "Corporate or event transport", "Customised tour arrangement",
]
CLOSED_STATUSES = ("Resolved", "Closed")


# ---------- Time helpers ----------

def now_ist():
    """Current time in India, without timezone info (the server may run in UTC)."""
    return datetime.now(IST).replace(tzinfo=None, microsecond=0)


def ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def is_after_hours(dt):
    return not (OPEN_HOUR <= dt.hour < CLOSE_HOUR)


def reply_time_text(dt):
    if is_after_hours(dt):
        return "Our office is closed now. Our team will reply from 9 AM on the next working day."
    return "Our team works from 9 AM to 6 PM and will reply on the ticket page."


def priority_from_travel_date(travel_date, today):
    """High: within 2 days. Medium: 3 to 7 days. Low: more than 7 days."""
    days = (travel_date - today).days
    if days <= 2:
        return "High"
    if days <= 7:
        return "Medium"
    return "Low"


# ---------- Validation ----------

def normalise_mobile(raw):
    """Return +91XXXXXXXXXX for a valid Indian mobile, else None."""
    s = re.sub(r"[\s\-()]", "", raw or "")
    if s.startswith("+91"):
        s = s[3:]
    elif s.startswith("91") and len(s) == 12:
        s = s[2:]
    elif s.startswith("0") and len(s) == 11:
        s = s[1:]
    return "+91" + s if re.fullmatch(r"[6-9]\d{9}", s) else None


def valid_email(raw):
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", raw or "") is not None


def _contact_errors(form, mobile_required):
    errors = []
    mobile = normalise_mobile(form.get("mobile")) if form.get("mobile") else None
    email = (form.get("email") or "").strip() or None
    if form.get("mobile") and not mobile:
        errors.append("Please enter a valid 10-digit Indian mobile number.")
    if email and not valid_email(email):
        errors.append("Please enter a valid email address.")
    if mobile_required and not form.get("mobile"):
        errors.append("Mobile number is required.")
    if not mobile_required and not form.get("mobile") and not email:
        errors.append("Please give a mobile number or an email.")
    if not form.get("consent"):
        errors.append("Please tick the consent line so our team can contact you.")
    contact = {"customer_name": (form.get("name") or "").strip() or None, "mobile": mobile, "email": email}
    return errors, contact


def validate_contact(form):
    """Query / Complaint form: mobile or email, plus consent."""
    return _contact_errors(form, mobile_required=False)


def validate_booking(form, today):
    """Booking form. Required: name, mobile, destination, travel date, service type, consent."""
    errors, contact = _contact_errors(form, mobile_required=True)
    if not contact["customer_name"]:
        errors.append("Name is required.")
    if not (form.get("destination") or "").strip():
        errors.append("Destination is required.")
    travel = form.get("travel_date")
    if not isinstance(travel, date):
        errors.append("Travel date is required.")
    elif travel < today:
        errors.append("Travel date cannot be in the past.")
    if form.get("service_type") not in SERVICE_TYPES:
        errors.append("Please choose a service type.")
    ret = form.get("return_date")
    if isinstance(ret, date) and isinstance(travel, date) and ret < travel:
        errors.append("Return date cannot be before the travel date.")

    booking = {
        "destination": (form.get("destination") or "").strip(),
        "travel_date": travel.isoformat() if isinstance(travel, date) else None,
        "service_type": form.get("service_type"),
        "pickup_location": (form.get("pickup_location") or "").strip() or None,
        "pickup_time": form.get("pickup_time") or None,
        "return_date": ret.isoformat() if isinstance(ret, date) else None,
        "passengers": form.get("passengers") or None,
        "preferred_vehicle": form.get("preferred_vehicle") or None,
        "agreed_km": form.get("agreed_km") or None,
    }
    return errors, contact, booking


# ---------- Saving ----------

def start_conversation(conn, now):
    # RETURNING (not lastrowid) gives the new id on both SQLite and Postgres.
    new_id = conn.execute("INSERT INTO conversations (started_at) VALUES (?) RETURNING conversation_id",
                          (ts(now),)).fetchone()[0]
    conn.commit()
    return new_id


def add_message(conn, conversation_id, sender, text, now, internal=0, staff_id=None):
    new_id = conn.execute(
        "INSERT INTO messages (conversation_id, sender, text, internal, created_at, staff_id) "
        "VALUES (?, ?, ?, ?, ?, ?) RETURNING message_id",
        (conversation_id, sender, text, internal, ts(now), staff_id),
    ).fetchone()[0]
    conn.commit()
    return new_id


def save_feedback(conn, message_id, rating, now):
    conn.execute("INSERT INTO feedback (message_id, rating, created_at) VALUES (?, ?, ?)",
                 (message_id, rating, ts(now)))
    conn.commit()


def customer_texts(conn, conversation_id):
    rows = conn.execute("SELECT text FROM messages WHERE conversation_id = ? AND sender = 'customer' "
                        "ORDER BY message_id", (conversation_id,))
    return [r["text"] for r in rows]


def staff_replies(conn, conversation_id):
    """Staff replies the customer may see (never internal notes), for the live chat page."""
    return conn.execute("SELECT message_id, text FROM messages WHERE conversation_id = ? AND sender = 'staff' "
                        "AND internal = 0 ORDER BY message_id", (conversation_id,)).fetchall()


def has_open_case(conn, mobile):
    """True if this mobile already has a case that is not Resolved or Closed (duplicate flag)."""
    if not mobile:
        return False
    row = conn.execute(
        "SELECT 1 FROM contacts c JOIN cases k ON k.case_id = c.case_id "
        "WHERE c.mobile = ? AND k.status NOT IN (?, ?) LIMIT 1",
        (mobile, *CLOSED_STATUSES),
    ).fetchone()
    return row is not None


def create_case(conn, conversation_id, case_type, reason, priority, contact, now,
                booking=None, summary=None, system_flag=False):
    """Create a case with status New and return its reference (STS-0001).

    Only call this after consent is ticked and a mobile or email is given
    (the contacts table also refuses a row without them).
    The case starts unassigned; bot.submit_form() then calls routing.route_new_cases().
    """
    booking = booking or {}
    duplicate = has_open_case(conn, contact.get("mobile"))
    with conn:  # one transaction: case, contact, conversation link and log together
        case_id = conn.execute(
            "INSERT INTO cases (reference, conversation_id, type, status, priority, handoff_reason, "
            "channel, after_hours, duplicate_flag, system_flag, destination, travel_date, service_type, "
            "pickup_location, pickup_time, return_date, passengers, preferred_vehicle, agreed_km, "
            "summary, created_at) "
            "VALUES (?, ?, ?, 'New', ?, ?, 'Chatbot', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING case_id",
            ("TMP-" + uuid.uuid4().hex, conversation_id, case_type, priority, reason,
             int(is_after_hours(now)), int(duplicate), int(system_flag),
             booking.get("destination"), booking.get("travel_date"), booking.get("service_type"),
             booking.get("pickup_location"), booking.get("pickup_time"), booking.get("return_date"),
             booking.get("passengers"), booking.get("preferred_vehicle"), booking.get("agreed_km"),
             summary, ts(now)),
        ).fetchone()[0]
        # AUTOINCREMENT / identity ids are never reused, so references stay unique even after the 60-day clean-up.
        reference = f"STS-{case_id:04d}"
        conn.execute("UPDATE cases SET reference = ? WHERE case_id = ?", (reference, case_id))
        conn.execute(
            "INSERT INTO contacts (case_id, customer_name, mobile, email, consent_given, consent_at) "
            "VALUES (?, ?, ?, ?, 1, ?)",
            (case_id, contact.get("customer_name"), contact.get("mobile"), contact.get("email"), ts(now)),
        )
        conn.execute("UPDATE conversations SET status = 'Handed over', reference = ? WHERE conversation_id = ?",
                     (reference, conversation_id))
        conn.execute("INSERT INTO activity_log (case_id, action, new_value, by_user, at) "
                     "VALUES (?, 'created', ?, 'bot', ?)", (case_id, f"{case_type}: {reason}", ts(now)))
    return reference
