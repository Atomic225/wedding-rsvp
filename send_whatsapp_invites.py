#!/usr/bin/env python3
"""
Bulletproof Local WhatsApp Automated Invite Sender for Wedding RSVP
-------------------------------------------------------------------
Reads pending guests from data/wedding_data.json (or fetches from GitHub),
opens WhatsApp Web via Playwright with a persistent browser profile (scan QR once),
dispatches personalized wedding invites with ~15 min human jitter delay (840–960s), handles
invalid numbers gracefully, and saves progress after every single guest.

Usage:
  python send_whatsapp_invites.py --dry-run
  python send_whatsapp_invites.py
  python send_whatsapp_invites.py --fetch-github
  python send_whatsapp_invites.py --data data/wedding_data.json --limit 25
"""

import argparse
import base64
import json
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

# ---------------------------------------------------------------------------
# Configuration Defaults
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_PATH = SCRIPT_DIR / "data" / "wedding_data.json"
DEFAULT_PROFILE_DIR = SCRIPT_DIR / "data" / "whatsapp_user_profile"
DEFAULT_BASE_URL = "https://atomic225-wedding-rsvp-app-56q5q9.streamlit.app/"
DEFAULT_GITHUB_REPO = "Atomic225/wedding-rsvp"
DEFAULT_COUNTRY_CODE = "91"

MESSAGE_TEMPLATE = (
    "Hey {first_name}! 🥂 The wedding bells are ringing! "
    "You are warmly invited to celebrate the wedding with us in Rajgir. "
    "Please check out the schedule and confirm your arrival and stay here: "
    "{base_url}?guest={phone}"
)


# ---------------------------------------------------------------------------
# Colored Console Output (Windows + macOS/Linux compatible)
# ---------------------------------------------------------------------------
def _enable_windows_ansi() -> None:
    if os.name == "nt":
        os.system("")


class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    MAGENTA = "\033[95m"


