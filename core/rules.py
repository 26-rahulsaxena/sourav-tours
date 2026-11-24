"""Rules layer. Plain Python, checked BEFORE the FAQ, fare and AI steps. Rules win over the AI.

Handoff triggers come from WIP3_Handoff_Workflow.md, section 3.
Keyword lists include common Hinglish words because customers type in Hinglish.
"""

import re
from datetime import timedelta

MAX_CHARS = 500
RATE_LIMIT_COUNT = 20
RATE_LIMIT_WINDOW = timedelta(minutes=10)

# Vehicle words, used to tell "kal gaadi chahiye" (urgent trip) from "kal cancel karna hai".
VEHICLE_WORDS = r"(car|cab|taxi|vehicle|gaadi|gadi|innova|crysta|hycross|carens|ertiga|tempo|traveller|urbania|fortuner)"


def _has(text, pattern):
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def too_long(text):
    return len(text) > MAX_CHARS


def rate_limited(sent_at, now):
    """sent_at = list of datetimes of this session's earlier messages."""
    recent = [t for t in sent_at if now - t < RATE_LIMIT_WINDOW]
    return len(recent) >= RATE_LIMIT_COUNT


def is_greeting(text):
    # "hi", "hii", "hlo", "hello ji", "hi sir", "good morning team" ... but not "hi, I want to book a car".
    return _has(text.strip(), r"^(hi+|hello+|helo|hlo|hey+|hy|namaste|namaskar|good (morning|afternoon|evening))"
                              r"( (ji|there|sir|madam|mam|team|bhai|bhaiya|all))?\W*$")


def is_self_drive(text):
    return _has(text, r"self[\s-]?drive|without (a )?driver|drive (it )?myself|khud chala|bina driver")


# ---------- Handoff triggers ----------
# Each returns: case type, reason shown to staff, and whether priority is forced to High.

COMPLAINT = (r"\b(complain|complaint|was late|came late|late aaya|late aayi|rude|misbehav|"
             r"overcharg|extra charg|refund not|not refunded|refund nahi|paise wapas nahi|"
             r"not received|nahi mila|bad experience|dirty)")
NEGATIVE = r"\b(worst|pathetic|useless|fraud|cheat|cheated|scam|bakwas|ghatiya|bekar|stupid|idiot|nonsense)\b"
PERSON = (r"\b(call me|call back|callback|talk to (a |some)?(one|person|human|staff|agent)|"
          r"speak to|human|real person|baat karni|baat karna|call karo|call kijiye|phone karo|"
          r"contact me)\b")
AVAILABILITY = r"\b(available|availability|free on|is .{1,40}\bfree\b|khali|milegi kya|mil jayegi|mil jaegi)"
CUSTOM_TOUR = r"\b(tour|package|itinerary|stops|sightseeing|trip plan|honeymoon|pilgrimage|yatra)\b"
REQUEST = r"\b(want|need|plan|planning|book|looking for|chahiye|karna hai|karni hai|arrange)\b"
URGENT = r"\b(today|tonight|tomorrow|right now|asap|urgent|urgently|aaj|kal|abhi|turant)\b"
BOOKING = (r"\b(i want to book|want to book|book (a|an|the|my)|booking for|need a (car|cab|taxi|vehicle)|"
           r"want a (car|cab|taxi|vehicle)|hire a|gaadi chahiye|gadi chahiye|car chahiye|cab chahiye|"
           r"book karni|book karna|booking karni|booking karna)\b")
MOBILE_IN_TEXT = r"(\+?91[\s-]?)?\b[6-9]\d{9}\b"


def check_handoff(text):
    """Return a trigger dict, or None if no handoff rule matches."""
    t = text.lower()
    if _has(t, COMPLAINT):
        return {"case_type": "Complaint", "reason": "Complaint or refund dispute", "high": True}
    if _has(t, NEGATIVE):
        return {"case_type": "Query", "reason": "Negative sentiment", "high": True}
    if _has(t, PERSON):
        return {"case_type": "Query", "reason": "Customer asked for a person", "high": False}
    if _has(t, AVAILABILITY):
        return {"case_type": "Booking", "reason": "Availability question", "high": False}
    if _has(t, CUSTOM_TOUR) and _has(t, REQUEST):
        return {"case_type": "Booking", "reason": "Custom tour or unusual trip", "high": False}
    if _has(t, URGENT) and (_has(t, VEHICLE_WORDS) or _has(t, REQUEST)):
        return {"case_type": "Booking", "reason": "Urgent trip (within 24 hours)", "high": True}
    if _has(t, BOOKING) or _has(t, MOBILE_IN_TEXT):
        return {"case_type": "Booking", "reason": "Booking enquiry", "high": False}
    return None


def mobile_in_text(text):
    m = re.search(MOBILE_IN_TEXT, text)
    return m.group(0) if m else None
