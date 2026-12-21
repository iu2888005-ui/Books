
import re
import sys
import traceback
from pathlib import Path

import requests
from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)

# ==================================
# TELEGRAM SETTINGS
# ==================================

BOT_TOKEN = "9185011915:AAF1BTU_LPuYu9zeEEUwlOQ_K57EM69A4Lw"
CHAT_ID = "8295417969"

# ==================================
# GOETHE KOLKATA A1
# ==================================

TARGET_URL = (
    "https://www.goethe.de/ins/in/en/spr/prf/gzsd1.cfm"
    "?examId=5E5DCF8E82DAFFD7DCDD02C32A9D0B0E7AD48D7BBF91AFE10AFC0EF8D092C9FCD8C9BBC5D9147D47D4E8FD830ED64E80EFF38F9757D104C8F12CD21398D2CEED"
)

ARTIFACT_DIR = Path("artifacts")
ARTIFACT_DIR.mkdir(exist_ok=True)


# ==================================
# TELEGRAM
# ==================================

def send_telegram(text, url=None):

    api = (
        f"https://api.telegram.org/bot"
        f"{BOT_TOKEN}/sendMessage"
    )

    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "disable_web_page_preview": True
    }

    if url:
        payload["reply_markup"] = {
            "inline_keyboard": [[
                {
                    "text": "CONTINUE",
                    "url": url
                }
            ]]
        }

    response = requests.post(
        api,
        json=payload,
        timeout=30
    )

    print("Telegram status:", response.status_code)
    response.raise_for_status()


def send_photo(path, caption):

    if not path.exists():
        return

    api = (
        f"https://api.telegram.org/bot"
        f"{BOT_TOKEN}/sendPhoto"
    )

    with path.open("rb") as photo:
        response = requests.post(
            api,
            data={
                "chat_id": CHAT_ID,
                "caption": caption
            },
            files={"photo": photo},
            timeout=30
        )

    response.raise_for_status()


# ==================================
# BOOK BUTTON
# ==================================

def find_book_button(page):

    selectors = [
        "a",
        "button",
        "[role='button']"
    ]

    for selector in selectors:

        elements = page.locator(selector)

        for i in range(elements.count()):

            item = elements.nth(i)

            try:

                if not item.is_visible():
                    continue

                text = item.inner_text().strip()

                if re.fullmatch(
                    r"BOOK",
                    text,
                    re.IGNORECASE
                ):
                    return item

            except Exception:
                continue

    return None


# ==================================
# MAIN AUTOMATION
# ==================================

def main():

    if "PASTE_YOUR_NEW_TOKEN" in BOT_TOKEN:
        print("Please enter your new Telegram token.")
        sys.exit(1)

    send_telegram(
        "Goethe Kolkata A1 Bot started.\n"
        "Opening exam page..."
    )

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage"
            ]
        )

        context = browser.new_context(
            viewport={
                "width": 1440,
                "height": 900
            },
            locale="en-IN"
        )

        page = context.new_page()

        try:

            print("Opening Goethe exam page...")

            page.goto(
                TARGET_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(5000)

            initial = ARTIFACT_DIR / "initial.png"

            page.screenshot(
                path=str(initial),
                full_page=True
            )

            print("Searching BOOK button...")

            book = find_book_button(page)

            if book is None:

                send_telegram(
                    "BOOK button was not found.\n"
                    "Please check the exam page.",
                    page.url
                )

                send_photo(
                    initial,
                    "Goethe exam page screenshot"
                )

                return

            print("BOOK found. Clicking...")

            old_url = page.url

            old_pages = list(context.pages)

            book.click(timeout=20000)

            # Wait for popup or URL navigation
            for _ in range(15):

                page.wait_for_timeout(1000)

                new_pages = [
                    x for x in context.pages
                    if x not in old_pages
                ]

                if new_pages:
                    page = new_pages[-1]
                    break

                if page.url != old_url:
                    break

            try:
                page.wait_for_load_state(
                    "domcontentloaded",
                    timeout=15000
                )
            except Exception:
                pass

            page.wait_for_timeout(3000)

            final_url = page.url

            print("Final URL:", final_url)

            screenshot = ARTIFACT_DIR / "after_book.png"

            page.screenshot(
                path=str(screenshot),
                full_page=True
            )

            if final_url != old_url:

                send_telegram(
                    "Goethe Kolkata A1 BOOK clicked.\n"
                    "Next page URL:",
                    final_url
                )

                send_photo(
                    screenshot,
                    "Booking page screenshot"
                )

            else:

                send_telegram(
                    "BOOK was clicked, but no new URL was detected.\n"
                    "Please inspect the screenshot.",
                    final_url
                )

                send_photo(
                    screenshot,
                    "After BOOK click"
                )

        except Exception:

            error = traceback.format_exc()

            print(error)

            send_telegram(
                "Goethe Bot Error:\n" + error[:3000]
            )

        finally:

            browser.close()


if __name__ == "__main__":
    main() 
