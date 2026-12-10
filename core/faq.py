"""Match a customer question to the closest FAQ entry (keyword scoring, no AI)."""

import re

# Hinglish words mapped to the English keyword used in the FAQ table.
SYNONYMS = {
    "radd": "cancel", "cancel karna": "cancel", "paise wapas": "refund", "paisa wapas": "refund",
    "gaadi": "vehicles", "gadi": "vehicles", "gaadiyan": "vehicles",
    "bhugtan": "payment method", "kaise pay": "payment method",
    "baaki paise": "remaining", "baki amount": "remaining",
    "toll tax": "toll", "kahan se": "from", "kahan tak": "where",
    # "night me travel ka extra..." must beat the "where can I travel" entry
    "raat": "night", "night": "extra hour",  # order matters: "raat" adds "night", which then adds "extra hour"
}


def _contains(text, phrase):
    return re.search(r"\b" + re.escape(phrase) + r"\b", text) is not None


def match(conn, text):
    """Return the best FAQ row, or None if no keyword matches."""
    t = text.lower()
    for hinglish, english in SYNONYMS.items():
        if _contains(t, hinglish):
            t += " " + english

    best, best_score = None, 0
    for row in conn.execute("SELECT * FROM faqs WHERE active = 1 ORDER BY faq_id"):
        keywords = [k.strip().lower() for k in row["keywords"].split(",") if k.strip()]
        # Longer keywords count more, so "remaining" beats "pay".
        score = sum(len(k) for k in keywords if _contains(t, k))
        if score > best_score:
            best, best_score = row, score
    return best


def match_parts(conn, text):
    """Best FAQ row for each part of "advance kitna aur refund milega?": at most 2, no repeats."""
    rows = []
    for part in re.split(r"\b(?:aur|and)\b|[?;]", text, flags=re.IGNORECASE):
        row = match(conn, part)
        if row and all(r["faq_id"] != row["faq_id"] for r in rows):
            rows.append(row)
    return rows[:2]


def answer_for(conn, question):
    row = conn.execute("SELECT answer FROM faqs WHERE question = ?", (question,)).fetchone()
    return row["answer"] if row else None
