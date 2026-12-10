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


GROUP = (r"\b(\d{1,3})\s*(?:members?|people|persons?|pax|passengers?|log|logo|logon|adults?|jan|"
         r"seater|seats?|sawari|sawariyan|guests?|travell?ers?)\b")


def seats_reply(conn, text):
    """'12 log ke liye gaadi' -> which vehicles seat that many. None if no group size is given."""
    m = re.search(GROUP, text.lower())
    if not m or int(m.group(1)) < 1:
        return None
    n = int(m.group(1))
    rows = conn.execute("SELECT name, passengers, standard_rate FROM vehicles WHERE active = 1").fetchall()
    # passengers is text such as "12 or 16": the largest number is the most it seats
    fits = sorted((max(map(int, re.findall(r"\d+", r["passengers"]))), r["standard_rate"], r["name"], r["passengers"])
                  for r in rows)
    ok = [f for f in fits if f[0] >= n]
    # Skip much bigger vehicles (no 12-seater for 5 people), but always keep the smallest that fits
    ok = [f for f in ok if f[0] < 2 * n or f[0] == ok[0][0]]
    if not ok:
        big = fits[-1]
        return (f"Our biggest vehicle, {big[2]}, seats up to {big[0]} passengers. For {n} passengers you can "
                f"book more than one vehicle, and our team will plan it with you.")
    names = [f"{name} ({seats} passengers, Rs {rate}/km)" for _, rate, name, seats in ok]
    return (f"For {n} passengers you can choose: " + ", ".join(names) + ". All come with a chauffeur; "
            f"the driver is not counted in these seats.")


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
