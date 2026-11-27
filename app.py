import base64
import io
import json
import os
import re
from datetime import datetime
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="Wedding RSVP & Guest Logistics",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# Styling (Warm Indian Wedding Ivory, Maroon & Antique Gold)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      .stApp { background-color: #FDFBF7; color: #1F191A; }
      .hero-box {
        background: linear-gradient(135deg, #5C1120 0%, #7C1D30 60%, #9A243C 100%);
        border: 2px solid #E5B24C;
        border-radius: 18px;
        padding: 2rem 1.5rem;
        text-align: center;
        color: #FFFFFF;
        margin-bottom: 1.5rem;
      }
      .hero-box h1 { color: #FFFFFF; margin-bottom: 0.35rem; font-family: Georgia, serif; }
      .hero-sub { color: #FAE3A5; font-size: 0.95rem; letter-spacing: 0.08em; text-transform: uppercase; }
      .welcome-pill {
        display: inline-block;
        background: rgba(255,255,255,0.12);
        border: 1px solid rgba(250,227,165,0.45);
        border-radius: 12px;
        padding: 0.75rem 1.25rem;
        margin-top: 1rem;
        color: #FDF3D7;
        font-size: 1.15rem;
        font-style: italic;
        font-family: Georgia, serif;
      }
      .event-card {
        background: #FFFFFF;
        border: 1px solid #F1E5D1;
        border-left: 4px solid #7C1D30;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.85rem;
        box-shadow: 0 2px 10px rgba(124,29,48,0.05);
      }
      .wa-btn {
        display: inline-block;
        background-color: #25D366;
        color: #FFFFFF !important;
        text-decoration: none !important;
        font-weight: 600;
        padding: 0.45rem 0.95rem;
        border-radius: 10px;
        font-size: 0.88rem;
      }
      .wa-btn:hover { background-color: #1EB858; }
      .maps-btn {
        display: inline-block;
        background-color: #FDF2F4;
        color: #7C1D30 !important;
        border: 1px solid #F9D0D9;
        text-decoration: none !important;
        font-weight: 600;
        padding: 0.4rem 0.85rem;
        border-radius: 9px;
        font-size: 0.85rem;
        margin-top: 0.5rem;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Blank Default Schema (ZERO assumed names, dates, venues, or guests)
# ---------------------------------------------------------------------------
LOCAL_DATA_PATH = "data/wedding_data.json"
DEFAULT_TEMPLATE = (
    "Hey {first_name}! 🥂 The wedding bells are ringing! My brother is getting married, "
    "and we would love for you to celebrate with us. Please check out the event details "
    "and confirm your arrival and stay here: {invite_link}"
)


def empty_db() -> dict:
    return {
        "settings": {
            "couple_title": "",
            "subtitle": "",
            "date_range": "",
            "city": "",
            "countdown_iso": "",
            "base_url": "",
            "country_code": "91",
            "whatsapp_template": DEFAULT_TEMPLATE,
        },
        "stay": {
            "hotel_name": "",
            "hotel_address": "",
            "hotel_maps_url": "",
            "home_name": "",
            "home_address": "",
            "home_maps_url": "",
        },
        "events": [],
        "guests": [],
    }


# ---------------------------------------------------------------------------
# GitHub Database Persistence (with automatic local JSON fallback)
# ---------------------------------------------------------------------------
def _github_config():
    token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    repo = st.secrets.get("GITHUB_REPO", "") if hasattr(st, "secrets") else ""
    branch = st.secrets.get("GITHUB_BRANCH", "main") if hasattr(st, "secrets") else "main"
    path = st.secrets.get("GITHUB_DATA_PATH", LOCAL_DATA_PATH) if hasattr(st, "secrets") else LOCAL_DATA_PATH
    return token, repo, branch, path


def load_db() -> dict:
    token, repo, branch, path = _github_config()
    if token and repo:
        url = f"https://api.github.com/repos/{repo}/contents/{path}?ref={branch}"
        headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
        try:
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                payload = r.json()
                st.session_state["_gh_sha"] = payload.get("sha")
                raw = base64.b64decode(payload["content"]).decode("utf-8")
                data = json.loads(raw)
                return _merge_defaults(data)
        except Exception as exc:
            st.warning(f"GitHub load issue (falling back to local): {exc}")

    if os.path.exists(LOCAL_DATA_PATH):
        try:
            with open(LOCAL_DATA_PATH, "r", encoding="utf-8") as f:
                return _merge_defaults(json.load(f))
        except Exception:
            pass
    return empty_db()


def _merge_defaults(data: dict) -> dict:
    base = empty_db()
    base["settings"].update(data.get("settings", {}))
    base["stay"].update(data.get("stay", {}))
    base["events"] = data.get("events", [])
    base["guests"] = data.get("guests", [])
    return base


def save_db(data: dict) -> None:
    os.makedirs(os.path.dirname(LOCAL_DATA_PATH), exist_ok=True)
    with open(LOCAL_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    token, repo, branch, path = _github_config()
    if token and repo:
        url = f"https://api.github.com/repos/{repo}/contents/{path}"
        headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
        sha = st.session_state.get("_gh_sha")
        if not sha:
            try:
                cur = requests.get(f"{url}?ref={branch}", headers=headers, timeout=10)
                if cur.status_code == 200:
                    sha = cur.json().get("sha")
            except Exception:
                sha = None

        encoded = base64.b64encode(json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {
            "message": f"Update wedding RSVP data ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
            "content": encoded,
            "branch": branch,
        }
        if sha:
            body["sha"] = sha
        try:
            res = requests.put(url, headers=headers, json=body, timeout=12)
            if res.status_code in (200, 201):
                st.session_state["_gh_sha"] = res.json().get("content", {}).get("sha")
            else:
                st.error(f"GitHub save failed ({res.status_code}): {res.text[:200]}")
        except Exception as exc:
            st.error(f"GitHub save error: {exc}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def clean_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    return digits


def extract_first_name(full_name: str) -> str:
    parts = str(full_name or "").strip().split()
    return parts[0] if parts else ""


def build_invite_link(db: dict, guest: dict) -> str:
    base = (db["settings"].get("base_url") or "https://atomic225-wedding-rsvp-app-56q5q9.streamlit.app").rstrip("/")
    return f"{base}/?guest={quote(guest.get('phone') or guest.get('id', ''))}"


def build_whatsapp_url(db: dict, guest: dict) -> str:
    cc = re.sub(r"\D", "", db["settings"].get("country_code", "91")) or "91"
    phone = re.sub(r"\D", "", guest.get("phone", ""))
    if len(phone) == 10:
        phone = cc + phone
    tmpl = db["settings"].get("whatsapp_template") or DEFAULT_TEMPLATE
    msg = (
        tmpl.replace("{first_name}", guest.get("first_name") or extract_first_name(guest.get("full_name", "")) or "Friend")
        .replace("{invite_link}", build_invite_link(db, guest))
    )
    return f"https://wa.me/{phone}?text={quote(msg)}"


def get_admin_pin() -> str:
    if hasattr(st, "secrets") and "ADMIN_PIN" in st.secrets:
        return str(st.secrets["ADMIN_PIN"])
    return "1234"


# ---------------------------------------------------------------------------
# Load Database into Session
# ---------------------------------------------------------------------------
if "db" not in st.session_state:
    st.session_state.db = load_db()

db = st.session_state.db
params = st.query_params
guest_param = params.get("guest", "")
is_admin_route = params.get("admin", "") in ("1", "true", "yes")

# Top Mode Bar (hidden automatically when a guest opens a ?guest= link)
if guest_param and not is_admin_route:
    mode = "guest"
else:
    col_brand, col_nav = st.columns([3, 2])
    with col_brand:
        st.markdown(f"### ✦ {db['settings'].get('couple_title') or 'Wedding RSVP & Logistics'}")
    with col_nav:
        mode = st.radio(
            "View",
            options=["admin", "guest"],
            format_func=lambda x: "Host Admin" if x == "admin" else "Guest Portal Preview",
            horizontal=True,
            label_visibility="collapsed",
        )


# ===========================================================================
# GUEST PORTAL VIEW (?guest=<phone_or_id>)
# ===========================================================================
if mode == "guest":
    matched_guest = None
    if guest_param:
        cleaned = clean_phone(guest_param)
        for g in db["guests"]:
            if g.get("id") == guest_param or g.get("phone") == cleaned or g.get("phone") == guest_param:
                matched_guest = g
                break
    elif db["guests"]:
        guest_options = {f"{g['full_name']} ({g['phone']})": g for g in db["guests"]}
        selected_label = st.selectbox("Preview personalized portal for:", list(guest_options.keys()))
        matched_guest = guest_options[selected_label]

    s = db["settings"]
    first_name = matched_guest["first_name"] if matched_guest else ""
    welcome_line = (
        f"Welcome, {first_name}! We can't wait to celebrate with you!"
        if first_name
        else "Welcome! We can't wait to celebrate with you!"
    )

    meta_parts = [p for p in [s.get("date_range"), s.get("city")] if p]
    meta_html = f"<div style='color:#FAE3A5;margin-top:0.4rem;'>{' • '.join(meta_parts)}</div>" if meta_parts else ""
    sub_html = f"<div class='hero-sub'>✦ {s['subtitle']} ✦</div>" if s.get("subtitle") else ""

    countdown_html = ""
    if s.get("countdown_iso"):
        try:
            target_dt = datetime.fromisoformat(s["countdown_iso"])
            delta = target_dt - datetime.now()
            if delta.total_seconds() > 0:
                days = delta.days
                hours = delta.seconds // 3600
                mins = (delta.seconds % 3600) // 60
                countdown_html = (
                    f"<div style='margin-top:1rem;color:#FAE3A5;font-weight:600;font-size:1.05rem;'>"
                    f"⏳ {days} Days • {hours} Hours • {mins} Mins to go</div>"
                )
        except Exception:
            pass

    st.markdown(
        f"""
        <div class="hero-box">
          {sub_html}
          <h1>{s.get('couple_title') or 'Wedding Celebration'}</h1>
          {meta_html}
          <div class="welcome-pill">{welcome_line}</div>
          {countdown_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Wedding Events
    st.subheader("Wedding Events & Venues")
    if not db["events"]:
        st.info("No wedding events have been added yet. Add them in Host Admin → Wedding & Events Setup.")
    else:
        cols = st.columns(2)
        for idx, ev in enumerate(db["events"]):
            with cols[idx % 2]:
                map_link = (
                    f'<a class="maps-btn" href="{ev["maps_url"]}" target="_blank">📍 Open in Google Maps</a>'
                    if ev.get("maps_url")
                    else ""
                )
                dress_line = f"<div><strong>Dress Code:</strong> {ev['dress_code']}</div>" if ev.get("dress_code") else ""
                venue_line = f"<div><strong>Venue:</strong> {ev['venue']}</div>" if ev.get("venue") else ""
                time_line = f" • {ev['time']}" if ev.get("time") else ""
                st.markdown(
                    f"""
                    <div class="event-card">
                      <div style="font-size:1.15rem;font-weight:700;color:#7C1D30;font-family:Georgia,serif;">{ev['name']}</div>
                      <div style="font-size:0.88rem;color:#57534E;margin-bottom:0.45rem;">{ev.get('date','')}{time_line}</div>
                      {dress_line}
                      {venue_line}
                      {map_link}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # Stay & Hotel Locations
    stay = db["stay"]
    if any([stay.get("hotel_name"), stay.get("hotel_address"), stay.get("home_name"), stay.get("home_address")]):
        st.subheader("Stay & Hotel Locations")
        sc1, sc2 = st.columns(2)
        if stay.get("hotel_name") or stay.get("hotel_address"):
            with sc1:
                hmap = f'<a class="maps-btn" href="{stay["hotel_maps_url"]}" target="_blank">📍 Hotel on Google Maps</a>' if stay.get("hotel_maps_url") else ""
                st.markdown(
                    f"""<div class="event-card">
                    <div style="font-size:0.75rem;text-transform:uppercase;color:#B87A19;font-weight:700;">Hotel Stay</div>
                    <div style="font-size:1.05rem;font-weight:700;color:#7C1D30;">{stay.get('hotel_name') or 'Wedding Hotel'}</div>
                    <div style="font-size:0.88rem;color:#57534E;">{stay.get('hotel_address','')}</div>
                    {hmap}
                    </div>""",
                    unsafe_allow_html=True,
                )
        if stay.get("home_name") or stay.get("home_address"):
            with sc2:
                fmap = f'<a class="maps-btn" href="{stay["home_maps_url"]}" target="_blank">📍 Home on Google Maps</a>' if stay.get("home_maps_url") else ""
                st.markdown(
                    f"""<div class="event-card">
                    <div style="font-size:0.75rem;text-transform:uppercase;color:#7C1D30;font-weight:700;">Home Stay</div>
                    <div style="font-size:1.05rem;font-weight:700;color:#7C1D30;">{stay.get('home_name') or 'Family Residence'}</div>
                    <div style="font-size:0.88rem;color:#57534E;">{stay.get('home_address','')}</div>
                    {fmap}
                    </div>""",
                    unsafe_allow_html=True,
                )

    # Quick 45-Second RSVP Form
    st.subheader("Quick 45-Second RSVP")
    with st.form("guest_rsvp_form"):
        c1, c2 = st.columns(2)
        with c1:
            g_name = st.text_input("Your Full Name *", value=matched_guest.get("full_name", "") if matched_guest else "")
        with c2:
            g_phone = st.text_input("WhatsApp / Mobile Number *", value=matched_guest.get("phone", "") if matched_guest else "")

        att_default = 0 if (not matched_guest or matched_guest.get("attending") != "no") else 1
        attending_choice = st.radio(
            "Are you attending? *",
            ["Yes, count me in!", "Sorry, cannot make it"],
            index=att_default,
            horizontal=True,
        )

        c3, c4, c5 = st.columns(3)
        with c3:
            guest_count = st.number_input("Total Guests", min_value=1, max_value=10, value=int(matched_guest.get("guest_count") or 1) if matched_guest else 1)
        with c4:
            arrival_date = st.text_input("Arrival Date (e.g. YYYY-MM-DD)", value=matched_guest.get("arrival_date", "") if matched_guest else "")
        with c5:
            arrival_time = st.text_input("Expected Time (e.g. 10:30 AM)", value=matched_guest.get("arrival_time", "") if matched_guest else "")

        c6, c7 = st.columns(2)
        with c6:
            stay_idx = 1 if (matched_guest and matched_guest.get("accommodation") == "Home Stay") else 0
            accommodation = st.radio("Home vs. Hotel", ["Hotel", "Home Stay"], index=stay_idx, horizontal=True)
            rooms_needed = st.number_input("Hotel Rooms Needed (if Hotel)", min_value=0, max_value=5, value=int(matched_guest.get("rooms_needed") or 1) if matched_guest else 1)
        with c7:
            pick_idx = 0 if (matched_guest and matched_guest.get("pickup_needed") == "Yes") else 1
            pickup_needed = st.radio("Station / Airport Pick-up Needed?", ["Yes", "No"], index=pick_idx, horizontal=True)
            pickup_point = st.selectbox("Pick-up Point (if Yes)", ["Railway Station", "Airport", "Bus Stand"])
            travel_notes = st.text_input("Train / Flight # or Note", value=matched_guest.get("travel_notes", "") if matched_guest else "")

        submitted = st.form_submit_button("Submit My RSVP", type="primary", use_container_width=True)
        if submitted:
            cleaned_p = clean_phone(g_phone)
            if not g_name.strip() or len(cleaned_p) < 7:
                st.error("Please enter your full name and a valid mobile number.")
            else:
                is_yes = attending_choice.startswith("Yes")
                target = matched_guest
                if not target:
                    for existing in db["guests"]:
                        if existing.get("phone") == cleaned_p:
                            target = existing
                            break
                if not target:
                    target = {"id": f"g_{int(datetime.now().timestamp())}", "wa_sent": False}
                    db["guests"].append(target)

                target.update(
                    {
                        "full_name": g_name.strip(),
                        "first_name": extract_first_name(g_name),
                        "phone": cleaned_p,
                        "attending": "yes" if is_yes else "no",
                        "guest_count": int(guest_count) if is_yes else 0,
                        "arrival_date": arrival_date.strip() if is_yes else "",
                        "arrival_time": arrival_time.strip() if is_yes else "",
                        "accommodation": accommodation if is_yes else "",
                        "rooms_needed": int(rooms_needed) if (is_yes and accommodation == "Hotel") else 0,
                        "pickup_needed": pickup_needed if is_yes else "",
                        "pickup_point": pickup_point if (is_yes and pickup_needed == "Yes") else "",
                        "travel_notes": travel_notes.strip() if (is_yes and pickup_needed == "Yes") else "",
                        "submitted_at": datetime.now().strftime("%d %b, %I:%M %p"),
                    }
                )
                save_db(db)
                st.success(f"Thank you, {target['first_name']}! Your RSVP has been saved.")
                if is_yes:
                    st.balloons()


# ===========================================================================
# HOST ADMIN DASHBOARD (/admin)
# ===========================================================================
else:
    if not st.session_state.get("admin_unlocked"):
        st.markdown("#### 🔒 Host Admin Login")
        pin_try = st.text_input("Enter Host PIN", type="password")
        if st.button("Unlock Dashboard", type="primary"):
            if pin_try.strip() == get_admin_pin():
                st.session_state.admin_unlocked = True
                st.rerun()
            else:
                st.error("Incorrect PIN.")
        st.caption("Default PIN is `1234` unless you set `ADMIN_PIN` in Streamlit Secrets.")
        st.stop()

    # Top KPI Summary Cards
    confirmed = [g for g in db["guests"] if g.get("attending") == "yes"]
    total_headcount = sum(int(g.get("guest_count") or 1) for g in confirmed)
    total_rooms = sum(int(g.get("rooms_needed") or 1) for g in confirmed if g.get("accommodation") == "Hotel")
    home_stays = sum(1 for g in confirmed if g.get("accommodation") == "Home Stay")
    pickups = sum(1 for g in confirmed if g.get("pickup_needed") == "Yes")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Guests Confirmed", total_headcount, f"{len(confirmed)} / {len(db['guests'])} groups")
    k2.metric("Hotel Rooms Needed", total_rooms)
    k3.metric("Home Stays", home_stays)
    k4.metric("Pick-ups Requested", pickups)

    tab_setup, tab_dispatch, tab_logistics = st.tabs(
        ["1. Wedding & Events Setup", "2. Guests & WhatsApp Queue", "3. Live Logistics Table"]
    )

    # ---------------- TAB 1: WEDDING & EVENTS SETUP ----------------
    with tab_setup:
        col_left, col_right = st.columns(2)
        with col_left:
            with st.form("wedding_header_form"):
                st.markdown("##### Wedding Header & Countdown")
                s = db["settings"]
                couple_title = st.text_input("Couple / Celebration Title", value=s.get("couple_title", ""))
                subtitle = st.text_input("Welcome Tagline", value=s.get("subtitle", ""))
                date_range = st.text_input("Event Dates Display", value=s.get("date_range", ""))
                city = st.text_input("City / Location", value=s.get("city", ""))
                countdown_iso = st.text_input("Countdown Target (YYYY-MM-DDTHH:MM)", value=s.get("countdown_iso", ""))
                if st.form_submit_button("Save Wedding Header", type="primary"):
                    s.update(
                        {
                            "couple_title": couple_title.strip(),
                            "subtitle": subtitle.strip(),
                            "date_range": date_range.strip(),
                            "city": city.strip(),
                            "countdown_iso": countdown_iso.strip(),
                        }
                    )
                    save_db(db)
                    st.success("Wedding header saved!")

        with col_right:
            with st.form("stay_locations_form"):
                st.markdown("##### Stay & Hotel Locations")
                stay = db["stay"]
                hotel_name = st.text_input("Hotel Name", value=stay.get("hotel_name", ""))
                hotel_address = st.text_input("Hotel Address", value=stay.get("hotel_address", ""))
                hotel_maps_url = st.text_input("Hotel Google Maps URL", value=stay.get("hotel_maps_url", ""))
                home_name = st.text_input("Home Stay Name", value=stay.get("home_name", ""))
                home_address = st.text_input("Home Stay Address", value=stay.get("home_address", ""))
                home_maps_url = st.text_input("Home Google Maps URL", value=stay.get("home_maps_url", ""))
                if st.form_submit_button("Save Stay Locations", type="primary"):
                    stay.update(
                        {
                            "hotel_name": hotel_name.strip(),
                            "hotel_address": hotel_address.strip(),
                            "hotel_maps_url": hotel_maps_url.strip(),
                            "home_name": home_name.strip(),
                            "home_address": home_address.strip(),
                            "home_maps_url": home_maps_url.strip(),
                        }
                    )
                    save_db(db)
                    st.success("Stay locations saved!")

        st.divider()
        st.markdown("##### Wedding Events (Add / Delete)")
        with st.form("add_event_form"):
            ec1, ec2, ec3 = st.columns(3)
            ev_name = ec1.text_input("Event Name *", placeholder="e.g. Haldi, Mehendi, Sangeet...")
            ev_date = ec2.text_input("Date *")
            ev_time = ec3.text_input("Timing")
            ec4, ec5, ec6 = st.columns(3)
            ev_dress = ec4.text_input("Dress Code")
            ev_venue = ec5.text_input("Venue Name")
            ev_maps = ec6.text_input("Google Maps URL")
            if st.form_submit_button("+ Add Wedding Event", type="primary"):
                if not ev_name.strip() or not ev_date.strip():
                    st.error("Event Name and Date are required.")
                else:
                    db["events"].append(
                        {
                            "id": f"ev_{int(datetime.now().timestamp())}",
                            "name": ev_name.strip(),
                            "date": ev_date.strip(),
                            "time": ev_time.strip(),
                            "dress_code": ev_dress.strip(),
                            "venue": ev_venue.strip(),
                            "maps_url": ev_maps.strip(),
                        }
                    )
                    save_db(db)
                    st.success(f"Added {ev_name.strip()}!")
                    st.rerun()

        for idx, ev in enumerate(db["events"]):
            rc1, rc2 = st.columns([5, 1])
            rc1.write(f"**{ev['name']}** — {ev.get('date','')} {ev.get('time','')} | {ev.get('venue','')}")
            if rc2.button("Delete", key=f"del_ev_{idx}"):
                db["events"].pop(idx)
                save_db(db)
                st.rerun()

    # ---------------- TAB 2: GUESTS & WHATSAPP QUEUE ----------------
    with tab_dispatch:
        gc1, gc2 = st.columns(2)
        with gc1:
            st.markdown("##### Add Guests (Bulk Paste or CSV)")
            bulk_text = st.text_area("One per line: Full Name, Phone", height=120, placeholder="Full Name, 10-digit number")
            csv_file = st.file_uploader("Or upload CSV (columns: Name, Phone)", type=["csv", "txt"])
            if st.button("Add Guests to List", type="primary"):
                raw_lines = bulk_text.splitlines()
                if csv_file is not None:
                    raw_lines.extend(csv_file.getvalue().decode("utf-8", errors="ignore").splitlines())
                added = 0
                for line in raw_lines:
                    line = line.strip()
                    if not line or re.match(r"^name\s*[,\t]", line, re.I):
                        continue
                    parts = [p.strip().strip('"') for p in re.split(r"[,\t]+", line)]
                    if len(parts) < 2:
                        continue
                    full_name, phone = parts[0], clean_phone(parts[1])
                    if not full_name or len(phone) < 7:
                        continue
                    if any(g["phone"] == phone for g in db["guests"]):
                        continue
                    db["guests"].append(
                        {
                            "id": f"g_{int(datetime.now().timestamp())}_{added}",
                            "full_name": full_name,
                            "first_name": extract_first_name(full_name),
                            "phone": phone,
                            "wa_sent": False,
                            "attending": None,
                            "guest_count": 1,
                            "arrival_date": "",
                            "arrival_time": "",
                            "accommodation": "",
                            "rooms_needed": 1,
                            "pickup_needed": "",
                            "pickup_point": "",
                            "travel_notes": "",
                            "submitted_at": "",
                        }
                    )
                    added += 1
                if added:
                    save_db(db)
                    st.success(f"Added {added} guest(s)!")
                    st.rerun()
                else:
                    st.warning("No new valid guests found. Use format: Full Name, Phone")

        with gc2:
            with st.form("wa_template_form"):
                st.markdown("##### WhatsApp Message Template")
                wa_tmpl = st.text_area("Message ({first_name} & {invite_link})", value=db["settings"].get("whatsapp_template", DEFAULT_TEMPLATE), height=115)
                bc1, bc2 = st.columns([3, 1])
                base_url = bc1.text_input("Your Hosted Streamlit URL", value=db["settings"].get("base_url", ""), placeholder="https://your-app.streamlit.app")
                cc = bc2.text_input("Country Code", value=db["settings"].get("country_code", "91"))
                if st.form_submit_button("Save Template", type="primary"):
                    db["settings"]["whatsapp_template"] = wa_tmpl.strip() or DEFAULT_TEMPLATE
                    db["settings"]["base_url"] = base_url.strip()
                    db["settings"]["country_code"] = re.sub(r"\D", "", cc) or "91"
                    save_db(db)
                    st.success("Template & link base URL saved!")

        # Guided Fast Send Queue
        unsent = [g for g in db["guests"] if not g.get("wa_sent")]
        st.divider()
        st.markdown("##### ⚡ Guided Fast Send Queue")
        if not db["guests"]:
            st.info("Add guests above to start sending personalized WhatsApp invites.")
        elif not unsent:
            st.success(f"All {len(db['guests'])} guests are marked as sent!")
        else:
            nxt = unsent[0]
            sent_n = len(db["guests"]) - len(unsent)
            qc1, qc2, qc3 = st.columns([3, 2, 2])
            qc1.markdown(f"**Next ({sent_n + 1}/{len(db['guests'])}):** {nxt['full_name']} (`{nxt['phone']}`)")
            qc2.markdown(f'<a class="wa-btn" href="{build_whatsapp_url(db, nxt)}" target="_blank">💬 Open WhatsApp for {nxt["first_name"]}</a>', unsafe_allow_html=True)
            if qc3.button("Mark Sent & Next →", type="primary"):
                nxt["wa_sent"] = True
                save_db(db)
                st.rerun()

        # Full Guest List with Inline Edit
        st.markdown(f"##### All Guests ({len(db['guests'])})")
        for idx, g in enumerate(db["guests"]):
            r1, r2, r3, r4, r5 = st.columns([2.2, 1.5, 1.8, 1.0, 0.8])
            new_name = r1.text_input("Name", value=g["full_name"], key=f"gn_{g['id']}", label_visibility="collapsed")
            new_phone = r2.text_input("Phone", value=g["phone"], key=f"gp_{g['id']}", label_visibility="collapsed")
            if new_name.strip() != g["full_name"] or clean_phone(new_phone) != g["phone"]:
                g["full_name"] = new_name.strip() or g["full_name"]
                g["first_name"] = extract_first_name(g["full_name"])
                g["phone"] = clean_phone(new_phone) or g["phone"]
                save_db(db)
            r3.markdown(f'<a class="wa-btn" href="{build_whatsapp_url(db, g)}" target="_blank">Send on WhatsApp</a>', unsafe_allow_html=True)
            sent_label = "✅ Sent" if g.get("wa_sent") else "Mark Sent"
            if r4.button(sent_label, key=f"sent_{g['id']}"):
                g["wa_sent"] = not g.get("wa_sent")
                save_db(db)
                st.rerun()
            if r5.button("🗑️", key=f"del_g_{g['id']}"):
                db["guests"].pop(idx)
                save_db(db)
                st.rerun()

    # ---------------- TAB 3: LIVE LOGISTICS TABLE ----------------
    with tab_logistics:
        if not db["guests"]:
            st.info("No guests in your list yet.")
        else:
            df = pd.DataFrame(
                [
                    {
                        "Guest Name": g.get("full_name", ""),
                        "Phone": g.get("phone", ""),
                        "Attending?": "Yes" if g.get("attending") == "yes" else ("No" if g.get("attending") == "no" else "Pending"),
                        "Guests": g.get("guest_count", 0) if g.get("attending") == "yes" else 0,
                        "Arrival Date & Time": f"{g.get('arrival_date','')} {g.get('arrival_time','')}".strip() or "—",
                        "Home vs Hotel": f"Hotel ({g.get('rooms_needed',1)} rm)" if g.get("accommodation") == "Hotel" else (g.get("accommodation") or "—"),
                        "Pick-up Needed?": f"Yes ({g.get('pickup_point','')}) {g.get('travel_notes','')}".strip() if g.get("pickup_needed") == "Yes" else (g.get("pickup_needed") or "—"),
                        "Submitted At": g.get("submitted_at") or "—",
                    }
                    for g in db["guests"]
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)

            csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="📥 Export to Excel / CSV",
                data=csv_bytes,
                file_name="wedding-rsvp-logistics.csv",
                mime="text/csv",
                type="primary",
            )
