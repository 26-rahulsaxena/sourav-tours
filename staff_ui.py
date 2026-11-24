"""Website look for the staff pages (dashboard and summary): blue sky with drifting white streaks,
content in white cards, white headings on the sky. Mirrors website/style.css.

CSS is used here because the staff asked for the pages to match the website, which plain theme
settings cannot do (a sky background behind white cards). Cards are keyed containers
(key="card-...") and the CSS targets their .st-key-card-* classes.
"""

from html import escape

import streamlit as st

# Same streak tile as the website: 1440 wide, each streak ends where it starts, so it loops seamlessly.
_TILE = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 900' "
         "preserveAspectRatio='none' fill='none' stroke='white'%3E"
         "%3Cpath d='M0 140C360 60 1080 220 1440 140' stroke-width='34' opacity='.09'/%3E"
         "%3Cpath d='M0 300C480 160 960 440 1440 300' stroke-width='80' opacity='.07'/%3E"
         "%3Cpath d='M0 470C360 380 1080 560 1440 470' stroke-width='46' opacity='.1'/%3E"
         "%3Cpath d='M0 620C480 540 960 700 1440 620' stroke-width='110' opacity='.08'/%3E%3C/svg%3E\")")

_CSS = """
<style>
/* Sky: dark enough that white text on it keeps 4.5:1 contrast */
html, body { background: #1E3A8A; }
.stApp { min-height: 100vh; background: linear-gradient(180deg, #1D4ED8, #1E40AF 55%, #1E3A8A) fixed; isolation: isolate; }
.stApp::before { content: ""; position: fixed; top: 0; bottom: 0; left: 0; width: calc(100% + 1440px);
  z-index: -1; pointer-events: none; background: TILE 0 0 / 1440px 900px repeat;
  animation: staff-sky 90s linear infinite; }
@keyframes staff-sky { to { transform: translateX(-1440px); } }
@media (prefers-reduced-motion: reduce) { .stApp::before { animation: none; } }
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
""".replace("TILE", _TILE)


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
