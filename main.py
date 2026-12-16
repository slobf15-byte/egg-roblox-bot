import os
import json
import time
import re
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# =========================================================
# Eggslob Bot - rare eggs + community-reported event timers
# =========================================================

TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

if TOKEN.startswith(("https://", "http://", "t.me/")):
    raise RuntimeError("BOT_TOKEN must be the BotFather token, not a Telegram link")

TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"
HISTORY_URL = "https://stealegg.com/api/live-history.php?lang=en"
BASE_URL = "https://stealegg.com"

EGG_CHECK_INTERVAL = 60
COMMAND_POLL_TIMEOUT = 20
EVENT_CHECK_INTERVAL = 10

SUBSCRIBERS_FILE = "subscribers.json"
STATE_FILE = "egg_state.json"
EVENT_STATE_FILE = "event_state.json"

RARE_TYPES = {"secret", "eternal", "divine"}

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; EggslobBot/2.0)",
    "Accept": "application/json,text/html,*/*",
})

subscribers = set()
state = {}
event_state = {}
offset = 0


def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError, TypeError):
        return default


def save_json(filename, data):
    temp = filename + ".tmp"
    with open(temp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    os.replace(temp, filename)


def load_storage():
    global subscribers, state, event_state
    subscribers = set(str(x) for x in load_json(SUBSCRIBERS_FILE, []))
    state = load_json(STATE_FILE, {"seen": [], "initialized": False})
    event_state = load_json(EVENT_STATE_FILE, {"sent_slots": []})


def telegram_call(method, *, params=None, data=None, timeout=30):
    response = session.post(
        f"{TELEGRAM_API}/{method}",
        params=params,
        data=data,
        timeout=timeout,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {result}")
    return result.get("result")


def send_text(chat_id, message):
    try:
        telegram_call(
            "sendMessage",
            data={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=25,
        )
        return True
    except Exception as error:
        print("Telegram sendMessage error:", error)
        return False


def send_photo(chat_id, image_url, caption):
    if not image_url:
        return send_text(chat_id, caption)
    try:
        telegram_call(
            "sendPhoto",
            data={"chat_id": chat_id, "photo": image_url, "caption": caption},
            timeout=35,
        )
        return True
    except Exception as error:
        print("Telegram sendPhoto error:", error)
        return send_text(chat_id, caption)


def broadcast(message, image_url=None):
    for chat_id in list(subscribers):
        if image_url:
            send_photo(chat_id, image_url, message)
        else:
            send_text(chat_id, message)


def fetch_soup(url):
    response = session.get(url, timeout=25)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


# ------------------------- RARE EGGS -------------------------

def get_history():
    soup = fetch_soup(HISTORY_URL)
    records = []

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if len(cells) < 2:
                continue

            name = cells[0].get_text(" ", strip=True)
            spawned = cells[1].get_text(" ", strip=True)

            if not name or name.lower() in {"egg", "pet", "name"}:
                continue

            link = cells[0].find("a", href=True)
            pet_url = urljoin(BASE_URL, link["href"]) if link else None

            records.append({
                "name": name,
                "spawned": spawned,
                "url": pet_url,
            })

    print("History records found:", len(records))
    return records


def get_pet_details(pet):
    details = {
        "name": pet["name"],
        "rarity": "غير متوفرة",
        "value": "غير متوفر",
        "speed": "غير متوفرة بالمصدر",
        "image": None,
    }

    if not pet.get("url"):
        return details

    try:
        soup = fetch_soup(pet["url"])

        image_tag = soup.find("meta", property="og:image")
        if not image_tag:
            image_tag = soup.find("meta", attrs={"name": "twitter:image"})

        if image_tag and image_tag.get("content"):
            details["image"] = urljoin(pet["url"], image_tag["content"])

        page_text = soup.get_text(" ", strip=True)

        rarity_match = re.search(
            r"is a\s+(Secret|Eternal|Divine)\s+pet",
            page_text,
            re.IGNORECASE,
        )
        if rarity_match:
            details["rarity"] = rarity_match.group(1).title()

        income_match = re.search(
            r"Reported base income\s+(\$[\d.,]+\s*[KMBT]?/s)",
            page_text,
            re.IGNORECASE,
        )
        if income_match:
            details["value"] = income_match.group(1)

        speed_match = re.search(
            r"(?:Required\s+)?Speed\s*[:\-]?\s*([\d.,]+\s*[KMBT]?)",
            page_text,
            re.IGNORECASE,
        )
        if speed_match:
            details["speed"] = speed_match.group(1).strip()

    except requests.RequestException as error:
        print("Pet page error:", pet["name"], error)

    print("Pet details:", details["name"], details["rarity"], details["value"])
    return details


def make_pet_id(record):
    return f'{record["name"]}|{record["spawned"]}'


def make_egg_caption(pet, details):
    return (
        "🥚 ظهور حيوان نادر جديد!\n\n"
        f"🐾 الحيوان: {pet['name']}\n"
        f"💎 الندرة: {details['rarity']}\n"
        f"💰 القيمة: {details['value']}\n"
        f"⚡ السرعة المطلوبة: {details['speed']}\n"
        f"🕒 وقت الظهور: {pet['spawned']} UTC\n\n"
        "🌐 المصدر: STEAL EGG"
    )


def check_rare_eggs():
    global state

    try:
        records = get_history()
        if not records:
            print("No history records found")
            return

        current_ids = [make_pet_id(record) for record in records]
        seen = set(state.get("seen", []))

        if not state.get("initialized"):
            state["seen"] = current_ids[-1000:]
            state["initialized"] = True
            save_json(STATE_FILE, state)
            print("Initial history saved:", len(records))
            return

        new_records = [
            record for record in records
            if make_pet_id(record) not in seen
        ]

        for pet in reversed(new_records):
            details = get_pet_details(pet)

            if details["rarity"].lower() not in RARE_TYPES:
                print(
                    "Skipped non-rare or unknown pet:",
                    pet["name"],
                    details["rarity"],
                )
                continue

            broadcast(make_egg_caption(pet, details), details["image"])
            print("Rare spawn notification sent:", pet["name"])
            time.sleep(1)

        state["seen"] = list(seen.union(current_ids))[-1000:]
        save_json(STATE_FILE, state)
        print("New records:", len(new_records))

    except requests.RequestException as error:
        print("Website connection error:", error)
    except Exception as error:
        print("Rare egg check error:", error)


# ------------------------- EVENT TIMERS -------------------------

def utc_now():
    return datetime.now(timezone.utc)


def event_slots(now):
    minute = now.minute
    events = []

    if minute in (0, 30):
        events.append({
            "key": f"mine-{now:%Y%m%d-%H%M}",
            "title": "⛏️ نافذة منجم Christmas Mines / المصعد",
            "details": (
                "بدأت نافذة المنجم المتوقعة الآن.\n"
                "📍 Christmas Village – منجم Flint\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 التوقيت UTC"
            ),
        })

        events.append({
            "key": f"skyfall-{now:%Y%m%d-%H%M}",
            "title": "☄️ نافذة حدث Skyfall المتوقعة",
            "details": (
                "بدأ موعد Skyfall المتوقع.\n"
                "📍 Stormlands\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 التوقيت UTC"
            ),
        })

    if minute in (25, 55):
        events.append({
            "key": f"cosmic-{now:%Y%m%d-%H%M}",
            "title": "🌌 نافذة Cosmic Eclipse المتوقعة",
            "details": (
                "بدأ موعد Cosmic Eclipse المتوقع.\n"
                "📍 Alien Lagoon / منطقة الصيد Alien Planet\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 التوقيت UTC"
            ),
        })

    return events


def check_event_timers():
    global event_state

    now = utc_now()
    sent = set(event_state.get("sent_slots", []))

    for event in event_slots(now):
        if event["key"] in sent:
            continue

        message = (
            f'{event["title"]}\n\n'
            f'{event["details"]}\n\n'
            "⚠️ هذا تنبيه بموعد متوقع حسب تقارير المجتمع، "
            "وليس تأكيداً بأن الحدث بدأ في سيرفرك الحالي."
        )

        broadcast(message)
        sent.add(event["key"])
        print("Event timer alert sent:", event["key"])

    event_state["sent_slots"] = list(sent)[-500:]
    save_json(EVENT_STATE_FILE, event_state)


def events_help_text():
    return (
        "📅 جدول مواعيد الأحداث المتداولة في Steal an Egg\n\n"
        "⛏️ Christmas Mines / المصعد: عند :00 و :30 كل ساعة.\n"
        "☄️ Skyfall – Stormlands: عند :00 و :30 كل ساعة.\n"
        "🌌 Cosmic Eclipse – Alien Lagoon: عند :25 و :55 كل ساعة.\n\n"
        "⏱️ المدة المتداولة لبعض النوافذ: نحو 5 دقائق.\n"
        "🕒 الأوقات أعلاه بتوقيت UTC.\n\n"
        "⚠️ المواعيد من تقارير ومؤقتات مجتمعية وقد تتغير، "
        "ولا تثبت حدوث الحدث داخل سيرفرك.\n\n"
        "🐛 Gummy Worm Stampede: توقيته عشوائي حسب التقارير، "
        "ولا يوجد حالياً مصدر موثوق يسمح بتحديد موعده مسبقاً.\n"
        "🚪 فتح بوابة المنجم لأول مرة مهمة: 20 Gummy Worms "
        "لـ Pepper ثم Gobstopper Bomb إلى بوابة Flint."
    )


# ------------------------- TELEGRAM COMMANDS -------------------------

def handle_updates():
    global offset

    result = telegram_call(
        "getUpdates",
        params={"offset": offset, "timeout": COMMAND_POLL_TIMEOUT},
        timeout=COMMAND_POLL_TIMEOUT + 10,
    )

    for update in result or []:
        offset = update["update_id"] + 1

        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")

        if not chat_id:
            continue

        chat_id = str(chat_id)
        text = (message.get("text") or "").strip()
        command = text.split()[0].split("@")[0].lower() if text else ""

        if command == "/start":
            subscribers.add(chat_id)
            save_json(SUBSCRIBERS_FILE, sorted(subscribers))

            send_text(
                chat_id,
                "🥚 أهلاً بك في Eggslob Bot!\n\n"
                "تم تفعيل اشتراكك في تنبيهات البيوض النادرة وأحداث اللعبة.\n\n"
                "💎 Secret / Eternal / Divine\n"
                "⛏️ مواعيد نافذة المنجم والمصعد\n"
                "🌌 Cosmic Eclipse\n"
                "☄️ Skyfall\n\n"
                "استخدم /events لعرض جدول الأحداث.\n"
                "استخدم /status لمعرفة حالة البوت.\n"
                "استخدم /stop لإيقاف التنبيهات.",
            )

        elif command == "/stop":
            subscribers.discard(chat_id)
            save_json(SUBSCRIBERS_FILE, sorted(subscribers))
            send_text(
                chat_id,
                "تم إيقاف اشتراكك في التنبيهات. أرسل /start للعودة."
            )

        elif command == "/events":
            send_text(chat_id, events_help_text())

        elif command == "/status":
            send_text(
                chat_id,
                "🤖 Eggslob Bot\n\n"
                "✅ مراقبة البيوض النادرة: تعمل كل 60 ثانية.\n"
                "✅ مراقبة مواعيد الأحداث: تعمل كل 10 ثوانٍ.\n"
                f"👥 عدد المشتركين: {len(subscribers)}\n"
                "🕒 توقيت جدول الأحداث: UTC.",
            )

        else:
            send_text(
                chat_id,
                "الأوامر المتاحة:\n"
                "/start - الاشتراك\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"
                "/stop - إيقاف التنبيهات",
            )


# ------------------------- MAIN LOOP -------------------------

def main():
    load_storage()

    print("🥚 Eggslob bot started!")
    print("Rare egg history check interval:", EGG_CHECK_INTERVAL, "seconds")
    print("Event timer check interval:", EVENT_CHECK_INTERVAL, "seconds")
    print("Loaded subscribers:", len(subscribers))

    next_egg_check = 0
    next_event_check = 0

    while True:
        try:
            now = time.time()

            if now >= next_egg_check:
                check_rare_eggs()
                next_egg_check = time.time() + EGG_CHECK_INTERVAL

            if now >= next_event_check:
                check_event_timers()
                next_event_check = time.time() + EVENT_CHECK_INTERVAL

            handle_updates()

        except requests.RequestException as error:
            print("Connection error:", error)
            time.sleep(5)

        except Exception as error:
            print("Unexpected error:", error)
            time.sleep(5)


if __name__ == "__main__":
    main()