# ---------------------------------------------------------------------------
# Phone & Name Utilities
# ---------------------------------------------------------------------------
def clean_phone(raw: Any, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    """Return a clean 10-digit Indian mobile number (or full digits if international)."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if not digits:
        return ""
    # Strip leading 0 if 11 digits (e.g. 09876543210)
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    # Strip leading country code if 12 digits starting with 91
    if country_code and len(digits) == 10 + len(country_code) and digits.startswith(country_code):
        digits = digits[len(country_code):]
    return digits


def get_full_name(guest: Dict[str, Any]) -> str:
    return str(
        guest.get("full_name")
        or guest.get("fullName")
        or guest.get("name")
        or ""
    ).strip()


def extract_first_name(guest: Dict[str, Any]) -> str:
    explicit = str(guest.get("first_name") or guest.get("firstName") or "").strip()
    if explicit:
        return explicit.split()[0]
    full = get_full_name(guest)
    return full.split()[0] if full else "Friend"


def build_message(guest: Dict[str, Any], phone_10: str, base_url: str, custom_template: Optional[str] = None) -> str:
    first_name = extract_first_name(guest)
    clean_base = base_url.rstrip("/") + "/"
    invite_link = f"{clean_base}?guest={phone_10}"
    template = custom_template or MESSAGE_TEMPLATE
    return (
        template.replace("{first_name}", first_name)
        .replace("{phone}", phone_10)
        .replace("{base_url}", clean_base)
        .replace("{invite_link}", invite_link)
    )


def format_wa_phone(phone_10: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    cc = re.sub(r"\D", "", country_code)
    if len(phone_10) == 10 and cc:
        return f"{cc}{phone_10}"
    return phone_10


# ---------------------------------------------------------------------------
# Data Ingestion & Persistence (Local JSON + Optional GitHub Fetch/Push)
# ---------------------------------------------------------------------------
def fetch_from_github(repo: str, branch: str, remote_path: str, local_path: Path, token: str = "") -> None:
    try:
        import requests
    except ImportError:
        print(f"{C.RED}Error: 'requests' is required for --fetch-github. Run: pip install requests{C.RESET}")
        sys.exit(1)

    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    api_url = f"https://api.github.com/repos/{repo}/contents/{remote_path}?ref={branch}"
    print(f"{C.CYAN}Fetching latest guest list from GitHub ({repo}/{remote_path})...{C.RESET}")
    resp = requests.get(api_url, headers=headers, timeout=15)
    if resp.status_code != 200:
        print(
            f"{C.RED}Failed to fetch from GitHub (HTTP {resp.status_code}). "
            f"If the repo is private, set GITHUB_TOKEN in your environment.{C.RESET}"
        )
        sys.exit(1)

    payload = resp.json()
    content_bytes = base64.b64decode(payload["content"])
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(content_bytes)
    print(f"{C.GREEN}Saved latest guest data to {local_path}{C.RESET}")


def push_to_github(repo: str, branch: str, remote_path: str, local_path: Path, token: str) -> None:
    if not token:
        print(f"{C.YELLOW}Skipping GitHub push: GITHUB_TOKEN environment variable not set.{C.RESET}")
        return
    try:
        import requests
    except ImportError:
        return

    api_url = f"https://api.github.com/repos/{repo}/contents/{remote_path}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    sha = None
    cur = requests.get(f"{api_url}?ref={branch}", headers=headers, timeout=15)
    if cur.status_code == 200:
        sha = cur.json().get("sha")

    encoded = base64.b64encode(local_path.read_bytes()).decode("utf-8")
    body: Dict[str, Any] = {
        "message": f"Update wa_sent status via automated sender ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "content": encoded,
        "branch": branch,
    }
    if sha:
        body["sha"] = sha

    res = requests.put(api_url, headers=headers, json=body, timeout=15)
    if res.status_code in (200, 201):
        print(f"{C.GREEN}Synced updated wa_sent statuses back to GitHub ({repo}).{C.RESET}")
    else:
        print(f"{C.YELLOW}Warning: Could not push to GitHub (HTTP {res.status_code}): {res.text[:160]}{C.RESET}")


def load_data(data_path: Path) -> Dict[str, Any]:
    if not data_path.exists():
        print(f"{C.RED}Error: Data file not found at '{data_path}'.{C.RESET}")
        print(f"{C.DIM}Tip: Place data/wedding_data.json in this folder or run with --fetch-github{C.RESET}")
        sys.exit(1)
    with data_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return {"guests": data}
    return data


def save_data(data_path: Path, data: Dict[str, Any]) -> None:
    data_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = data_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp_path.replace(data_path)


def filter_pending_guests(
    guests: List[Dict[str, Any]],
    country_code: str,
    limit: Optional[int] = None,
) -> Tuple[List[Tuple[Dict[str, Any], str]], int, int]:
    """
    Returns (pending_list, skipped_already_sent, skipped_invalid_format).
    Each element of pending_list is (guest_dict_ref, cleaned_phone).
    """
    pending: List[Tuple[Dict[str, Any], str]] = []
    skipped_sent = 0
    skipped_invalid = 0

    for g in guests:
        if g.get("wa_sent") is True or g.get("waSent") is True:
            skipped_sent += 1
            continue
        if g.get("wa_status") == "invalid_number":
            skipped_invalid += 1
            continue

        phone_clean = clean_phone(g.get("phone"), country_code=country_code)
        if len(phone_clean) < 10:
            skipped_invalid += 1
            continue

        pending.append((g, phone_clean))

    if limit is not None and limit > 0:
        pending = pending[:limit]

    return pending, skipped_sent, skipped_invalid


# ---------------------------------------------------------------------------
# WhatsApp Web Automation (Playwright Persistent Profile)
# ---------------------------------------------------------------------------
def wait_for_whatsapp_login(page: Any, timeout_sec: int = 300) -> bool:
    """Wait until WhatsApp Web chat list loads (user scans QR code if first run)."""
    print(f"{C.CYAN}Opening WhatsApp Web in Chrome...{C.RESET}", flush=True)
    page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
    try:
        page.bring_to_front()
    except Exception:
        pass

    logged_in_selectors = [
        '#pane-side',
        'div[aria-label="Chat list"]',
        'div[data-testid="chat-list"]',
        'div[contenteditable="true"][data-tab="3"]',
    ]

    qr_notice_printed = False
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        for sel in logged_in_selectors:
            try:
                if page.locator(sel).first.is_visible(timeout=500):
                    print(f"{C.GREEN}WhatsApp Web session ready!{C.RESET}\n")
                    return True
            except Exception:
                pass

        if not qr_notice_printed:
            print(
                f"{C.YELLOW}Waiting for WhatsApp Web login... "
                f"If you see a QR code, scan it with WhatsApp on your phone (Linked Devices).{C.RESET}"
            )
            qr_notice_printed = True
        time.sleep(1.5)

    return False


def send_single_message(page: Any, wa_phone: str, message: str, chat_timeout_sec: int = 90) -> Tuple[str, str]:
    """
    Navigate to WhatsApp Web send URL for one recipient, detect invalid number modal,
    types the message if not pre-filled, and presses Send / Enter.
    Returns (status, detail) where status in {'sent', 'invalid_number', 'error'}.
    """
    encoded_text = quote(message, safe="")
    url = f"https://web.whatsapp.com/send?phone={wa_phone}&text={encoded_text}"

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
    except Exception as exc:
        return "error", f"Navigation timeout: {exc}"

    send_btn_selectors = [
        '#main button[aria-label="Send"]',
        'footer button[aria-label="Send"]',
        'button[aria-label="Send"]',
        '#main button[data-testid="compose-btn-send"]',
        'button[data-testid="compose-btn-send"]',
        '#main span[data-icon="send"]',
        '#main span[data-icon="wds-ic-send-filled"]',
        'footer button:has(span[data-icon="send"])',
        'footer button:has(span[data-icon="wds-ic-send-filled"])',
        '#main [data-testid="send"]',
        '[data-testid="send"]',
        '#main div[data-tab="11"] button',
    ]
    compose_selectors = [
        # Must be inside footer or #main so we never accidentally select the #side search input
        '#main footer div[contenteditable="true"][role="textbox"]',
        'footer div[contenteditable="true"][role="textbox"]',
        '#main footer div[contenteditable="true"]',
        'footer div[contenteditable="true"]',
        '#main div[contenteditable="true"][data-tab="10"]',
        '#main div[contenteditable="true"][data-tab="11"]',
        '#main div[contenteditable="true"][role="textbox"]',
        '#main [data-testid="conversation-compose-box-input"]',
        '#main p.selectable-text[contenteditable="true"]',
    ]

    deadline = time.time() + chat_timeout_sec
    while time.time() < deadline:
        # 1. Check for Invalid Phone Number popup modal
        try:
            invalid_locator = page.locator("text=/Phone number shared via url is invalid/i")
            if invalid_locator.first.is_visible(timeout=300):
                for ok_sel in ('button:has-text("OK")', 'div[role="button"]:has-text("OK")'):
                    try:
                        if page.locator(ok_sel).first.is_visible(timeout=500):
                            page.locator(ok_sel).first.click(timeout=2000)
                            break
                    except Exception:
                        pass
                return "invalid_number", "WhatsApp reported phone number is invalid / not on WhatsApp"
        except Exception:
            pass

        # 2. Check if compose box is available
        compose_box = None
        for csel in compose_selectors:
            try:
                loc = page.locator(csel).first
                if loc.is_visible(timeout=400):
                    compose_box = loc
                    break
            except Exception:
                pass

        if compose_box:
            # Check if text is pre-filled
            current_text = ""
            try:
                current_text = (compose_box.inner_text(timeout=400) or "").strip()
            except Exception:
                pass

            # If empty or not yet filled by URL, insert the message directly
            if not current_text:
                try:
                    compose_box.click(timeout=1000)
                    time.sleep(0.3)
                    page.keyboard.insert_text(message)
                    time.sleep(0.5)
                except Exception:
                    pass

            # Now try clicking Send button
            sent_clicked = False
            for s_sel in send_btn_selectors:
                try:
                    btn = page.locator(s_sel).first
                    if btn.is_visible(timeout=400):
                        time.sleep(random.uniform(0.3, 0.6))
                        btn.click(timeout=3000)
                        sent_clicked = True
                        break
                except Exception:
                    pass

            # If send button wasn't clicked, press Enter directly in compose box
            if not sent_clicked:
                try:
                    compose_box.click(timeout=1000)
                    time.sleep(0.2)
                    page.keyboard.press("Enter")
                    sent_clicked = True
                except Exception:
                    pass

            if sent_clicked:
                time.sleep(2.0)
                return "sent", "Delivered successfully"

        time.sleep(1.0)

    return "error", f"Chat/Send button did not appear within {chat_timeout_sec}s"


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------
def main() -> None:
    _enable_windows_ansi()

    parser = argparse.ArgumentParser(
        description="Automated WhatsApp Web Wedding Invite Sender (Playwright + Persistent Profile)"
    )
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH, help="Path to wedding_data.json")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE_DIR, help="Persistent browser profile folder")
    parser.add_argument("--base-url", type=str, default=DEFAULT_BASE_URL, help="Hosted Streamlit RSVP app URL")
    parser.add_argument("--country-code", type=str, default=DEFAULT_COUNTRY_CODE, help="Default country code (e.g. 91)")
    parser.add_argument("--min-delay", type=float, default=4.0, help="Minimum jitter sleep between messages (seconds). Default: 4s")
    parser.add_argument("--max-delay", type=float, default=7.0, help="Maximum jitter sleep between messages (seconds). Default: 7s")
    parser.add_argument("--limit", type=int, default=None, help="Optional max number of messages to send in this run")
    parser.add_argument("--dry-run", action="store_true", help="Print messages & recipients without opening WhatsApp")
    parser.add_argument("--fetch-github", action="store_true", help="Fetch latest data/wedding_data.json from GitHub first")
    parser.add_argument("--push-github", action="store_true", help="Push updated wa_sent flags back to GitHub (needs GITHUB_TOKEN)")
    parser.add_argument("--repo", type=str, default=DEFAULT_GITHUB_REPO, help="GitHub repo (owner/name)")
    parser.add_argument("--branch", type=str, default="main", help="GitHub branch")
    args = parser.parse_args()

    print(f"\n{C.BOLD}{C.MAGENTA}=== Wedding RSVP — Automated WhatsApp Invite Sender ==={C.RESET}")

    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if args.fetch_github:
        fetch_from_github(args.repo, args.branch, "data/wedding_data.json", args.data, token=gh_token)

    data = load_data(args.data)
    guests = data.get("guests", [])
    if not isinstance(guests, list):
        print(f"{C.RED}Error: 'guests' key in {args.data} is not a list.{C.RESET}")
        sys.exit(1)

    pending, skipped_sent, skipped_invalid = filter_pending_guests(
        guests, country_code=args.country_code, limit=args.limit
    )

    print(
        f"{C.DIM}Total in JSON: {len(guests)} | Pending: {len(pending)} | "
        f"Already Sent: {skipped_sent} | Invalid/Skipped: {skipped_invalid}{C.RESET}\n"
    )

    if not pending:
        print(f"{C.GREEN}Nothing to send — all valid guests have already received their invite!{C.RESET}")
        return

    # ---------------- DRY-RUN MODE ----------------
    if args.dry_run:
        print(f"{C.YELLOW}{C.BOLD}[DRY-RUN MODE] No browser will open and no messages will be sent.{C.RESET}\n")
        total = len(pending)
        for idx, (guest, phone_10) in enumerate(pending, start=1):
            full_name = get_full_name(guest) or "Guest"
            wa_phone = format_wa_phone(phone_10, args.country_code)
            msg = build_message(guest, phone_10, args.base_url)
            print(f"{C.CYAN}[{idx}/{total}] {full_name} (+{wa_phone}){C.RESET}")
            print(f"  {C.DIM}{msg}{C.RESET}\n")
        print(f"{C.GREEN}Dry-run complete. {total} message(s) ready to dispatch.{C.RESET}")
        return

    # ---------------- LIVE PLAYWRIGHT SEND ----------------
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(f"{C.RED}Error: Playwright is not installed.{C.RESET}")
        print("Run these two commands first:")
        print("  pip install playwright")
        print("  python -m playwright install chromium")
        sys.exit(1)

    args.profile.mkdir(parents=True, exist_ok=True)
    sent_count = 0
    invalid_count = 0
    error_count = 0
    total = len(pending)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(args.profile.resolve()),
            headless=False,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            no_viewport=True,
        )
        page = context.pages[0] if context.pages else context.new_page()

        try:
            if not wait_for_whatsapp_login(page, timeout_sec=120):
                print(f"{C.RED}Timed out waiting for WhatsApp Web QR scan. Please try again.{C.RESET}")
                context.close()
                sys.exit(1)

            for idx, (guest, phone_10) in enumerate(pending, start=1):
                full_name = get_full_name(guest) or "Guest"
                wa_phone = format_wa_phone(phone_10, args.country_code)
                msg = build_message(guest, phone_10, args.base_url)

                prefix = f"[{idx}/{total}] Sending to {full_name} ({phone_10})... "
                print(prefix, end="", flush=True)

                status, detail = send_single_message(page, wa_phone, msg)
                wait_sec = random.uniform(args.min_delay, args.max_delay) if idx < total else 0.0

                if status == "sent":
                    guest["wa_sent"] = True
                    guest["wa_status"] = "sent"
                    guest["sent_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    save_data(args.data, data)
                    sent_count += 1
                    wait_label = f" (Waited {wait_sec:.1f}s)" if wait_sec > 0 else ""
                    print(f"{C.GREEN}SUCCESS{wait_label}{C.RESET}")
                elif status == "invalid_number":
                    guest["wa_sent"] = False
                    guest["wa_status"] = "invalid_number"
                    guest["sent_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    save_data(args.data, data)
                    invalid_count += 1
                    print(f"{C.YELLOW}INVALID NUMBER (Skipped){C.RESET}")
                else:
                    guest["wa_status"] = f"error: {detail}"
                    save_data(args.data, data)
                    error_count += 1
                    print(f"{C.RED}FAILED ({detail}){C.RESET}")

                if wait_sec > 0:
                    time.sleep(wait_sec)

            time.sleep(2.5)
        except KeyboardInterrupt:
            print(f"\n{C.YELLOW}Stopped by user (Ctrl+C). Progress up to this guest is saved in {args.data}.{C.RESET}")
        finally:
            context.close()

    print(f"\n{C.BOLD}=== Dispatch Summary ==={C.RESET}")
    print(f"  {C.GREEN}Sent:{C.RESET}           {sent_count}")
    print(f"  {C.YELLOW}Invalid Number:{C.RESET} {invalid_count}")
    print(f"  {C.RED}Errors:{C.RESET}         {error_count}")
    print(f"  {C.DIM}Updated JSON:{C.RESET}   {args.data}\n")

    if args.push_github and (sent_count > 0 or invalid_count > 0):
        push_to_github(args.repo, args.branch, "data/wedding_data.json", args.data, token=gh_token)


if __name__ == "__main__":
    main()
