import base64
import io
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
        padding: 2.2rem 1.6rem;
        text-align: center;
        color: #FFFFFF;
        margin-bottom: 1.5rem;
        box-shadow: 0 10px 25px rgba(92,17,32,0.15);
      }
      .hero-box h1 { color: #FFFFFF; margin-bottom: 0.35rem; font-family: Georgia, serif; font-size: 2.4rem; font-weight: 700; }
      .hero-sub { color: #FAE3A5; font-size: 0.95rem; letter-spacing: 0.12em; text-transform: uppercase; font-weight: 600; }
      .welcome-pill {
        display: inline-block;
        background: rgba(255,255,255,0.14);
        border: 1px solid rgba(250,227,165,0.5);
        border-radius: 14px;
        padding: 0.85rem 1.4rem;
        margin-top: 1rem;
        color: #FDF3D7;
        font-size: 1.25rem;
        font-style: italic;
        font-family: Georgia, serif;
      }
      .location-card {
        background: #FFFFFF;
        border: 1px solid #F1E5D1;
        border-top: 4px solid #7C1D30;
        border-radius: 16px;
        padding: 1.3rem 1.4rem;
        margin-bottom: 1rem;
        box-shadow: 0 4px 14px rgba(124,29,48,0.06);
      }
      .wa-btn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: #25D366;
        color: #FFFFFF !important;
        text-decoration: none !important;
        font-weight: 700;
        padding: 0.55rem 1.1rem;
        border-radius: 10px;
        font-size: 0.9rem;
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
        padding: 0.5rem 1rem;
        border-radius: 10px;
        font-size: 0.88rem;
        margin-top: 0.6rem;
      }
      .maps-btn:hover { background-color: #FCE7EB; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Default Schema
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
            "couple_title": "Wedding Celebration",
            "subtitle": "Shubh Vivah",
            "date_range": "1 December – 3 December, 2026",
            "city": "Noida / Delhi NCR",
            "countdown_iso": "2026-12-01T10:00:00",
            "base_url": "https://atomic225-wedding-rsvp-app-56q5q9.streamlit.app",
            "country_code": "91",
            "whatsapp_template": DEFAULT_TEMPLATE,
        },
        "stay": {
            "hotel_name": "Hotel Radiant Palace (Guest Stay)",
            "hotel_address": "Sector 62, Noida, Uttar Pradesh",
            "hotel_maps_url": "https://maps.google.com/?q=Noida+Sector+62",
            "venue_name": "The Royal Wedding Greens (Marriage Venue)",
            "venue_address": "Main Event Lawn, Sector 128, Noida",
            "venue_maps_url": "https://maps.google.com/?q=Noida+Sector+128",
        },
        "events": [
            {
                "id": "ev_1",
                "name": "Haldi & Sangeet Ceremony",
                "date": "1 December 2026",
                "time": "05:00 PM onwards",
                "dress_code": "Yellow / Festive Ethnic",
                "venue": "Hotel Radiant Banquet Hall",
                "maps_url": "https://maps.google.com/?q=Noida+Sector+62",
            },
            {
                "id": "ev_2",
                "name": "Wedding Ceremony & Reception",
                "date": "3 December 2026",
                "time": "07:00 PM onwards",
                "dress_code": "Traditional / Royal Indian",
                "venue": "The Royal Wedding Greens",
                "maps_url": "https://maps.google.com/?q=Noida+Sector+128",
            },
        ],
        "guests": [],
    }


# ---------------------------------------------------------------------------
# GitHub Persistence with Local JSON Fallback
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
    return "1234"


# ---------------------------------------------------------------------------
# Load Database (Always re-fetch to ensure multi-user freshness)
# ---------------------------------------------------------------------------
db = load_db()
st.session_state.db = db

params = st.query_params
guest_param = params.get("guest", "")
is_admin_route = params.get("admin", "") in ("1", "true", "yes")

# Top Navigation: Guest vs Host Admin
if guest_param and not is_admin_route:
    mode = "guest"
