"""Payment schedule (business document, "Payment schedule").

20% token to confirm the booking, 20% after pickup, 60% after the trip.
Amounts are whole rupees. Token and pickup are rounded half-up; the final
part takes the remainder, so the three parts always add up to the total.
"""

TOKEN_PCT = 20
PICKUP_PCT = 20
FINAL_PCT = 60


def _pct(total, pct):
    # Whole-rupee rounding, half-up (avoids Python's round-half-to-even).
    return (total * pct + 50) // 100


def payment_schedule(total):
    """Return {'token': .., 'pickup': .., 'final': ..} for a total booking amount in Rs."""
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        raise ValueError("Total booking amount must be a whole number of rupees above 0")
    token = _pct(total, TOKEN_PCT)
    pickup = _pct(total, PICKUP_PCT)
    final = total - token - pickup
    return {"token": token, "pickup": pickup, "final": final}


def create_payment_rows(conn, case_id, total):
    """Create the three 'Due' payment rows for a booking case (staff records them as paid later)."""
    schedule = payment_schedule(total)
    conn.executemany(
        "INSERT INTO payments (case_id, stage, amount, status) VALUES (?, ?, ?, 'Due')",
        [(case_id, stage, amount) for stage, amount in schedule.items()],
    )
    conn.commit()
    return schedule
