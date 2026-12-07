import os
import re
import time
import hashlib
import requests
from playwright.sync_api import sync_playwright

URL = "https://www.goethe.de/ins/in/en/spr/prf/gzsd1.cfm?examId=5E5DCF8E82DAFFD7DCDD02C32A9D0B0E7AD48D7BBF91AFE10AFC0EF8D092C9FCD8C9BBC5D9147D47D4E8FD830ED64E80EFF38F9757D104C8F12CD21398D2CEED"
STATE_FILE = ".last_exam_url_hash"

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or "8688494134:AAEFObEX1p4syZwUBPVe-iG5GXkWDj311CA"
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") or "8295417969"


def send_telegram(message: str) -> None:
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            api_url,
            json={
                "chat_id": CHAT_ID,
                "text": message,
                "disable_web_page_preview": False,
            },
            timeout=25,
        )
        resp.raise_for_status()
        print("پیغام په بریالیتوب تلګرام ته ولیږل شو.")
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


def click_book_and_get_url(context, page) -> tuple[str, str]:
    page.goto(URL, wait_until="domcontentloaded")
    page.wait_for_timeout(5000)

    # که د کوکیز تڼۍ وي، بنده یې کړي
    for label in ["Accept", "Agree", "OK", "Zustimmen", "Allow all"]:
        cookie_btn = page.get_by_role("button", name=re.compile(label, re.I))
        if cookie_btn.count() > 0 and cookie_btn.first.is_visible():
            try:
                cookie_btn.first.click(timeout=3000)
                page.wait_for_timeout(1500)
                break
            except Exception:
                pass

    # د "BOOK" تڼۍ لټون (په عکس کې د BOOK متن په غټو تورو ښکاري)
    book_locator = page.locator("a, button, input[type='submit'], [role='button']").filter(
        has_text=re.compile(r"^\s*book(\s+now)?\s*$", re.I)
    )

    if book_locator.count() == 0:
        book_locator = page.locator("a, button, input[type='submit'], [role='button']").filter(
            has_text=re.compile(r"\b(book|register|anmeldung)\b", re.I)
        )

    total = book_locator.count()
    print(f"د BOOK تڼیو شمېر: {total}")

    for i in range(total):
        el = book_locator.nth(i)
        try:
            if not el.is_visible():
                continue

            btn_text = re.sub(r"\s+", " ", (el.inner_text() or el.get_attribute("value") or "")).strip()
            href = (el.get_attribute("href") or "").strip()
            before_url = page.url

            el.scroll_into_view_if_needed(timeout=5000)

            # که نوی ټب/پنجره خلاصوي
            try:
                with context.expect_page(timeout=8000) as new_page_info:
                    el.click(timeout=7000)
                new_page = new_page_info.value
                new_page.wait_for_load_state("domcontentloaded", timeout=20000)
                new_page.wait_for_timeout(2000)
                opened_url = new_page.url
                new_page.close()
                if opened_url:
                    return opened_url, btn_text or "BOOK"
            except Exception:
                pass

            # که په همدې پاڼه کې نوی لینک ته ځي
            try:
                page.wait_for_timeout(4000)
                page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass

            if page.url and page.url != before_url:
                return page.url, btn_text or "BOOK"

            if href.startswith("http"):
                return href, btn_text or "BOOK"

        except Exception as e:
            print(f"د تڼۍ {i} د کلیک تېروتنه: {e}")
            continue

    return "", ""


def main() -> None:
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        send_telegram("✅ د BOOK تڼۍ څارونکی سیسټم فعال شو! اوس به د کلیک وروسته خلاص شوی لینک درته راولیږي.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768},
        )
        page = context.new_page()
        page.set_default_timeout(45000)

        for attempt in range(6):
            try:
                print(f"هڅه {attempt + 1}...")
                opened_url, btn_label = click_book_and_get_url(context, page)

                if opened_url:
                    digest = hashlib.sha256(opened_url.encode("utf-8")).hexdigest()
                    if digest != load_last_hash():
                        msg = (
                            "🚨 GOETHE A1 BOOK BUTTON CLICKED!\n\n"
                            "Exam: Goethe-Zertifikat A1\n"
                            "Location: Kolkata\n"
                            f"Button: {btn_label}\n\n"
                            "OPENED BROWSER LINK:\n"
                            f"{opened_url}\n\n"
                            "ACTION REQUIRED:\n"
                            "په پورتني لینک کلیک وکړئ او خپل معلومات پکې ولیکئ."
                        )
                        send_telegram(msg)
                        save_last_hash(digest)
                    else:
                        print("دا لینک مخکې لیږل شوی دی.")
                    break
                else:
                    print("BOOK تڼۍ ونه موندل شوه یا کلیک یې نوی لینک نه دی خلاص کړی.")
            except Exception as e:
                print(f"تېروتنه: {e}")

            if attempt < 5:
                time.sleep(120)

        browser.close()


if __name__ == "__main__":
    main() 