else:
    col_brand, col_nav = st.columns([3, 2])
    with col_brand:
        st.markdown(f"### ✦ {db['settings'].get('couple_title') or 'Wedding RSVP & Logistics'}")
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

    # Welcome Banner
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

    st.markdown(
        f"""
        <div class="hero-box">
          <div class="hero-sub">✦ {s.get('subtitle','Shubh Vivah')} ✦</div>
          <h1>{s.get('couple_title','Wedding Celebration')}</h1>
          <div style='color:#FAE3A5;margin-top:0.4rem;font-size:1.05rem;'>{s.get('date_range','1 – 3 December 2026')} • {s.get('city','Noida / Delhi NCR')}</div>
          {countdown_html}
          <div class="welcome-pill">{welcome_line}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Key Events Schedule
    st.subheader("📅 Wedding Events Schedule")
    ev_cols = st.columns(len(db["events"]) if db["events"] else 1)
    for idx, ev in enumerate(db["events"]):
        with ev_cols[idx]:
            map_btn = f'<a class="maps-btn" href="{ev.get("maps_url")}" target="_blank">📍 Venue on Google Maps</a>' if ev.get("maps_url") else ""
            st.markdown(
                f"""
                <div class="location-card">
                  <div style="font-size:0.75rem;text-transform:uppercase;color:#B87A19;font-weight:800;letter-spacing:0.05em;">{ev.get('date')}</div>
                  <div style="font-size:1.2rem;font-weight:700;color:#7C1D30;margin-top:2px;">{ev.get('name')}</div>
                  <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">⏰ <b>Time:</b> {ev.get('time','')}</div>
                  <div style="font-size:0.92rem;color:#44403C;">👔 <b>Dress Code:</b> {ev.get('dress_code','')}</div>
                  <div style="font-size:0.92rem;color:#44403C;margin-top:4px;">📍 <b>Location:</b> {ev.get('venue','')}</div>
                  {map_btn}
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Locations: Hotel (Where we stay) & Wedding Venue (Where marriage happens)
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("🏨 Hotel Stay & 🎪 Marriage Venue")
    loc1, loc2 = st.columns(2)
    with loc1:
        hotel_map = f'<a class="maps-btn" href="{stay.get("hotel_maps_url")}" target="_blank">📍 Hotel on Google Maps</a>' if stay.get("hotel_maps_url") else ""
        st.markdown(
            f"""
            <div class="location-card" style="border-top-color:#B87A19;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#B87A19;font-weight:800;">WHERE WE ARE STAYING</div>
              <div style="font-size:1.2rem;font-weight:700;color:#7C1D30;margin-top:2px;">🏨 {stay.get('hotel_name') or 'Guest Hotel'}</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">{stay.get('hotel_address','')}</div>
              {hotel_map}
            </div>
            """,
            unsafe_allow_html=True,
        )
    with loc2:
        venue_map = f'<a class="maps-btn" href="{stay.get("venue_maps_url")}" target="_blank">📍 Wedding Venue on Google Maps</a>' if stay.get("venue_maps_url") else ""
        st.markdown(
            f"""
            <div class="location-card" style="border-top-color:#7C1D30;">
              <div style="font-size:0.75rem;text-transform:uppercase;color:#7C1D30;font-weight:800;">WHERE THE MARRIAGE HAPPENS</div>
              <div style="font-size:1.2rem;font-weight:700;color:#7C1D30;margin-top:2px;">🎪 {stay.get('venue_name') or 'Wedding Lawn / Venue'}</div>
              <div style="font-size:0.92rem;color:#44403C;margin-top:6px;">{stay.get('venue_address','')}</div>
              {venue_map}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ----------------- QUICK RSVP FORM -----------------
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader("✍️ Quick RSVP & Arrival Confirmation")

    with st.form("guest_rsvp_form"):
        r1, r2 = st.columns(2)
        with r1:
            g_name = st.text_input(
                "Your Full Name *",
                value=matched_guest.get("full_name", "") if matched_guest else "",
                placeholder="e.g. Rahul Sharma",
            )
        with r2:
            g_phone = st.text_input(
                "WhatsApp / Mobile Number *",
                value=matched_guest.get("phone", "") if matched_guest else "",
                placeholder="e.g. 9876543210",
            )

        att_default = 0 if (not matched_guest or matched_guest.get("attending") != "no") else 1
        attending_choice = st.radio(
            "Will you be joining us? *",
            ["Yes, count me in! 🎉", "Sorry, cannot make it 🤍"],
            index=att_default,
            horizontal=True,
        )

        st.markdown("---")
        st.markdown("##### 🗓️ Arrival Details & Stay Destination")

        c_date, c_time = st.columns([1.5, 1])
        with c_date:
            date_options = [
                "30 November (Early Arrival)",
                "1 December (Haldi & Sangeet Day)",
                "2 December (Day Before Wedding)",
                "3 December (Wedding Day)",
                "Other / Day Visit",
            ]
            saved_date = matched_guest.get("arrival_date", "") if matched_guest else ""
            default_date_idx = 1
            for i, opt in enumerate(date_options):
                if saved_date and (saved_date in opt or opt.startswith(saved_date)):
                    default_date_idx = i
                    break

            arrival_date_sel = st.selectbox("Arrival Date *", date_options, index=default_date_idx)

        with c_time:
            # Native clock time picker
            default_t = time(12, 0)
            if matched_guest and matched_guest.get("arrival_time"):
                try:
                    default_t = datetime.strptime(matched_guest.get("arrival_time"), "%I:%M %p").time()
                except Exception:
                    pass
            arrival_time_val = st.time_input("Expected Arrival Time ⏰", value=default_t)

        st.markdown("<br>", unsafe_allow_html=True)

        c_dest, c_count = st.columns([1.5, 1])
        with c_dest:
            destination_options = [
                "🏨 Directly to the Hotel (Staying with us)",
                "🎪 Directly to the Wedding Venue (For the event)",
            ]
            dest_saved = matched_guest.get("destination", "") if matched_guest else ""
            dest_idx = 1 if "Venue" in dest_saved else 0
            destination_sel = st.radio("Where are you coming first? *", destination_options, index=dest_idx)

            if "Hotel" in destination_sel:
                rooms_needed = st.number_input(
                    "Hotel Rooms Needed",
                    min_value=0,
                    max_value=5,
                    value=int(matched_guest.get("rooms_needed") or 1) if matched_guest else 1,
                    help="Set to 1 or 2 if you need a room booked at the hotel.",
                )
            else:
                rooms_needed = 0

        with c_count:
            guest_count = st.number_input(
                "Total People Arriving (Including you)",
                min_value=1,
                max_value=10,
                value=int(matched_guest.get("guest_count") or 1) if matched_guest else 1,
            )

        travel_note = st.text_input(
            "Any travel note or arrival mode? (Optional)",
            value=matched_guest.get("travel_note", "") if matched_guest else "",
            placeholder="e.g. Coming by car / Shatabdi Express / Need hotel parking",
        )

        submitted = st.form_submit_button("Submit My RSVP", type="primary", use_container_width=True)

        if submitted:
            cleaned_p = clean_phone(g_phone)
            if not g_name.strip() or len(cleaned_p) < 7:
                st.error("Please provide both your name and a valid 10-digit mobile number.")
            else:
                is_yes = attending_choice.startswith("Yes")
                time_str = arrival_time_val.strftime("%I:%M %p") if arrival_time_val else "12:00 PM"

                # Find existing guest by phone or create new one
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

                # Update the guest record
                target_guest.update(
                    {
                        "full_name": g_name.strip(),
                        "first_name": extract_first_name(g_name.strip()),
                        "phone": cleaned_p,
                        "attending": "yes" if is_yes else "no",
                        "guest_count": int(guest_count) if is_yes else 0,
                        "arrival_date": arrival_date_sel if is_yes else "",
                        "arrival_time": time_str if is_yes else "",
                        "destination": "Hotel" if ("Hotel" in destination_sel and is_yes) else ("Wedding Venue" if is_yes else ""),
                        "rooms_needed": int(rooms_needed) if (is_yes and "Hotel" in destination_sel) else 0,
                        "travel_note": travel_note.strip() if is_yes else "",
                        "submitted_at": datetime.now().strftime("%d %b, %I:%M %p"),
                    }
                )

                save_db(db)
                st.success(f"🎉 Thank you, {target_guest['first_name']}! Your RSVP has been confirmed and saved.")
                if is_yes:
                    st.balloons()
                    st.info(
                        f"📍 Destination noted: **{target_guest['destination']}** on **{target_guest['arrival_date']}** at **{target_guest['arrival_time']}**."
                    )


# ===========================================================================
# 2. HOST ADMIN DASHBOARD (/admin)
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
                st.error("Incorrect PIN. (Default is 1234)")
        st.caption("Default PIN is `1234`.")
        st.stop()

    # KPI Top Metrics Bar
    confirmed = [g for g in db["guests"] if g.get("attending") == "yes"]
    declined = [g for g in db["guests"] if g.get("attending") == "no"]
    pending = [g for g in db["guests"] if not g.get("attending")]
    total_headcount = sum(int(g.get("guest_count") or 1) for g in confirmed)
    hotel_rooms = sum(int(g.get("rooms_needed") or 1) for g in confirmed if g.get("destination") == "Hotel")
    venue_arrivals = sum(1 for g in confirmed if g.get("destination") == "Wedding Venue")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Confirmed Headcount", f"{total_headcount} Guests", f"{len(confirmed)} RSVPs")
    k2.metric("Hotel Rooms Needed", hotel_rooms, "Staying at Hotel")
    k3.metric("Direct Venue Arrivals", venue_arrivals, "Marriage Venue")
    k4.metric("Pending Responses", len(pending), f"{len(db['guests'])} Total in List")

    tab_logistics, tab_whatsapp, tab_settings = st.tabs(
        ["📋 Live Logistics & Excel Export", "💬 Guest List & 1-Click WhatsApp", "⚙️ Wedding & Venue Settings"]
    )

    # ---------------- TAB 1: LIVE LOGISTICS & EXCEL EXPORT ----------------
    with tab_logistics:
        st.markdown("##### 📊 Real-Time Guest Logistics Table")

        if db["guests"]:
            rows = []
            for g in db["guests"]:
                status_str = "✅ Confirmed" if g.get("attending") == "yes" else ("❌ Cannot Come" if g.get("attending") == "no" else "⏳ Pending")
                rows.append(
                    {
                        "Name": g.get("full_name", ""),
                        "Phone": g.get("phone", ""),
                        "RSVP Status": status_str,
                        "Headcount": g.get("guest_count", 0) if g.get("attending") == "yes" else 0,
                        "Arrival Date": g.get("arrival_date", ""),
                        "Arrival Time": g.get("arrival_time", ""),
                        "Destination": g.get("destination", ""),
                        "Rooms Needed": g.get("rooms_needed", 0),
                        "Travel Note": g.get("travel_note", ""),
                        "Response Time": g.get("submitted_at", "Not yet responded"),
                    }
                )
            df = pd.DataFrame(rows)
            st.dataframe(df, use_container_width=True)

            # 1-Click Excel / CSV Download
            csv_data = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Download All Guest Logistics as Excel/CSV",
                data=csv_data,
                file_name=f"Wedding_Guest_Logistics_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                mime="text/csv",
                type="primary",
            )
        else:
            st.info("No guests added yet. Go to the 'Guest List & 1-Click WhatsApp' tab to paste your guest list.")

    # ---------------- TAB 2: GUEST LIST & 1-CLICK WHATSAPP ----------------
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
                                    "arrival_date": "",
                                    "arrival_time": "",
                                    "destination": "",
                                    "rooms_needed": 0,
                                    "travel_note": "",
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
                status_icon = "✅ Confirmed" if g.get("attending") == "yes" else ("❌ Declined" if g.get("attending") == "no" else "⏳ Pending")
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

    # ---------------- TAB 3: WEDDING & VENUE SETTINGS ----------------
    with tab_settings:
        st.markdown("##### ⚙️ Wedding Details & Locations")
        with st.form("settings_form"):
            s1, s2 = st.columns(2)
            with s1:
                title_in = st.text_input("Couple Title", value=db["settings"].get("couple_title", "Wedding Celebration"))
                sub_in = st.text_input("Subtitle", value=db["settings"].get("subtitle", "Shubh Vivah"))
                dates_in = st.text_input("Date Range", value=db["settings"].get("date_range", "1 December – 3 December, 2026"))
                city_in = st.text_input("City", value=db["settings"].get("city", "Noida / Delhi NCR"))
            with s2:
                hotel_n = st.text_input("Hotel Name (Where we stay)", value=db["stay"].get("hotel_name", ""))
                hotel_a = st.text_input("Hotel Address", value=db["stay"].get("hotel_address", ""))
                hotel_m = st.text_input("Hotel Google Maps Link", value=db["stay"].get("hotel_maps_url", ""))
                venue_n = st.text_input("Wedding Venue Name (Where marriage happens)", value=db["stay"].get("venue_name", ""))
                venue_a = st.text_input("Wedding Venue Address", value=db["stay"].get("venue_address", ""))
                venue_m = st.text_input("Wedding Venue Google Maps Link", value=db["stay"].get("venue_maps_url", ""))

            save_settings_btn = st.form_submit_button("Save Wedding Settings", type="primary")
            if save_settings_btn:
                db["settings"].update({"couple_title": title_in, "subtitle": sub_in, "date_range": dates_in, "city": city_in})
                db["stay"].update(
                    {
                        "hotel_name": hotel_n,
                        "hotel_address": hotel_a,
                        "hotel_maps_url": hotel_m,
                        "venue_name": venue_n,
                        "venue_address": venue_a,
                        "venue_maps_url": venue_m,
                    }
                )
                save_db(db)
                st.success("Wedding settings updated!")
                st.rerun()
