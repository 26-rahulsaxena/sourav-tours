"""Website look for the staff pages (dashboard and summary): the website's night sky,
content in white cards, white headings on the sky. Mirrors website/style.css.

CSS is used here because the staff asked for the pages to match the website, which plain theme
settings cannot do (a sky background behind white cards). Cards are keyed containers
(key="card-...") and the CSS targets their .st-key-card-* classes.
"""

import re
from html import escape
from pathlib import Path

import streamlit as st

_CSS = """
<style>
/* Night sky like the website (website/site.css .sky-bg): navy from the globe down to blue, no streaks */
html, body { background: #0A1638; }
.stApp { min-height: 100vh; background: linear-gradient(180deg, #0A1638 0%, #0F2152 35%, #17307A 70%, #1E3A8A 100%) fixed; }
.stAppHeader { background: transparent; }

/* White cards, like the website's cards and panels */
[class*="st-key-card-"] { background: #fff; border: 0; border-radius: 24px; padding: 1.25rem 1.5rem;
  box-shadow: 0 20px 50px rgba(8, 20, 60, 0.25); }
[class*="st-key-card-"] h5 { margin: 0 0 .25rem; font-size: 1.0625rem; }
.st-key-card-views { padding: .375rem; border-radius: 999px; }  /* pill bar around the view switch */

/* White text on the sky: page hero and section titles */
.sx-hero, .sx-section { color: #fff; }
.sx-hero .sx-chip { display: inline-block; margin: 0 0 .75rem; padding: .25rem .875rem; border-radius: 999px;
  background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.28); font-size: .8125rem; }
.sx-hero h1 { margin: 0; padding: 0; color: #fff; font-family: "Plus Jakarta Sans", sans-serif;
  font-size: 2.5rem; font-weight: 700; letter-spacing: -.03em; line-height: 1.1; }
.sx-hero .sx-lead { margin: .5rem 0 0; color: rgba(255,255,255,.9); }
.sx-section .sx-eyebrow { margin: 0 0 .25rem; color: rgba(255,255,255,.85); font-size: .8125rem;
  font-weight: 700; letter-spacing: .14em; text-transform: uppercase; }
.sx-section h2 { margin: 0; padding: 0; color: #fff; font-family: "Plus Jakarta Sans", sans-serif;
  font-size: 1.75rem; font-weight: 700; }
.sx-section h2 em { color: #FDBA74; font-style: normal; }
</style>
"""


def apply_style():
    """Call once near the top of a staff page."""
    st.html(_CSS)


def card(name, **kwargs):
    """A white card. name must be unique on the page."""
    return st.container(border=True, key=f"card-{name}", **kwargs)


def card_title(text):
    """Small bold heading inside a card. text may contain a :material/...: icon."""
    st.markdown(f"##### {text}")


def hero(chip, title, lead=""):
    """Page heading in white on the sky, like the website hero. Values are escaped."""
    lead_html = f'<p class="sx-lead">{escape(lead)}</p>' if lead else ""
    st.html(f'<div class="sx-hero"><p class="sx-chip">{escape(chip)}</p>'
            f'<h1>{escape(title)}</h1>{lead_html}</div>')


def section_title(eyebrow, title, accent=""):
    """Section heading in white on the sky: small uppercase label, then a heading with an optional
    peach accent word, like the website's 'Vehicles and kilometre fares'."""
    accent_html = f" <em>{escape(accent)}</em>" if accent else ""
    st.html(f'<div class="sx-section"><p class="sx-eyebrow">{escape(eyebrow)}</p>'
            f'<h2>{escape(title)}{accent_html}</h2></div>')


def nav_bar(subtitle):
    """White top bar like the website header: brand on the left. Returns the right-hand slot for
    the page's own controls."""
    bar = card("nav", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
    with bar:
        st.markdown(f"**Sourav Tours & Travels**  \n:gray[{subtitle}]")
    return bar.container(horizontal=True, vertical_alignment="center", width="content")


_WEB = Path(__file__).resolve().parent / "website"


@st.cache_data
def globe_page():
    """The website's hero globe (website/globe.js, its markup, CSS, fares rows and map) as one page, for an
    iframe behind the staff login. Read from the website files, so it changes when the website does."""
    index = (_WEB / "index.html").read_text(encoding="utf-8")
    css = (_WEB / "style.css").read_text(encoding="utf-8")
    start, hint = index.index('<div class="globe-stage"'), index.index('<p class="globe-hint">')
    # Wide picture: India fills the left, the login card sits on the ocean to the right
    stage = index[start:hint].replace('viewBox="0 0 800 800"', 'viewBox="0 -20 1500 840" preserveAspectRatio="xMinYMid slice"') + "</div>"
    rows = "".join(re.findall(r"<tr data-vehicle=.*?</tr>", index))  # globe.js reads the vehicles from these
    globe_css = css[css.index("#globe {"):css.index("\n", css.index("@media (prefers-reduced-motion: reduce) { #globe"))]
    d3 = "".join(re.findall(r'<script src="https://cdn\.jsdelivr\.net/[^>]*></script>', index))
    world = (_WEB / "world.json").read_text(encoding="utf-8")
    js = (_WEB / "globe.js").read_text(encoding="utf-8")
    assert stage and rows and d3, "website globe markup not found"
    return f"""<style>:root {{ --ink: #0B1B3F; }} html, body {{ margin: 0; height: 100%; overflow: hidden; font-family: Inter, sans-serif;
  background: radial-gradient(1000px 800px at 30% 55%, #142C6B 0%, #0A1638 50%, #050B1F 100%); }}
{globe_css}
.globe-stage {{ position: fixed; inset: 0; }} #globe {{ width: 100vw; height: 100vh; max-height: none; }}
.globe-zoom {{ display: none; }} #globe .car {{ cursor: default; }}</style>
{stage}<table hidden>{rows}</table>{d3}
<script>
const WORLD = {world};
window.fetch = async () => ({{ ok: true, json: async () => WORLD }}); // globe.js loads world.json; here it is inline
function openChat() {{}} // booking from a car is a website thing
</script>
<script>{js}</script>"""
