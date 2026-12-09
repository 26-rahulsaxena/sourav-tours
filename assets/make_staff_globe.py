"""Draws assets/staff-globe.svg: the website's hero globe (website/globe.js) as a still picture for the
staff login page. Same map (website/world.json), colours, Delhi pulse, routes and cars; no JavaScript.
Run again only if the website globe changes:  python assets/make_staff_globe.py
"""

import json
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORLD = HERE.parent / "website" / "world.json"
OUT = HERE / "staff-globe.svg"  # wide (1500x840): India on the left, ocean behind the login card

LON0, LAT0, R, CX, CY = 80, -2, 1500, 400, 1010  # globe.js FOCUS: India big, filling the picture
DELHI = (77.21, 28.61)
ENDS = [(76.6, 32.2), (72.6, 26.4), (73.0, 19.1), (77.6, 13.0), (76.9, 9.2), (88.3, 22.6), (91.7, 26.2),
        (81.8, 21.3), (85.8, 20.3)]  # same unnamed points as globe.js
CARS = [("#F97316", False), ("#FFFFFF", False), ("#38BDF8", False), ("#4ADE80", False), ("#FACC15", True),
        ("#E2E8F0", True), ("#1F2937", False)]  # globe.js LOOK, in fares-table order

phi0, lam0 = math.radians(LAT0), math.radians(LON0)


def project(lon, lat):
    """Orthographic projection. Points on the far side are pulled onto the edge of the disc."""
    phi, dl = math.radians(lat), math.radians(lon) - lam0
    x = math.cos(phi) * math.sin(dl)
    y = math.cos(phi0) * math.sin(phi) - math.sin(phi0) * math.cos(phi) * math.cos(dl)
    front = math.sin(phi0) * math.sin(phi) + math.cos(phi0) * math.cos(phi) * math.cos(dl) >= 0
    if not front:
        n = math.hypot(x, y) or 1
        x, y = x / n, y / n
    return CX + R * x, CY - R * y, front


def ring_path(points, closed=True):
    pts = [project(lon, lat) for lon, lat in points]
    if not any(f for _, _, f in pts):
        return ""
    d = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
    return d + ("Z" if closed else "")


def lines_path(points):
    """Open line, split where it goes round the back."""
    out, run = [], []
    for x, y, f in (project(*p) for p in points):
        if f:
            run.append(f"{x:.1f},{y:.1f}")
        elif run:
            out.append(run)
            run = []
    if run:
        out.append(run)
    return "".join("M" + "L".join(r) for r in out if len(r) > 1)


def great_circle(a, b, n=40):
    """Points along the shortest way from a to b (lon/lat degrees)."""
    def vec(p):
        lo, la = map(math.radians, p)
        return (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))
    va, vb = vec(a), vec(b)
    w = math.acos(max(-1, min(1, sum(i * j for i, j in zip(va, vb)))))
    pts = []
    for k in range(n + 1):
        t = k / n
        s1, s2 = (math.sin((1 - t) * w) / math.sin(w), math.sin(t * w) / math.sin(w)) if w else (1 - t, t)
        x, y, z = (s1 * i + s2 * j for i, j in zip(va, vb))
        pts.append((math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))))
    return pts


def car(color, van, x, y, angle):
    L, W = (32, 14) if van else (24, 12)
    return (f'<g transform="translate({x:.1f} {y:.1f}) rotate({angle:.1f})">'
            f'<rect x="{-L / 2}" y="{-W / 2}" width="{L}" height="{W}" rx="4" fill="{color}" stroke="rgba(11,27,63,.6)"/>'
            f'<rect x="{L / 2 - 9}" y="{-W / 2 + 2}" width="4" height="{W - 4}" rx="1.5" fill="#0B1B3F" opacity=".75"/>'
            f'<rect x="{-L / 2 + 3}" y="{-W / 2 + 2}" width="3" height="{W - 4}" rx="1.5" fill="#0B1B3F" opacity=".55"/></g>')


