"""Turn a fare question in chat into an indicative estimate. Maths is done by fare.py."""

import json
import math
import re
from pathlib import Path

from core.fare import ADDITIONAL_CHARGES_NOTE, INDICATIVE_NOTE, base_fare, format_rupees, indicative_estimate

# Per place: road km from Delhi (approximate) and coordinates. The website's "Get a quote" reads the same file.
DISTANCES = json.loads((Path(__file__).resolve().parent.parent / "website" / "distances.json")
                       .read_text(encoding="utf-8"))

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


def places_in(text):
    """Known places in the order they are written: "Jaipur to Agra" -> ["Jaipur", "Agra"]."""
    t, found = text.lower(), []
    for p in sorted(DISTANCES, key=len, reverse=True):
        m = re.search(r"\b" + re.escape(p.lower()) + r"\b", t)
        if m and not any(start <= m.start() < end for start, end, _ in found):
            found.append((m.start(), m.end(), p))
    return [p for _, _, p in sorted(found)]


def road_km(a, b):
    """Road km between two known places. Via Delhi the list's own road km is used."""
    if a == "Delhi":
        return DISTANCES[b]["km"]
    if b == "Delhi":
        return DISTANCES[a]["km"]
    # shortcut: straight line x 1.2 (median road/straight ratio of the Delhi list), can be ~20% off in
    # the hills. Upgrade: add real road km for popular pairs to distances.json.
    p, q = DISTANCES[a], DISTANCES[b]
    la1, la2, dlon = math.radians(p["lat"]), math.radians(q["lat"]), math.radians(q["lon"] - p["lon"])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)) * 1.2)


def place_reply(conn, text, vehicle):
    """Average fare between two known places (from Delhi if only one is named), one way and round trip."""
    found = places_in(text)
    place = found[-1] if found else None
    start = found[0] if len(found) > 1 else "Delhi"
    if not place or place == start:
        return None
    km = road_km(start, place)
    # no "? IS NULL" here: Postgres cannot tell the type of an untyped NULL parameter
    rows = [r for r in conn.execute("SELECT name, standard_rate FROM vehicles WHERE active = 1 ORDER BY standard_rate")
            if vehicle is None or r["name"] == vehicle]
    lines = [f"{start} to {place} is about {km} km one way. Average base fare:"]
    lines += [f"- {r['name']}: {format_rupees(base_fare(km, r['standard_rate']))} one way, "
              f"{format_rupees(base_fare(2 * km, r['standard_rate']))} round trip" for r in rows]
    lines += ["", f"Round trip = {start} to {place}, your tour there, and back to {start} on your return day. "
                  f"Sightseeing km at {place} are added. {ADDITIONAL_CHARGES_NOTE}", INDICATIVE_NOTE]
    return "\n".join(lines)


def round_trip_hint(destination):
    """"Delhi to Manali and back is about 1,080 km, plus sightseeing km there." for a known place, else ""."""
    found = places_in(destination or "")
    place, start = (found[-1], found[0] if len(found) > 1 else "Delhi") if found else (None, None)
    if not place or place == start:
        return ""
    return f"{start} to {place} and back is about {2 * road_km(start, place):,} km, plus sightseeing km there."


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
        return place_reply(conn, text, None) if asks_fare else None

    if not kms:
        if not asks_fare:
            return None
        if answer := place_reply(conn, text, vehicle):
            return answer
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
