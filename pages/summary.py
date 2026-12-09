"""Staff summary page (/summary): case numbers and chat feedback. Needs a staff login first.
Same website look as the dashboard (staff_ui.py)."""

import streamlit as st

import staff_ui as ui
from common import start
from core import reports

st.set_page_config(page_title="Staff summary", page_icon=":material/monitoring:", layout="wide",
                   initial_sidebar_state="collapsed")
conn = start()
ui.apply_style()

if not st.session_state.get("staff_name"):
    _, mid, _ = st.columns([1, 1.1, 1])
    with mid:
        st.space("large")
        with ui.card("locked"):
            st.title("Staff summary")
            st.warning("Please open the staff dashboard at /staff and log in with your passcode first.")
    st.stop()

tools = ui.nav_bar("Staff summary")
with tools:
    if st.button("Back to inbox", icon=":material/arrow_back:", type="primary"):
        st.switch_page("pages/staff.py")

ui.hero("Staff summary", "Summary", "Last 60 days")
s = reports.summary(conn)
with ui.card("kpis"):
    cols = st.columns(5)
    cols[0].metric("Cases", s["total"], icon=":material/inbox:")
    cols[1].metric("Open", s["open"], icon=":material/pending_actions:")
    cols[2].metric("Bookings confirmed", s["confirmed"], icon=":material/event_available:")
    cols[3].metric("After hours", s["after_hours"], icon=":material/bedtime:")
    cols[4].metric("Avg first reply", "-" if s["avg_first_reply_min"] is None else f"{s['avg_first_reply_min']} min",
                   icon=":material/schedule:")
    st.caption(f"Chats: {s['conversations']} · handed over to staff: {s['handed_over']}")

st.space("small")
ui.section_title("Cases", "Cases by", "group")
left, mid, right = st.columns(3, gap="medium")
for col, key, title, data in ((left, "status", "By status", s["by_status"]),
                              (mid, "type", "By type", s["by_type"]),
                              (right, "reason", "Handoff reason", s["by_reason"])):
    with col, ui.card(f"by-{key}", height="stretch"):
        ui.card_title(title)
        st.dataframe({title: list(data), "Cases": list(data.values())}, hide_index=True, alt=f"Cases {title.lower()}")

st.space("small")
ui.section_title("Chat feedback", "What customers", "think")
f = reports.feedback_summary(conn)
with ui.card("feedback"):
    c1, c2, c3 = st.columns(3)
    c1.metric("Helpful", f["up"], icon=":material/thumb_up:")
    c2.metric("Not helpful", f["down"], icon=":material/thumb_down:")
    c3.metric("Helpful share", "-" if f["up_percent"] is None else f"{f['up_percent']}%", icon=":material/percent:")
    if f["recent_down"]:
        ui.card_title("Latest answers marked not helpful")
        st.caption("Check if a FAQ answer needs changing.")
        for r in f["recent_down"]:
            st.caption(f"{r['created_at']} · {r['text']}")
