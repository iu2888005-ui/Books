import os
import re
import requests
from playwright.sync_api import sync_playwright

URL = "https://www.goethe.de/ins/in/en/sta/kol/prf/gzsd1.cfm"
STATE_FILE = ".last_kolkata_url"

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or "8688494134:AAEFObEX1p4syZwUBPVe-iG5GXkWDj311CA"
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") or "8295417969"

BUTTON_WORDS = [
    "book",
    "book now",
    "register",
    "registration",
    "anmeldung",
    "anmelden",
    "apply",
    "select",
    "available",
]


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


def load_last_url() -> str:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def save_last_url(opened_url: str) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write(opened_url)


def find_and_click_a1_button(context, page) -> tuple[str, str]:
    """
    په پاڼه کې د A1 اړوند Book / Register / Anmeldung تڼۍ یا لینک پیدا کوي،
    کلیک پرې کوي، او د خلاص شوي براوزر لینک راوړي.
    """
    locators = page.locator("a, button, input[type='submit'], input[type='button'], [role='button']")
    total = locators.count()
    print(f"په پاڼه کې ټولې تعاملي تڼۍ/لینکونه: {total}")

    for i in range(total):
        el = locators.nth(i)
        try:
            if not el.is_visible():
                continue

            raw_text = (
                el.inner_text()
                or el.get_attribute("value")
                or el.get_attribute("aria-label")
                or el.get_attribute("title")
                or ""
            )
            text = re.sub(r"\s+", " ", raw_text).strip()
            href = (el.get_attribute("href") or "").strip()

            low_text = text.lower()
            low_href = href.lower()

            # د ژبې کورسونو اړوند لینکونه مه اخله
            if "course" in low_text or "kurs" in low_text or "/kurse/" in low_href or "/spr/" in low_href and "prf" not in low_href:
                continue

            matches_word = any(w in low_text for w in BUTTON_WORDS)
            matches_href = any(k in low_href for k in ["anmeldung", "book", "register", "my.goethe.de", "shop"])

            if not (matches_word or matches_href):
                continue

            print(f"نوماند تڼۍ وموندل شوه -> متن: '{text}' | href: '{href}'")

            # هڅه کوو چې تڼۍ کلیک کړو او وګورو چې کوم نوی لینک خلاصېږي
            before_url = page.url

            # که نوی ټب/پنجره خلاصېږي
            try:
                with context.expect_page(timeout=8000) as popup_info:
                    el.scroll_into_view_if_needed(timeout=5000)
                    el.click(timeout=7000)
                popup_page = popup_info.value
                popup_page.wait_for_load_state("domcontentloaded", timeout=20000)
                popup_page.wait_for_timeout(2000)
                opened_url = popup_page.url
                popup_page.close()
                if opened_url:
                    return opened_url, text or href or "Booking Button"
            except Exception:
                pass

            # که په همدې پاڼه کې نوی URL ته ځي
            try:
                page.wait_for_timeout(3500)
                page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass

            after_url = page.url
            if after_url and after_url != before_url:
                return after_url, text or href or "Booking Button"

            # که کلیک URL بدل نه کړ خو مستقیم بهرنی href موجود و
            if href.startswith("http"):
                return href, text or href or "Booking Button"

        except Exception as e:
            print(f"د عنصر {i} د کتنې پر مهال تېروتنه: {e}")
            continue

    return "", ""


def main() -> None:
    print("د کلکتې (Kolkata) Goethe A1 پاڼې څارنه پیل شوه...")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768},
        )
        page = context.new_page()
        page.set_default_timeout(45000)

        try:
            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(5000)

            # که د کوکیز (Cookies) تڼۍ راغلې وي، هڅه کوو بنده یې کړو
            for cookie_btn_text in ["Accept", "Agree", "OK", "Zustimmen", "Allow all"]:
                btn = page.get_by_role("button", name=re.compile(cookie_btn_text, re.I))
                if btn.count() > 0 and btn.first.is_visible():
                    try:
                        btn.first.click(timeout=3000)
                        page.wait_for_timeout(1500)
                        break
                    except Exception:
                        pass

            opened_url, button_label = find_and_click_a1_button(context, page)

            if not opened_url:
                print("په کلکته کې د A1 لپاره کومه فعاله Book/Register تڼۍ یا نوی لینک ونه موندل شو.")
                browser.close()
                return

            print(f"خلاص شوی لینک وموندل شو: {opened_url}")

            msg = (
                "🚨 KOLKATA GOETHE A1 BOOKING LINK!\n\n"
                "Exam: Goethe-Zertifikat A1\n"
                "City: Kolkata (India)\n"
                f"Clicked Button: {button_label}\n\n"
                "OPENED BROWSER LINK:\n"
                f"{opened_url}\n\n"
                "ACTION REQUIRED:\n"
                "په پورتني لینک کلیک وکړئ او خپل معلومات پکې ولیکئ."
            )

            send_telegram(msg)
            save_last_url(opened_url)

        except Exception as e:
            print(f"اصلي تېروتنه: {e}")
        finally:
            browser.close()


if __name__ == "__main__":
    main() 
