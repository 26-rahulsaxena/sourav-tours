"""Turn a fare question in chat into an indicative estimate. Maths is done by fare.py."""

import re

from core.fare import format_rupees, indicative_estimate

# Short names customers type -> vehicle name in the database. Checked in this order.
ALIASES = [
    ("hycross", "Innova Hycross"), ("crysta", "Innova Crysta"), ("innova", "Innova Crysta"),
    ("carens", "Kia Carens"), ("kia", "Kia Carens"), ("ertiga", "Ertiga"),
    ("tempo", "Tempo Traveller"), ("traveller", "Tempo Traveller"),
    ("urbania", "Urbania"), ("fortuner", "Fortuner"),
]
FARE_WORDS = (r"\b(fare|price|rate|cost|charge|charges|kitna|kitne|kitni|lagega|lagegi|estimate|"
              r"quote|how much|kiraya|per km)\b")
KM = r"(\d[\d,]*)\s*(?:km|kms|kilometres?|kilometers?)\b"


def find_vehicle(conn, text):
    """Return (vehicle name, alias used) or (None, None)."""
    t = text.lower()
    names = [r["name"] for r in conn.execute("SELECT name FROM vehicles WHERE active = 1")]
    for name in sorted(names, key=len, reverse=True):  # full names first
        if name.lower() in t:
            return name, None
    for alias, name in ALIASES:
        if re.search(r"\b" + alias + r"\b", t) and name in names:
            return name, alias
    return None, None


def find_km(text):
    return [int(n.replace(",", "")) for n in re.findall(KM, text.lower())]


def fare_reply(conn, text):
    """Return a reply string if this is a fare question, otherwise None."""
    vehicle, alias = find_vehicle(conn, text)
    kms = [k for k in find_km(text) if k > 0]
    asks_fare = re.search(FARE_WORDS, text.lower()) is not None

    if vehicle is None:
        if kms and asks_fare:
            names = ", ".join(r["name"] for r in conn.execute("SELECT name FROM vehicles WHERE active = 1"))
            return f"Which vehicle would you like? We have {names}."
        return None

    if not kms:
        if not asks_fare:
            return None
        v = conn.execute("SELECT * FROM vehicles WHERE name = ?", (vehicle,)).fetchone()
        return (f"{vehicle}: Rs {v['standard_rate']}/km, and Rs {v['beyond_rate']}/km beyond the "
                f"agreed kilometres. Please tell me your agreed round-trip kilometres "
                f"(for example \"{vehicle} 300 km\") for an indicative base fare.")

    agreed = kms[0]
    travelled = kms[1] if len(kms) > 1 and kms[1] > agreed else None
    e = indicative_estimate(conn, vehicle, agreed, travelled)

    lines = [f"Indicative estimate for {e['vehicle']}:",
             f"- {e['agreed_km']} km x Rs {e['standard_rate']} = {format_rupees(e['base_fare'])}"]
    if e["extra_km_charge"]:
        extra_km = e["travelled_km"] - e["agreed_km"]
        lines.append(f"- {extra_km} extra km x Rs {e['beyond_rate']} = {format_rupees(e['extra_km_charge'])}")
    lines.append(f"- **Base fare: {format_rupees(e['total_base'])}**")
    if alias == "innova":
        other = conn.execute("SELECT standard_rate FROM vehicles WHERE name = 'Innova Hycross'").fetchone()
        if other and other["standard_rate"] == e["standard_rate"]:
            lines.append("- Innova Hycross has the same rate.")
    lines += ["", e["additional_note"], e["indicative_note"]]
    return "\n".join(lines)