def main():
    world = json.loads(WORLD.read_text(encoding="utf-8"))
    lands, india = [], ""
    for f in world["features"]:
        polys = f["geometry"]["coordinates"]
        polys = [polys] if f["geometry"]["type"] == "Polygon" else polys
        d = "".join(ring_path(ring) for poly in polys for ring in poly)
        if f.get("id") == "IND":
            india = d
        elif d:
            lands.append(d)

    grat = "".join(lines_path([(lon, lat) for lat in range(-80, 81, 2)]) for lon in range(-180, 180, 10))
    grat += "".join(lines_path([(lon, lat) for lon in range(-180, 181, 2)]) for lat in range(-80, 81, 10))

    rnd = random.Random(7)
    stars = "".join(f'<circle cx="{rnd.uniform(-100, 900):.0f}" cy="{rnd.uniform(-50, 850):.0f}" '
                    f'r="{rnd.uniform(0.3, 1.5):.1f}" opacity="{rnd.uniform(0.2, 0.8):.2f}"/>' for _ in range(90))

    routes, cars = [], []
    for i, end in enumerate(ENDS):
        pts = great_circle(DELHI, end)
        routes.append(f'<path class="route" d="{lines_path(pts)}"/>')
        ex, ey, _ = project(*end)
        routes.append(f'<circle class="end" cx="{ex:.1f}" cy="{ey:.1f}" r="3.5"/>')
        if i < len(CARS):
            k = int(len(pts) * (0.35 + 0.08 * i)) % (len(pts) - 1)
            (x1, y1, _), (x2, y2, _) = project(*pts[k]), project(*pts[k + 1])
            cars.append(car(*CARS[i], x1, y1, math.degrees(math.atan2(y2 - y1, x2 - x1))))
    dx, dy, _ = project(*DELHI)
    disc = f"M{CX - R},{CY}a{R},{R} 0 1,0 {2 * R},0a{R},{R} 0 1,0 {-2 * R},0Z"

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -20 1500 840" preserveAspectRatio="xMinYMid slice" role="img" aria-label="Globe turned to India, with routes and cars from Delhi">
<title>Globe turned to India, with routes and cars from Delhi</title>
<defs>
<radialGradient id="o" cx="38%" cy="30%" r="75%"><stop offset="0" stop-color="#2563EB"/><stop offset=".6" stop-color="#1E3A8A"/><stop offset="1" stop-color="#0B1B3F"/></radialGradient>
<radialGradient id="s" cx="38%" cy="30%" r="72%"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#020617" stop-opacity=".55"/></radialGradient>
<linearGradient id="i" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF4E5"/><stop offset=".55" stop-color="#FED7AA"/><stop offset="1" stop-color="#FDBA74"/></linearGradient>
<filter id="g" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="0" stdDeviation="8" flood-color="#FDBA74" flood-opacity=".6"/></filter>
<filter id="b"><feGaussianBlur stdDeviation="8"/></filter>
<clipPath id="c"><path d="{disc}"/></clipPath>
</defs>
<style>
.route{{fill:none;stroke:rgba(11,27,63,.55);stroke-width:1.8;stroke-dasharray:5 6;animation:f 1.2s linear infinite}}
.end{{fill:#C2410C;stroke:#fff;stroke-width:1.5}}
.ring{{fill:none;stroke:#C2410C;stroke-width:2.5;animation:r 1.6s ease-out infinite;transform-box:fill-box;transform-origin:center}}
@keyframes f{{to{{stroke-dashoffset:-22}}}}
@keyframes r{{from{{transform:scale(.5);opacity:.9}}to{{transform:scale(2.6);opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.route,.ring{{animation:none}}}}
</style>
<g fill="#fff">{stars}</g>
<path d="{disc}" fill="none" stroke="#60A5FA" stroke-opacity=".35" stroke-width="18" filter="url(#b)"/>
<path d="{disc}" fill="url(#o)"/>
<g clip-path="url(#c)">
<path d="{grat}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width=".8"/>
<path d="{"".join(lands)}" fill="rgba(191,219,254,.16)" stroke="rgba(255,255,255,.22)" stroke-width=".6"/>
<path d="{india}" fill="url(#i)" stroke="#FFF4E5" stroke-width="1.4" filter="url(#g)"/>
</g>
<path d="{disc}" fill="url(#s)"/>
{"".join(routes)}
<g transform="translate({dx:.1f} {dy:.1f})"><circle class="ring" r="10"/><circle r="7" fill="#C2410C" stroke="#fff" stroke-width="3"/>
<text dx="13" dy="-9" font-family="Inter,Arial,sans-serif" font-weight="700" font-size="15" fill="#0B1B3F" stroke="#FFF4E5" stroke-width="4" paint-order="stroke">Delhi</text></g>
{"".join(cars)}
</svg>
'''
    OUT.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(svg) // 1024} KB")


if __name__ == "__main__":
    main()
