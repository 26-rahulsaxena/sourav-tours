"""Fare maths. Plain Python only; the AI never does this.

Rules (business document, "How fares are calculated"):
- Base fare = agreed round-trip km x vehicle standard rate
- Km beyond the agreed distance = standard rate + Rs 1 per km
- Tolls, parking, state taxes, MCD toll, driver allowance, GST, night and
  extra-hour charges are NOT in the base. They are only mentioned as additional.
"""

EXTRA_KM_SURCHARGE = 1  # Rs per km on top of the standard rate

ADDITIONAL_CHARGES_NOTE = (
    "Tolls, parking, state taxes, MCD toll, driver allowance and applicable GST are additional. "
    "Night charges and extra-hour charges apply where relevant."
)
INDICATIVE_NOTE = (
    "This is an indicative base fare. Final quote, tolls and GST are confirmed by our team."
)


def _check_km(value, label):
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{label} must be a whole number of km above 0")


def base_fare(agreed_km, standard_rate):
    """Agreed km x standard rate."""
    _check_km(agreed_km, "Agreed km")
    return agreed_km * standard_rate


def extra_km_charge(agreed_km, travelled_km, standard_rate):
    """Only the km beyond the agreed distance, at standard rate + Rs 1."""
    _check_km(agreed_km, "Agreed km")
    _check_km(travelled_km, "Travelled km")
    extra_km = max(0, travelled_km - agreed_km)  # no minimum, no refund for fewer km
    return extra_km * (standard_rate + EXTRA_KM_SURCHARGE)


def get_vehicle(conn, vehicle_name):
    """Look up an active vehicle by name (case-insensitive). Returns a row or None."""
    return conn.execute(
        "SELECT * FROM vehicles WHERE lower(name) = lower(?) AND active = 1",
        (vehicle_name.strip(),),
    ).fetchone()


def indicative_estimate(conn, vehicle_name, agreed_km, travelled_km=None):
    """Indicative base fare using the current rate in the database.

    Returns a dict the chat page can show. Raises ValueError for an unknown vehicle
    or bad km, so the chat page can ask the customer again.
    """
    vehicle = get_vehicle(conn, vehicle_name)
    if vehicle is None:
        raise ValueError(f"Unknown vehicle: {vehicle_name}")

    rate = vehicle["standard_rate"]
    base = base_fare(agreed_km, rate)
    extra = extra_km_charge(agreed_km, travelled_km, rate) if travelled_km else 0

    return {
        "vehicle": vehicle["name"],
        "standard_rate": rate,
        "beyond_rate": rate + EXTRA_KM_SURCHARGE,
        "agreed_km": agreed_km,
        "travelled_km": travelled_km or agreed_km,
        "base_fare": base,
        "extra_km_charge": extra,
        "total_base": base + extra,
        "additional_note": ADDITIONAL_CHARGES_NOTE,
        "indicative_note": INDICATIVE_NOTE,
    }


def format_rupees(amount):
    """14350 -> 'Rs 14,350' (Indian grouping)."""
    s = str(int(amount))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"Rs {s}"
