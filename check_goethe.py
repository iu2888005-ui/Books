import os
import re
import time
import hashlib
import requests
from playwright.sync_api import sync_playwright

# د ټیسټ لپاره د هند (کلکتې) لینک
URL = "https://www.goethe.de/ins/in/en/sta/kol/prf/gzsd1.cfm"
CITIES = ["Kolkata", "Calcutta"]
KEYWORDS = ["book now", "book", "register", "anmeldung", "available", "registration open"]
STATE_FILE = ".last_alert_hash"

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or "8688494134:AAEFObEX1p4syZwUBPVe-iG5GXkWDj311CA"
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") or "8295417969"


def send_telegram(message: str) -> None:
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            api_url,
            json={"chat_id": CHAT_ID, "text": message, "disable_web_page_preview": False},
            timeout=20,
        )
        resp.raise_for_status()
        print("پیغام تلګرام ته ولیږل شو.")
    except Exception as e:
        print(f"تلګرام ته د لیږلو تېروتنه: {e}")


def load_last_hash() -> str:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def save_last_hash(digest: str) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write(digest)


def click_and_get_form_url(context, page) -> tuple[str, str]:
    candidates = page.locator("a, button, input[type='submit'], [role='button']")
    count = candidates.count()

    for i in range(count):
        el = candidates.nth(i)
        try:
            if not el.is_visible():
                continue
            text = (el.inner_text() or el.get_attribute("value") or el.get_attribute("aria-label") or "").strip()
            href = (el.get_attribute("href") or "").strip()
            low_text = text.lower()
            low_href = href.lower()

            if "course" in low_text or "kurs" in low_text or "course" in low_href:
                continue

            is_booking_btn = any(kw in low_text for kw in KEYWORDS) or any(
                k in low_href for k in ["anmeldung", "book", "register", "my.goethe.de"]
            )
            if not is_booking_btn:
                continue

            if href.startswith("http") and ("my.goethe.de" in low_href or "anmeldung" in low_href or "book" in low_href):
                return href, text or "Book Button"

            before_url = page.url
            try:
                with context.expect_page(timeout=8000) as new_page_info:
                    el.click(timeout=5000)
                new_page = new_page_info.value
                new_page.wait_for_load_state("domcontentloaded", timeout=15000)
                final_url = new_page.url
                new_page.close()
                if final_url and final_url != before_url:
                    return final_url, text or "Book Button"
            except Exception:
                page.wait_for_timeout(4000)
                if page.url != before_url:
                    return page.url, text or "Book Button"

            if href.startswith("http"):
                return href, text or "Book Button"

        except Exception:
            continue

    return "", ""


def check_once(context, page) -> bool:
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(4000)

    body_text = page.inner_text("body")
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]

    matched_cities = []
    matched_signals = []

    for city in CITIES:
        city_lines = [ln for ln in lines if re.search(rf"\b{re.escape(city)}\b", ln, re.I)]
        relevant_lines = [
            ln for ln in city_lines
            if "course" not in ln.lower() and "kurs" not in ln.lower()
        ]
        if relevant_lines:
            matched_cities.append(city)
            for ln in relevant_lines:
                low = ln.lower()
                if any(kw in low for kw in KEYWORDS):
                    matched_signals.append(f"{city}: {ln}")

    direct_form_url, btn_label = click_and_get_form_url(context, page)

    if not matched_signals and not direct_form_url:
        print("تر اوسه د A1 نوم لیکنې فعاله تڼۍ یا نښه ونه موندل شوه.")
        return False

    final_link = direct_form_url if direct_form_url else URL
    cities_str = ", ".join(sorted(set(matched_cities))) if matched_cities else "Kolkata"
    details_str = " | ".join(sorted(set(matched_signals))[:4]) if matched_signals else f"Clicked: {btn_label}"

    # د ټیسټ پر مهال د hash چک غیرفعال کړی ترڅو هر ځل ټیسټ پیغام درکړي
    alert_message = (
        "🧪 TEST ALERT - GOETHE A1 BOOKING OPENED!\n\n"
        "Exam: Goethe-Zertifikat A1\n"
        f"City: {cities_str}\n"
        f"Details: {details_str}\n"
        "Registration Status: OPEN\n\n"
        "DIRECT REGISTRATION FORM LINK:\n"
        f"{final_link}\n\n"
        "ACTION REQUIRED:\n"
        "دا د کلکتې ټیسټ دی؛ لینک وګورئ چې سمه فورمه یې خلاصه کړې که نه."
    )

    send_telegram(alert_message)
    return True


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        page.set_default_timeout(45000)

        try:
            check_once(context, page)
        except Exception as e:
            print(f"تېروتنه: {e}")

        browser.close()


if __name__ == "__main__":
    main() 
