import base64
import json
import os
import re
from datetime import datetime, time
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
# Elegant Styling (Royal Maroon, Ivory & Antique Gold)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      .stApp { background-color: #FDFBF7; color: #1F191A; }
      
      /* Hero Box */
      .hero-box {
        background: linear-gradient(135deg, #5C1120 0%, #7C1D30 55%, #9A243C 100%);
        border: 2px solid #E5B24C;
        border-radius: 20px;
        padding: 2.3rem 1.6rem;
        text-align: center;
        color: #FFFFFF;
        margin-bottom: 1.6rem;
        box-shadow: 0 10px 28px rgba(92,17,32,0.15);
      }
      .hero-box h1 { color: #FFFFFF; margin-bottom: 0.35rem; font-family: Georgia, serif; font-size: 2.3rem; font-weight: 700; }
      .hero-sub { color: #FAE3A5; font-size: 0.95rem; letter-spacing: 0.14em; text-transform: uppercase; font-weight: 600; }
      .welcome-pill {
        display: inline-block;
        background: rgba(255,255,255,0.14);
        border: 1px solid rgba(250,227,165,0.55);
        border-radius: 14px;
        padding: 0.85rem 1.4rem;
        margin-top: 1rem;
        color: #FDF3D7;
        font-size: 1.2rem;
        font-style: italic;
        font-family: Georgia, serif;
      }
      
      /* Location & Event Cards */
      .location-card {
        background: #FFFFFF;
        border: 1px solid #F1E5D1;
        border-top: 4px solid #7C1D30;
        border-radius: 16px;
        padding: 1.4rem;
        margin-bottom: 1rem;
        box-shadow: 0 4px 14px rgba(124,29,48,0.06);
      }
      
      /* Admin Metric Cards */
      .admin-kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 1.2rem 1rem;
        text-align: center;
        box-shadow: 0 2px 8px rgba(0,0,0,0.03);
      }
      .admin-kpi-val { font-size: 1.8rem; font-weight: 800; color: #7C1D30; }
      .admin-kpi-label { font-size: 0.82rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.05em; margin-top: 4px; }
      
      /* Action Buttons */
      .wa-btn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: #25D366;
        color: #FFFFFF !important;
        text-decoration: none !important;
        font-weight: 700;
        padding: 0.5rem 1rem;
        border-radius: 10px;
        font-size: 0.88rem;
        transition: all 0.2s ease;
      }
      .wa-btn:hover { background-color: #1EB858; transform: translateY(-1px); }
      
      .maps-btn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: #FDF2F4;
        color: #7C1D30 !important;
        border: 1px solid #F9D0D9;
        text-decoration: none !important;
        font-weight: 700;
        padding: 0.55rem 1.1rem;
        border-radius: 10px;
        font-size: 0.9rem;
        margin-top: 0.7rem;
      }
      .maps-btn:hover { background-color: #FCE7EB; }
    </style>
    """,
    unsafe_allow_html=True,
)

LOCAL_DATA_PATH = "data/wedding_data.json"
DEFAULT_TEMPLATE = (
    "Hey {first_name}! 🥂 The wedding bells are ringing! You are warmly invited to celebrate the "
    "wedding with us in Rajgir. Please check out the schedule and confirm your arrival and transit here: {invite_link}"
)


def empty_db() -> dict:
    return {
        "settings": {
            "couple_title": "Wedding Celebration",
            "subtitle": "Shubh Vivah",
            "date_range": "1 December – 3 December, 2026",
            "city": "Rajgir, Bihar",
            "countdown_iso": "2026-12-01T10:00:00",
            "base_url": "https://atomic225-wedding-rsvp-app-56q5q9.streamlit.app",
            "country_code": "91",
            "whatsapp_template": DEFAULT_TEMPLATE,
        },
        "stay": {
            "hotel_name": "Wedding Guest Hotel (Rajgir)",
            "hotel_address": "Rajgir, Bihar",
            "hotel_maps_url": "https://maps.google.com/?q=Rajgir",
            "bhagalpur_home_name": "Groom's Residence (Bhagalpur)",
            "bhagalpur_home_address": "Bhagalpur, Bihar",
            "bhagalpur_home_maps_url": "https://maps.google.com/?q=Bhagalpur",
            "lawn_title": "Wedding Lawn (Rajgir)",
            "lawn_note": "The marriage ceremony is at the Wedding Lawn in Rajgir, which is just 1 km walking distance from the hotel. Everyone will gather at the hotel in Rajgir and we will walk together in the festive Baraat procession!",
        },
        "events": [
            {
                "id": "ev_1",
                "name": "Haldi & Sangeet",
                "date": "1 December 2026",
                "time": "Evening onwards",
                "dress_code": "Festive / Ethnic",
                "venue": "Groom's Residence, Bhagalpur",
            },
            {
                "id": "ev_2",
                "name": "Wedding & Baraat",
                "date": "3 December 2026",
                "time": "Night / Pheras",
                "dress_code": "Traditional Indian",
                "venue": "Wedding Lawn, Rajgir (1 km walk from hotel)",
            },
        ],
        "guests": [],
        "contacts": [
            {"name": "Shubham", "role": "Guest Relations", "phone": "+919229247588"},
            {"name": "Jayant", "role": "Guest Relations", "phone": "+917681855882"},
            {"name": "Rajdeep Da", "role": "Guest Relations Manager", "phone": "+919051403062"},
        ],
    }


# ---------------------------------------------------------------------------
# GitHub Persistence (Automatic sync to GitHub repository)
# ---------------------------------------------------------------------------
def _github_config():
    token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    repo = st.secrets.get("GITHUB_REPO", "Atomic225/wedding-rsvp") if hasattr(st, "secrets") else "Atomic225/wedding-rsvp"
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
        except Exception:
            pass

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
    base["events"] = data.get("events", base["events"])
    base["guests"] = data.get("guests", [])
    if "contacts" in data:
        base["contacts"] = data["contacts"]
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
        except Exception:
            pass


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


def sanitize_url(url: str) -> str:
    url = (url or "").strip()
    if url and not url.startswith(("http://", "https://")):
        return "https://" + url
    return url


def build_invite_link(db: dict, guest: dict) -> str:
    base = (db["settings"].get("base_url") or "https://atomic225-wedding-rsvp-app-56q5q9.streamlit.app").rstrip("/")
    phone = guest.get("phone") or guest.get("id", "")
    return f"{base}/?guest={quote(phone)}"


def build_whatsapp_url(db: dict, guest: dict) -> str:
    cc = re.sub(r"\D", "", db["settings"].get("country_code", "91")) or "91"
    phone = re.sub(r"\D", "", guest.get("phone", ""))
    if len(phone) == 10:
        phone = cc + phone
    tmpl = db["settings"].get("whatsapp_template") or DEFAULT_TEMPLATE
    fname = guest.get("first_name") or extract_first_name(guest.get("full_name", "")) or "Friend"
    msg = tmpl.replace("{first_name}", fname).replace("{invite_link}", build_invite_link(db, guest))
    return f"https://wa.me/{phone}?text={quote(msg)}"


def get_admin_pin() -> str:
    if hasattr(st, "secrets") and "ADMIN_PIN" in st.secrets:
        return str(st.secrets["ADMIN_PIN"])
    return "696969"


# ---------------------------------------------------------------------------
# Load Database
# ---------------------------------------------------------------------------
db = load_db()
st.session_state.db = db

params = st.query_params
guest_param = params.get("guest", "")
is_admin_route = params.get("admin", "") in ("1", "true", "yes")

title_display = db["settings"].get("couple_title") or "Wedding Celebration"

# View Mode Switcher
if guest_param and not is_admin_route:
    mode = "guest"
else:
    col_brand, col_nav = st.columns([3, 2])
    with col_brand:
        st.markdown(f"### ✦ {title_display}")
    with col_nav:
        mode = st.radio(
            "View Mode",
            options=["guest", "admin"],
            format_func=lambda x: "Guest RSVP Portal" if x == "guest" else "Host Admin Dashboard",
            horizontal=True,
            label_visibility="collapsed",
        )

# ===========================================================================
# 1. GUEST PORTAL VIEW (?guest=<phone_or_id> or General RSVP)
# ===========================================================================
if mode == "guest":
    matched_guest = None
    if guest_param:
        cleaned_param = clean_phone(guest_param)
        for g in db["guests"]:
            if g.get("phone") == cleaned_param or g.get("id") == guest_param:
                matched_guest = g
                break

    s = db["settings"]
    stay = db["stay"]

    first_name = matched_guest["first_name"] if matched_guest else ""
    welcome_line = (
        f"Welcome, {first_name}! We can't wait to celebrate with you!"
        if first_name
        else "Welcome! Please confirm your attendance & arrival."
    )

    countdown_html = ""
    if s.get("countdown_iso"):
        try:
            target_dt = datetime.fromisoformat(s["countdown_iso"])
            delta = target_dt - datetime.now()
            if delta.total_seconds() > 0:
                days = delta.days
                hours = delta.seconds // 3600
                countdown_html = (
                    f"<div style='margin-top:0.9rem;color:#FAE3A5;font-weight:700;font-size:1.1rem;'>"
                    f"⏳ {days} Days • {hours} Hours to go until Haldi & Sangeet!</div>"
                )
        except Exception:
            pass

    hero_title = s.get("couple_title") or "Wedding Celebration"
    st.markdown(
        f"""
        <div class="hero-box">
          <div class="hero-sub">✦ {s.get('subtitle','Shubh Vivah')} ✦</div>
          <h1>{hero_title}</h1>
          <div style='color:#FAE3A5;margin-top:0.4rem;font-size:1.05rem;'>{s.get('date_range','1 – 3 December 2026')} • {s.get('city','Rajgir, Bihar')}</div>
          {countdown_html}
          <div class="welcome-pill">{welcome_line}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Key Events Schedule
    st.subheader("📅 Wedding Dates & Schedule")
    ev1, ev2 = st.columns(2)
    with ev1:
        bhagalpur_map_url = sanitize_url(stay.get("bhagalpur_home_maps_url", ""))
        bhagalpur_home_title = stay.get("bhagalpur_home_name", "Groom's Residence (Bhagalpur)")
        bhagalpur_home_addr = stay.get("bhagalpur_home_address", "Bhagalpur, Bihar")
        bhagalpur_map_btn = f'<a class="maps-btn" href="{bhagalpur_map_url}" target="_blank">📍 Open Bhagalpur Home on Google Maps</a>' if bhagalpur_map_url else ""
        st.markdown(
            f"""
            <div class="location-card" style="border-top-color:#B87A19;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#B87A19;font-weight:800;">DAY 1 • 1 DECEMBER 2026</div>
              <div style="font-size:1.25rem;font-weight:700;color:#7C1D30;margin-top:2px;">💛 Haldi & Sangeet Ceremony</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">⏰ <b>Time:</b> Evening onwards</div>
              <div style="font-size:0.92rem;color:#44403C;">👔 <b>Dress Code:</b> Festive / Ethnic</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">🏡 <b>Venue:</b> {bhagalpur_home_title} ({bhagalpur_home_addr})</div>
              {bhagalpur_map_btn}
            </div>
            """,
            unsafe_allow_html=True,
        )
    with ev2:
        st.markdown(
            """
            <div class="location-card" style="border-top-color:#7C1D30;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#7C1D30;font-weight:800;">DAY 3 • 3 DECEMBER 2026</div>
              <div style="font-size:1.25rem;font-weight:700;color:#7C1D30;margin-top:2px;">💍 Wedding Ceremony & Baraat</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">⏰ <b>Time:</b> Night / Pheras</div>
              <div style="font-size:0.92rem;color:#44403C;">👔 <b>Dress Code:</b> Royal / Traditional Indian</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">🎪 <b>Venue:</b> Wedding Lawn, Rajgir (1 km walk from guest hotel)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Hotel & Walking Procession to Wedding Lawn in Rajgir
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("🏨 Guest Hotel in Rajgir & 🚶 Baraat Procession to Lawn")
    loc1, loc2 = st.columns(2)
    with loc1:
        hotel_map_url = sanitize_url(stay.get("hotel_maps_url", ""))
        hotel_map_btn = f'<a class="maps-btn" href="{hotel_map_url}" target="_blank">📍 Open Hotel on Google Maps</a>' if hotel_map_url else ""
        st.markdown(
            f"""
            <div class="location-card" style="border-top-color:#B87A19;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#B87A19;font-weight:800;">GUEST HOTEL (RAJGIR)</div>
              <div style="font-size:1.2rem;font-weight:700;color:#7C1D30;margin-top:2px;">🏨 {stay.get('hotel_name') or 'Wedding Guest Hotel'}</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">{stay.get('hotel_address','Rajgir, Bihar')}</div>
              {hotel_map_btn}
            </div>
            """,
            unsafe_allow_html=True,
        )
    with loc2:
        lawn_display = stay.get("lawn_title") or "Wedding Lawn (Rajgir)"
        lawn_note_display = stay.get("lawn_note") or "The marriage ceremony is at the Wedding Lawn in Rajgir, which is just 1 km walking distance from the hotel. Everyone will gather at the hotel in Rajgir and we will walk together in the festive Baraat procession!"
        st.markdown(
            f"""
            <div class="location-card" style="border-top-color:#7C1D30;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#7C1D30;font-weight:800;">WEDDING LAWN IN RAJGIR (1 KM WALK)</div>
              <div style="font-size:1.2rem;font-weight:700;color:#7C1D30;margin-top:2px;">🎪 {lawn_display}</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;line-height:1.5;">
                {lawn_note_display}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ----------------- QUICK RSVP FORM -----------------
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("✍️ Quick RSVP & Attendance Confirmation")

    r1, r2 = st.columns(2)
    with r1:
        g_name = st.text_input(
            "Your Full Name *",
            value=matched_guest.get("full_name", "") if matched_guest else "",
            placeholder="e.g. Rahul Sharma",
            key="rsvp_name_in",
        )
    with r2:
        g_phone = st.text_input(
            "WhatsApp / Mobile Number *",
            value=matched_guest.get("phone", "") if matched_guest else "",
            placeholder="e.g. 9876543210",
            key="rsvp_phone_in",
        )

    att_saved = matched_guest.get("attending") if matched_guest else None
    if att_saved == "yes":
        att_default = 0
    elif att_saved == "maybe":
        att_default = 1
    elif att_saved == "no":
        att_default = 2
    else:
        att_default = 0

    attending_choice = st.radio(
        "Are you coming to celebrate with us? *",
        ["Yes, count me in! 🎉", "Maybe / Tentative 🤔", "Sorry, cannot make it 🤍"],
        index=att_default,
        horizontal=True,
        key="rsvp_attending_choice",
    )

    is_attending = not attending_choice.startswith("Sorry")
    is_definite_yes = attending_choice.startswith("Yes")
    is_maybe = attending_choice.startswith("Maybe")

    if is_attending:
        sched_title = "##### ✈️🚆 Travel Mode & Expected Arrival Schedule"
        if is_maybe:
            sched_title += " (Tentative)"
        st.markdown("---")
        st.markdown(sched_title)

        c_mode, c_hub = st.columns(2)
        with c_mode:
            mode_options = [
                "✈️ Flight",
                "🚆 Train",
            ]
            saved_hub = matched_guest.get("transit_hub", "") if matched_guest else ""
            default_mode_idx = 0
            if any(k in saved_hub for k in ["Train", "Station", "RGD", "Junction", "Exp", "🚆"]):
                default_mode_idx = 1

            selected_mode = st.selectbox(
                "How are you travelling? *",
                mode_options,
                index=default_mode_idx,
                key="rsvp_mode_sel",
            )

        with c_hub:
            if "Flight" in selected_mode:
                flight_choices = [
                    "✈️ Patna Airport (Jay Prakash Narayan Airport - PAT)",
                    "✈️ Gaya International Airport (GAY)",
                ]
                default_flight_idx = 0
                for i, fc in enumerate(flight_choices):
                    if saved_hub and (saved_hub in fc or fc.startswith(saved_hub)):
                        default_flight_idx = i
                        break
                selected_hub = st.selectbox(
                    "Select Arrival Airport *",
                    flight_choices,
                    index=default_flight_idx,
                    key="rsvp_flight_hub_sel",
                )
            else:
                saved_train_note = saved_hub.replace("🚆", "").strip() if saved_hub.startswith("🚆") else (matched_guest.get("travel_mode_detail", "") if matched_guest else "")
                selected_hub = st.text_input(
                    "Train Details / Station / Train Name *",
                    value=saved_train_note,
                    placeholder="e.g. 12392 Shramjeevi Express / Patna Jn / Rajgir Station / Seat B3",
                    key="rsvp_train_chat_in",
                    help="Enter your train name/number or destination station",
                )

        c_date, c_time, c_count = st.columns([1.5, 1.2, 1])
        with c_date:
            date_options = [
                "1 December (Haldi & Sangeet Day)",
                "2 December (Pre-Wedding Day)",
                "3 December (Wedding & Baraat Day)",
                "30 November (Early Arrival)",
                "Other / Day Visit",
            ]
            saved_date = matched_guest.get("arrival_date", "") if matched_guest else ""
            default_date_idx = 0
            for i, opt in enumerate(date_options):
                if saved_date and (saved_date in opt or opt.startswith(saved_date)):
                    default_date_idx = i
                    break
            arrival_date_sel = st.selectbox("Arrival Date *", date_options, index=default_date_idx, key="rsvp_date_sel")

        with c_time:
            default_t = time(12, 0)
            if matched_guest and matched_guest.get("arrival_time"):
                try:
                    default_t = datetime.strptime(matched_guest.get("arrival_time"), "%I:%M %p").time()
                except Exception:
                    pass
            arrival_time_val = st.time_input("Expected Arrival Time ⏰", value=default_t, key="rsvp_time_sel")

        with c_count:
            guest_count = st.number_input(
                "Total People Arriving 👥",
                min_value=1,
                max_value=10,
                value=int(matched_guest.get("guest_count") or 1) if matched_guest else 1,
                key="rsvp_count_sel",
            )

        f_note1, f_note2 = st.columns(2)
        with f_note1:
            travel_mode_detail = st.text_input(
                "Flight / Train # or Travel Note / Any Special Request or Needs? (Optional)",
                value=matched_guest.get("travel_mode_detail", "") if matched_guest else "",
                placeholder="e.g. 6E-212 / 12392 Shramjeevi Exp / Need ground floor room / pure veg food",
                key="rsvp_note_in",
            )
        with f_note2:
            groom_demand = st.text_input(
                "Wishes & Fun Demand for the Groom 🎁 (Optional)",
                value=matched_guest.get("groom_demand", "") if matched_guest else "",
                placeholder="e.g. Specific DJ song / drink preference / excited to dance!",
                key="rsvp_demand_in",
            )
    else:
        selected_mode = ""
        selected_hub = ""
        arrival_date_sel = ""
        arrival_time_val = None
        guest_count = 0
        travel_mode_detail = ""
        groom_demand = st.text_input(
            "Wishes for the Couple (Optional)",
            value=matched_guest.get("groom_demand", "") if matched_guest else "",
            placeholder="Send your warm wishes to the couple!",
            key="rsvp_demand_decline",
        )

    st.markdown("<br>", unsafe_allow_html=True)
    submitted = st.button("💌 Submit My RSVP", type="primary", use_container_width=True, key="submit_rsvp_btn")
    if submitted:
        cleaned_p = clean_phone(g_phone)
        if not g_name.strip() or len(cleaned_p) < 7:
            st.error("Please provide both your name and a valid 10-digit mobile number.")
        else:
            time_str = arrival_time_val.strftime("%I:%M %p") if (is_attending and arrival_time_val) else ""

            # Format hub name cleanly
            if is_attending:
                if "Flight" in selected_mode:
                    clean_hub = selected_hub.split("(")[0].strip()
                else:
                    clean_hub = f"🚆 {selected_hub.strip()}" if selected_hub.strip() else "🚆 Train"
            else:
                clean_hub = ""

            target_guest = None
            for g in db["guests"]:
                if clean_phone(g.get("phone", "")) == cleaned_p:
                    target_guest = g
                    break

            if not target_guest:
                target_guest = {
                    "id": f"g_{int(datetime.now().timestamp())}",
                    "phone": cleaned_p,
                    "wa_sent": False,
                }
                db["guests"].append(target_guest)

            att_val = "yes" if is_definite_yes else ("maybe" if is_maybe else "no")

            target_guest.update(
                {
                    "full_name": g_name.strip(),
                    "first_name": extract_first_name(g_name.strip()),
                    "phone": cleaned_p,
                    "attending": att_val,
                    "guest_count": int(guest_count) if is_attending else 0,
                    "transit_hub": clean_hub if is_attending else "",
                    "arrival_date": arrival_date_sel if is_attending else "",
                    "arrival_time": time_str if is_attending else "",
                    "pickup_coordination": "",
                    "travel_mode_detail": travel_mode_detail.strip() if is_attending else "",
                    "groom_demand": groom_demand.strip(),
                    "submitted_at": datetime.now().strftime("%d %b, %I:%M %p"),
                }
            )

            save_db(db)
            st.success(f"🎉 Thank you, {target_guest['first_name']}! Your response has been saved.")
            if is_definite_yes:
                st.balloons()
                st.info(
                    f"📍 Arrival noted at **{target_guest['transit_hub']}** on **{target_guest['arrival_date']}** at **{target_guest['arrival_time']}**."
                )
            elif is_maybe:
                st.info(
                    f"🤔 We've noted that you might join us! Your tentative arrival is saved for **{target_guest['arrival_date']}**."
                )
            else:
                st.info("🤍 Thank you for letting us know! We will miss celebrating with you.")

    # ── Getting There: Train Info ──────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(
        """
        <div style="background:#FFF8E1; border:1px solid #FFD54F; border-left:5px solid #F59E0B;
                    border-radius:12px; padding:1rem 1.3rem; margin-bottom:0.6rem;">
          <div style="font-weight:800; color:#92400E; font-size:1rem; margin-bottom:4px;">
            🚆 Arriving by Train to Rishu's Home (Bhagalpur)?
          </div>
          <div style="color:#78350F; font-size:0.93rem; line-height:1.6;">
            Get off at <b>Pirpainti Station</b> &nbsp;•&nbsp; Station Code: <b>PPT</b><br>
            It is the nearest railway station to the Groom's residence.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Guest Relations Contacts ───────────────────────────────────────────
    contacts = db.get("contacts", [])
    if contacts:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("### 📞 For Any Queries or Requests")
        st.caption("Our guest relations team is here to help you with any questions or special needs.")
        contact_cols = st.columns(len(contacts))
        for ci, (col, contact) in enumerate(zip(contact_cols, contacts)):
            with col:
                phone_raw = contact.get("phone", "")
                phone_digits = "".join(c for c in phone_raw if c.isdigit())
                wa_link = f"https://wa.me/{phone_digits}" if phone_digits else "#"
                st.markdown(
                    f"""
                    <div style="background:#FFFFFF; border:1px solid #F1E5D1; border-top:4px solid #7C1D30;
                                border-radius:14px; padding:1.1rem; text-align:center; box-shadow:0 3px 10px rgba(124,29,48,0.07);">
                      <div style="font-size:1.6rem;">{'👑' if 'Manager' in contact.get('role','') else '🙋'}</div>
                      <div style="font-weight:800; color:#1F191A; margin-top:4px;">{contact.get('name','')}</div>
                      <div style="font-size:0.8rem; color:#7C1D30; font-weight:600; text-transform:uppercase; letter-spacing:0.05em;">{contact.get('role','')}</div>
                      <div style="margin-top:8px;">
                        <a href="tel:{phone_raw}" style="color:#44403C; font-size:0.9rem; text-decoration:none;">{phone_raw}</a>
                      </div>
                      <div style="margin-top:8px;">
                        <a href="{wa_link}" target="_blank" class="wa-btn" style="font-size:0.82rem; padding:0.4rem 0.9rem;">💬 WhatsApp</a>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


# ===========================================================================
# 2. BEAUTIFIED HOST ADMIN DASHBOARD (/admin)
# ===========================================================================
else:
    if not st.session_state.get("admin_unlocked"):
        st.markdown(
            """
            <div style="max-width: 420px; margin: 3rem auto; background: white; padding: 2rem; border-radius: 16px; border: 1px solid #E2E8F0; box-shadow: 0 4px 20px rgba(0,0,0,0.06); text-align: center;">
              <div style="font-size: 2.2rem; margin-bottom: 0.5rem;">🔒</div>
              <h3 style="color: #7C1D30; margin-bottom: 0.5rem;">Host Admin Login</h3>
              <p style="font-size: 0.88rem; color: #64748B;">Enter your 6-digit Host Passcode to view responses and manage invites.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        col_c1, col_c2, col_c3 = st.columns([1, 1.2, 1])
        with col_c2:
            pin_try = st.text_input("Enter Passcode", type="password", placeholder="6-digit passcode")
            if st.button("Unlock Dashboard", type="primary", use_container_width=True):
                if pin_try.strip() == get_admin_pin():
                    st.session_state.admin_unlocked = True
                    st.rerun()
                else:
                    st.error("Incorrect passcode.")
        st.stop()

    # Admin Header & Metrics
    st.markdown(
        """
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: 1.5rem; padding-bottom: 1rem; border-bottom: 1px solid #E2E8F0;">
          <div>
            <h2 style="color:#7C1D30; margin:0;">👑 Host Control Center</h2>
            <div style="color:#64748B; font-size:0.9rem;">Rajgir Wedding Logistics & Guest RSVP Overview</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    confirmed = [g for g in db["guests"] if g.get("attending") == "yes"]
    maybe_guests = [g for g in db["guests"] if g.get("attending") == "maybe"]
    declined = [g for g in db["guests"] if g.get("attending") == "no"]
    pending = [g for g in db["guests"] if not g.get("attending")]
    total_headcount = sum(int(g.get("guest_count") or 1) for g in confirmed)
    
    # Hub categorizations
    airport_arrivals = sum(1 for g in confirmed if any(k in g.get("transit_hub", "") for k in ["Airport", "PAT", "GAY", "Flight"]))
    train_arrivals = sum(1 for g in confirmed if any(k in g.get("transit_hub", "") for k in ["Train", "Station", "RGD", "Junction", "Exp", "🚆"]))

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(
            f"""
            <div class="admin-kpi-card">
              <div class="admin-kpi-val" style="color:#059669;">{total_headcount}</div>
              <div class="admin-kpi-label">👥 Confirmed Headcount ({len(confirmed)} RSVPs)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f"""
            <div class="admin-kpi-card">
              <div class="admin-kpi-val" style="color:#2563EB;">{airport_arrivals}</div>
              <div class="admin-kpi-label">✈️ Flight Arrivals (Patna/Gaya)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""
            <div class="admin-kpi-card">
              <div class="admin-kpi-val" style="color:#B45309;">{train_arrivals}</div>
              <div class="admin-kpi-label">🚆 Train Arrivals</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            f"""
            <div class="admin-kpi-card">
              <div class="admin-kpi-val" style="color:#D97706;">{len(maybe_guests)} <span style="font-size:1.05rem;color:#64748B;">/ {len(pending)}</span></div>
              <div class="admin-kpi-label">🤔 Maybe ({len(maybe_guests)}) • ⏳ Pending ({len(pending)})</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    tab_logistics, tab_settings, tab_whatsapp = st.tabs(
        ["📋 Live Logistics & Excel Export", "⚙️ Wedding & Venue Settings", "💬 Guest List & 1-Click WhatsApp"]
    )

    # ---------------- TAB 1: LIVE LOGISTICS ----------------
    with tab_logistics:
        st.markdown("##### 📊 Real-Time Guest Logistics Table")

        if db["guests"]:
            f_col1, f_col2, f_col3 = st.columns([2, 1.5, 1.5])
            with f_col1:
                search_query = st.text_input("🔍 Search guest by name or phone:", placeholder="Type name or phone number...", key="logistics_search")
            with f_col2:
                status_filter = st.selectbox("Filter RSVP Status:", ["All Guests", "Confirmed Only (✅)", "Maybe / Tentative (🤔)", "Pending Only (⏳)", "Declined (❌)"], key="logistics_status_f")
            with f_col3:
                travel_filter = st.selectbox("Filter Travel Mode:", ["All Travel Modes", "✈️ Flight Only", "🚆 Train Only"], key="logistics_travel_f")

            rows = []
            for g in db["guests"]:
                is_att = g.get("attending")
                status_str = "✅ Confirmed" if is_att == "yes" else ("🤔 Maybe" if is_att == "maybe" else ("❌ Declined" if is_att == "no" else "⏳ Pending"))

                # Filter checks
                if search_query:
                    q = search_query.strip().lower()
                    if q not in g.get("full_name", "").lower() and q not in g.get("phone", ""):
                        continue
                if status_filter == "Confirmed Only (✅)" and is_att != "yes":
                    continue
                if status_filter == "Maybe / Tentative (🤔)" and is_att != "maybe":
                    continue
                if status_filter == "Pending Only (⏳)" and is_att is not None:
                    continue
                if status_filter == "Declined (❌)" and is_att != "no":
                    continue
                if travel_filter == "✈️ Flight Only" and not any(k in g.get("transit_hub", "") for k in ["Airport", "PAT", "GAY", "Flight"]):
                    continue
                if travel_filter == "🚆 Train Only" and not any(k in g.get("transit_hub", "") for k in ["Train", "Station", "Exp", "🚆"]):
                    continue

                rows.append(
                    {
                        "Guest Name": g.get("full_name", ""),
                        "Mobile": g.get("phone", ""),
                        "RSVP Status": status_str,
                        "Headcount": g.get("guest_count", 0) if is_att in ("yes", "maybe") else 0,
                        "Travel Mode & Details": g.get("transit_hub", ""),
                        "Arrival Date": g.get("arrival_date", ""),
                        "Arrival Time": g.get("arrival_time", ""),
                        "Special Requests / Travel Note": g.get("travel_mode_detail", ""),
                        "Wishes for Groom": g.get("groom_demand", ""),
                        "Submitted At": g.get("submitted_at", "Not yet responded"),
                    }
                )

            df = pd.DataFrame(rows)
            st.dataframe(
                df,
                use_container_width=True,
                column_config={
                    "Mobile": st.column_config.TextColumn("Mobile 📞"),
                    "RSVP Status": st.column_config.TextColumn("RSVP Status 📋"),
                    "Headcount": st.column_config.NumberColumn("Headcount 👥", format="%d"),
                    "Travel Mode & Details": st.column_config.TextColumn("Transit / Station ✈️🚆"),
                    "Arrival Date": st.column_config.TextColumn("Arrival Date 📅"),
                    "Arrival Time": st.column_config.TextColumn("Expected Time ⏰"),
                },
                hide_index=True,
            )

            csv_data = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Download Filtered Logistics as Excel/CSV (.csv)",
                data=csv_data,
                file_name=f"Rajgir_Wedding_Logistics_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                mime="text/csv",
                type="primary",
            )
        else:
            st.info("No guests added yet. Go to 'Guest List & 1-Click WhatsApp' to paste your guests.")

    # ---------------- TAB 2: WEDDING & VENUE SETTINGS ----------------
    with tab_settings:
        st.markdown("##### ⚙️ Customize Wedding Locations & Google Maps Links")
        st.caption("Change any detail below. Clicking 'Save Settings' updates the site and your live Google Maps button instantly!")

        with st.form("settings_form"):
            s1, s2 = st.columns(2)
            with s1:
                st.markdown("###### 💍 Wedding Overview & Couple Details")
                title_in = st.text_input("Wedding / Couple Title", value=db["settings"].get("couple_title", "Wedding Celebration"))
                sub_in = st.text_input("Subtitle", value=db["settings"].get("subtitle", "Shubh Vivah"))
                dates_in = st.text_input("Date Range", value=db["settings"].get("date_range", "1 December – 3 December, 2026"))
                city_in = st.text_input("City", value=db["settings"].get("city", "Rajgir, Bihar"))

            with s2:
                st.markdown("###### 🏨 Guest Hotel in Rajgir")
                hotel_n = st.text_input("Guest Hotel Name (Rajgir)", value=db["stay"].get("hotel_name", "Wedding Guest Hotel (Rajgir)"))
                hotel_a = st.text_input("Hotel Address / Area in Rajgir", value=db["stay"].get("hotel_address", "Rajgir, Bihar"))
                hotel_m = st.text_input(
                    "Hotel Google Maps Link",
                    value=db["stay"].get("hotel_maps_url", "https://maps.google.com/?q=Rajgir"),
                    help="Paste the Google Maps share link of the hotel in Rajgir",
                )

            st.markdown("---")
            b1, b2 = st.columns(2)
            with b1:
                st.markdown("###### 🏡 Day 1 Haldi & Sangeet Home (Bhagalpur)")
                bhag_n = st.text_input("Bhagalpur Venue / Home Name", value=db["stay"].get("bhagalpur_home_name", "Groom's Residence (Bhagalpur)"))
                bhag_a = st.text_input("Bhagalpur Home Address / Area", value=db["stay"].get("bhagalpur_home_address", "Bhagalpur, Bihar"))
                bhag_m = st.text_input(
                    "Bhagalpur Home Google Maps Link",
                    value=db["stay"].get("bhagalpur_home_maps_url", "https://maps.google.com/?q=Bhagalpur"),
                    help="Paste the Google Maps share link of the Groom's House in Bhagalpur",
                )

            with b2:
                st.markdown("###### 🚶 Wedding Lawn & Baraat Procession Note (Rajgir)")
                lawn_t = st.text_input("Lawn Section Heading", value=db["stay"].get("lawn_title", "Wedding Lawn (Rajgir)"))
                lawn_n = st.text_area(
                    "Walking Explanation Note",
                    value=db["stay"].get(
                        "lawn_note",
                        "The marriage ceremony is at the Wedding Lawn in Rajgir, which is just 1 km walking distance from the hotel. Everyone will gather at the hotel in Rajgir and we will walk together in the festive Baraat procession!",
                    ),
                    height=90,
                )

            save_settings_btn = st.form_submit_button("💾 Save All Settings", type="primary")
            if save_settings_btn:
                clean_map_link = sanitize_url(hotel_m)
                clean_bhag_link = sanitize_url(bhag_m)
                db["settings"].update({"couple_title": title_in, "subtitle": sub_in, "date_range": dates_in, "city": city_in})
                db["stay"].update(
                    {
                        "hotel_name": hotel_n,
                        "hotel_address": hotel_a,
                        "hotel_maps_url": clean_map_link,
                        "bhagalpur_home_name": bhag_n,
                        "bhagalpur_home_address": bhag_a,
                        "bhagalpur_home_maps_url": clean_bhag_link,
                        "lawn_title": lawn_t,
                        "lawn_note": lawn_n,
                    }
                )
                save_db(db)
                st.success("✅ Settings saved successfully! Changes are live.")
                st.rerun()

        # Live Google Maps Link Testers
        cur_map = sanitize_url(db["stay"].get("hotel_maps_url", ""))
        cur_bhag_map = sanitize_url(db["stay"].get("bhagalpur_home_maps_url", ""))
        t1, t2 = st.columns(2)
        with t1:
            if cur_map:
                st.markdown(
                    f"""
                    <div style="background:#F8FAFC; border:1px solid #E2E8F0; padding:12px 16px; border-radius:10px; margin-top:10px;">
                      <b>🏨 Test Hotel Map Link (Rajgir):</b><br>
                      <a href="{cur_map}" target="_blank" class="maps-btn" style="margin-top:6px;">📍 Open Hotel Map</a>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        with t2:
            if cur_bhag_map:
                st.markdown(
                    f"""
                    <div style="background:#F8FAFC; border:1px solid #E2E8F0; padding:12px 16px; border-radius:10px; margin-top:10px;">
                      <b>🏡 Test Bhagalpur Home Map Link:</b><br>
                      <a href="{cur_bhag_map}" target="_blank" class="maps-btn" style="margin-top:6px;">📍 Open Bhagalpur Map</a>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # ── Guest Relations Contacts (Admin Editable) ──────────────────────
        st.markdown("---")
        st.markdown("##### 📞 Guest Relations Contacts (Shown on Guest Portal)")
        st.caption("Add, edit, or remove contacts below. Changes are saved and shown to all guests immediately.")

        cur_contacts = db.get("contacts", [])
        # Ensure it's a fresh copy for editing
        if "contacts_edit" not in st.session_state or st.session_state.get("contacts_reset"):
            st.session_state.contacts_edit = [dict(c) for c in cur_contacts]
            st.session_state.contacts_reset = False

        # Render editable rows
        for ci, contact in enumerate(st.session_state.contacts_edit):
            cc1, cc2, cc3, cc4 = st.columns([2, 2.5, 2, 0.6])
            with cc1:
                st.session_state.contacts_edit[ci]["name"] = st.text_input(
                    "Name", value=contact.get("name", ""), key=f"ct_name_{ci}", label_visibility="collapsed",
                    placeholder="Contact Name"
                )
            with cc2:
                st.session_state.contacts_edit[ci]["role"] = st.text_input(
                    "Role", value=contact.get("role", ""), key=f"ct_role_{ci}", label_visibility="collapsed",
                    placeholder="Role e.g. Guest Relations"
                )
            with cc3:
                st.session_state.contacts_edit[ci]["phone"] = st.text_input(
                    "Phone", value=contact.get("phone", ""), key=f"ct_phone_{ci}", label_visibility="collapsed",
                    placeholder="+91XXXXXXXXXX"
                )
            with cc4:
                if st.button("🗑️", key=f"del_ct_{ci}", help="Remove this contact"):
                    st.session_state.contacts_edit.pop(ci)
                    st.rerun()

        col_add, col_save = st.columns([1, 2])
        with col_add:
            if st.button("➕ Add Contact"):
                st.session_state.contacts_edit.append({"name": "", "role": "", "phone": ""})
                st.rerun()
        with col_save:
            if st.button("💾 Save Contacts", type="primary"):
                db["contacts"] = [c for c in st.session_state.contacts_edit if c.get("name") or c.get("phone")]
                save_db(db)
                st.session_state.contacts_reset = True
                st.success("✅ Contacts updated and live on guest portal!")
                st.rerun()

    # ---------------- TAB 3: GUEST LIST & 1-CLICK WHATSAPP ----------------
    with tab_whatsapp:
        st.markdown("##### 👥 Add Friends & Dispatch Personalized WhatsApp Invites")

        with st.expander("➕ Bulk Paste Guest Names & Numbers (20–30 people)", expanded=(len(db["guests"]) == 0)):
            st.caption("Paste one contact per line in format: `Full Name, 10-digit Mobile`")
            sample_text = (
                "Rahul Sharma, 9876543210\n"
                "Aman Verma, 9812345678\n"
                "Rohit Gupta, 9988776655"
            )
            bulk_input = st.text_area("Contacts list:", height=130, placeholder=sample_text)
            if st.button("Add to Guest List", type="primary"):
                lines = bulk_input.splitlines()
                added_count = 0
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split(",") if p.strip()]
                    if len(parts) >= 2:
                        name_str = parts[0]
                        phone_str = clean_phone(parts[1])
                        if len(phone_str) >= 7 and not any(clean_phone(x.get("phone", "")) == phone_str for x in db["guests"]):
                            db["guests"].append(
                                {
                                    "id": f"g_{int(datetime.now().timestamp())}_{added_count}",
                                    "full_name": name_str,
                                    "first_name": extract_first_name(name_str),
                                    "phone": phone_str,
                                    "wa_sent": False,
                                    "attending": None,
                                    "guest_count": 1,
                                    "transit_hub": "",
                                    "arrival_date": "",
                                    "arrival_time": "",
                                    "pickup_coordination": "",
                                    "travel_mode_detail": "",
                                    "groom_demand": "",
                                    "submitted_at": "",
                                }
                            )
                            added_count += 1
                if added_count > 0:
                    save_db(db)
                    st.success(f"Added {added_count} new guests!")
                    st.rerun()

        # WhatsApp Message Preview & Template
        with st.expander("✏️ Customize WhatsApp Message Template"):
            st.caption("Placeholders available: `{first_name}` and `{invite_link}`")
            new_tmpl = st.text_area("Invitation Message:", value=db["settings"].get("whatsapp_template", DEFAULT_TEMPLATE), height=100)
            if st.button("Save Message Template"):
                db["settings"]["whatsapp_template"] = new_tmpl
                save_db(db)
                st.success("Template saved!")
                st.rerun()

        st.markdown("---")
        st.markdown("##### 📲 1-Click WhatsApp Invite Buttons")
        st.caption("Click any button below: it opens WhatsApp with the exact personalized message. You just hit Send!")

        if db["guests"]:
            for idx, g in enumerate(db["guests"]):
                wa_url = build_whatsapp_url(db, g)
                status_icon = "✅ Confirmed" if g.get("attending") == "yes" else ("🤔 Maybe" if g.get("attending") == "maybe" else ("❌ Declined" if g.get("attending") == "no" else "⏳ Pending"))
                col_name, col_phone, col_status, col_btn, col_del = st.columns([2.5, 1.8, 1.5, 2.5, 0.8])
                with col_name:
                    st.write(f"**{g.get('full_name')}**")
                with col_phone:
                    st.write(f"📞 {g.get('phone')}")
                with col_status:
                    st.write(status_icon)
                with col_btn:
                    st.markdown(
                        f'<a href="{wa_url}" target="_blank" class="wa-btn">📲 Send WhatsApp to {g.get("first_name")}</a>',
                        unsafe_allow_html=True,
                    )
                with col_del:
                    if st.button("🗑️", key=f"del_g_{idx}", help="Remove guest"):
                        db["guests"].pop(idx)
                        save_db(db)
                        st.rerun()
        else:
            st.info("No guests added yet. Paste names and numbers above.")
