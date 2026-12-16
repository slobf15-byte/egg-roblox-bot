
import os
import json
import time
import re
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# =====================================================
# EGGSLOB BOT - RARE EGGS + GAME EVENT TIMERS
# =====================================================

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or ""
).strip()

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

if TOKEN.startswith(("https://", "http://", "t.me/")):
    raise RuntimeError("Invalid Telegram Bot Token")

TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"

BASE_URL = "https://stealegg.com"
HISTORY_URL = f"{BASE_URL}/api/live-history.php?lang=en"
LIVE_URL = f"{BASE_URL}/en/live/"

EGG_CHECK_INTERVAL = 60
EVENT_CHECK_INTERVAL = 10
COMMAND_POLL_TIMEOUT = 20

SUBSCRIBERS_FILE = "subscribers.json"
STATE_FILE = "egg_state.json"
EVENT_STATE_FILE = "event_state.json"

RARE_TYPES = {"secret", "eternal", "divine"}

session = requests.Session()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    ),
    "Accept": "application/json,text/html,*/*",
    "Referer": LIVE_URL,
})

subscribers = set()
state = {"seen": [], "initialized": False}
event_state = {"sent_slots": []}
offset = 0


# =====================================================
# STORAGE
# =====================================================

def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return default


def save_json(filename, data):
    temp = filename + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    os.replace(temp, filename)


def load_storage():
    global subscribers, state, event_state

    subscribers = set(
        str(x) for x in load_json(SUBSCRIBERS_FILE, [])
    )

    state = load_json(
        STATE_FILE,
        {"seen": [], "initialized": False}
    )

    event_state = load_json(
        EVENT_STATE_FILE,
        {"sent_slots": []}
    )

    if not isinstance(state, dict):
        state = {"seen": [], "initialized": False}

    if not isinstance(event_state, dict):
        event_state = {"sent_slots": []}


# =====================================================
# TELEGRAM
# =====================================================

def telegram_call(method, params=None, data=None, timeout=30):
    response = session.post(
        f"{TELEGRAM_API}/{method}",
        params=params,
        data=data,
        timeout=timeout
    )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram {method} error: {result}"
        )

    return result.get("result")


def send_text(chat_id, message):
    try:
        telegram_call(
            "sendMessage",
            data={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True
            },
            timeout=25
        )
        return True

    except Exception as error:
        print("Telegram message error:", error)
        return False


def send_photo(chat_id, image_url, caption):
    if not image_url:
        return send_text(chat_id, caption)

    try:
        telegram_call(
            "sendPhoto",
            data={
                "chat_id": chat_id,
                "photo": image_url,
                "caption": caption
            },
            timeout=35
        )
        return True

    except Exception as error:
        print("Telegram photo error:", error)
        return send_text(chat_id, caption)


def broadcast(message, image_url=None):
    if not subscribers:
        print("No subscribers to notify")
        return True

    success = True

    for chat_id in list(subscribers):
        if image_url:
            sent = send_photo(chat_id, image_url, message)
        else:
            sent = send_text(chat_id, message)

        if not sent:
            success = False

        time.sleep(0.1)

    return success


# =====================================================
# WEBSITE REQUESTS
# =====================================================

def fetch_response(url):
    response = session.get(url, timeout=30)
    response.raise_for_status()

    if not response.text.strip():
        raise ValueError("Website returned an empty response")

    return response


def fetch_soup(url):
    response = fetch_response(url)
    return BeautifulSoup(response.text, "html.parser")


def clean_text(value):
    if value is None:
        return ""

    if isinstance(value, (dict, list)):
        return ""

    return str(value).strip()


def normalize_key(value):
    return re.sub(
        r"[^a-z0-9]",
        "",
        str(value).lower()
    )


# =====================================================
# HISTORY DATA PARSER
# =====================================================

def get_field(record, possible_names):
    if not isinstance(record, dict):
        return None

    normalized = {
        normalize_key(key): value
        for key, value in record.items()
    }

    for name in possible_names:
        value = normalized.get(normalize_key(name))

        if value not in (None, ""):
            return value

    return None


def normalize_record(record):
    if not isinstance(record, dict):
        return None

    name = get_field(
        record,
        ["name", "pet", "pet_name", "animal", "title"]
    )

    spawned = get_field(
        record,
        [
            "spawned", "time", "timestamp", "created_at",
            "seen_at", "date", "reported_at"
        ]
    )

    rarity = get_field(
        record,
        ["rarity", "tier", "type", "egg_rarity"]
    )

    image = get_field(
        record,
        [
            "image", "image_url", "img", "thumbnail",
            "photo", "pet_image", "icon"
        ]
    )

    url = get_field(
        record,
        ["url", "link", "pet_url", "page_url"]
    )

    value = get_field(
        record,
        ["value", "income", "base_income", "reported_base_income"]
    )

    speed = get_field(
        record,
        ["speed", "required_speed", "min_speed"]
    )

    if isinstance(name, dict):
        name = (
            name.get("name")
            or name.get("title")
        )

    if not name:
        return None

    name = clean_text(name)

    if not spawned:
        spawned = get_field(
            record,
            ["id", "spawn_id", "uuid"]
        )

    if not spawned:
        return None

    return {
        "name": name,
        "spawned": clean_text(spawned),
        "rarity": clean_text(rarity),
        "image": clean_text(image),
        "url": clean_text(url),
        "value": clean_text(value),
        "speed": clean_text(speed)
    }


def extract_json_records(data):
    found = []

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                record = normalize_record(item)

                if record:
                    found.append(record)
                else:
                    found.extend(extract_json_records(item))

    elif isinstance(data, dict):
        record = normalize_record(data)

        if record:
            found.append(record)
        else:
            for value in data.values():
                if isinstance(value, (list, dict)):
                    found.extend(extract_json_records(value))

    return found


def parse_html_history(html):
    soup = BeautifulSoup(html, "html.parser")
    records = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")

        headers = []

        for cell in rows[0].find_all(["th", "td"]) if rows else []:
            headers.append(normalize_key(
                cell.get_text(" ", strip=True)
            ))

        for row in rows[1:]:
            cells = row.find_all(["td", "th"])

            if not cells:
                continue

            values = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            if headers and len(headers) == len(values):
                raw = dict(zip(headers, values))
                link = cells[0].find("a", href=True)

                if link:
                    raw["url"] = link["href"]

                image = row.find("img", src=True)

                if image:
                    raw["image"] = image["src"]

                record = normalize_record(raw)

                if record:
                    records.append(record)

    return records


def get_history():
    print("Checking rare egg history...")

    response = fetch_response(HISTORY_URL)

    records = []

    # Try JSON first
    try:
        data = response.json()
        records = extract_json_records(data)

        print("History JSON response received")

    except (ValueError, json.JSONDecodeError):
        print("History response is not JSON")

    # HTML fallback
    if not records:
        records = parse_html_history(response.text)

    # Try live page if API has no usable records
    if not records:
        print("Trying live page fallback...")

        live_response = fetch_response(LIVE_URL)

        records = parse_html_history(
            live_response.text
        )

        # Read JSON embedded inside page scripts
        live_soup = BeautifulSoup(
            live_response.text,
            "html.parser"
        )

        for script in live_soup.find_all("script"):
            content = script.string or script.get_text()

            if not content:
                continue

            content = content.strip()

            if not content.startswith(("{", "[")):
                continue

            try:
                data = json.loads(content)
                records.extend(extract_json_records(data))
            except (ValueError, TypeError):
                continue

    # Remove duplicates
    unique = {}
    for record in records:
        record_id = make_pet_id(record)
        unique[record_id] = record

    records = list(unique.values())

    print("History records found:", len(records))

    if not records:
        print(
            "WARNING: No history records. "
            "Source may be unavailable or format changed."
        )

    return records


# =====================================================
# PET DETAILS AND IMAGES
# =====================================================

def absolute_url(url, base=BASE_URL):
    if not url:
        return None

    url = str(url).strip()

    if url.startswith("//"):
        return "https:" + url

    if url.startswith(("http://", "https://")):
        return url

    return urljoin(base + "/", url)


def get_pet_details(pet):
    details = {
        "name": pet["name"],
        "rarity": pet.get("rarity") or "غير متوفرة",
        "value": pet.get("value") or "غير متوفر",
        "speed": pet.get("speed") or "غير متوفرة بالمصدر",
        "image": absolute_url(pet.get("image")),
    }

    pet_url = absolute_url(pet.get("url"))

    if not pet_url:
        return details

    try:
        soup = fetch_soup(pet_url)

        # Original website image
        image_tag = (
            soup.find("meta", property="og:image")
            or soup.find("meta", attrs={
                "name": "twitter:image"
            })
        )

        if image_tag and image_tag.get("content"):
            details["image"] = absolute_url(
                image_tag["content"],
                pet_url
            )

        page_text = soup.get_text(" ", strip=True)

        # Rarity
        rarity_match = re.search(
            r"\b(Secret|Eternal|Divine)\b",
            page_text,
            re.IGNORECASE
        )

        if rarity_match:
            details["rarity"] = rarity_match.group(1).title()

        # Income
        income_match = re.search(
            r"(?:Reported\s+base\s+income|Base\s+income|Income)"
            r"\s*[:\-]?\s*(\$[\d.,]+\s*[KMBT]?/s)",
            page_text,
            re.IGNORECASE
        )

        if income_match:
            details["value"] = income_match.group(1)

        # Required speed
        speed_match = re.search(
            r"(?:Required\s+)?Speed\s*[:\-]?\s*"
            r"([\d.,]+\s*[KMBT]?)",
            page_text,
            re.IGNORECASE
        )

        if speed_match:
            details["speed"] = speed_match.group(1).strip()

    except requests.RequestException as error:
        print("Pet page error:", pet["name"], error)

    print(
        "Pet details:",
        details["name"],
        details["rarity"],
        details["value"]
    )

    return details


def make_pet_id(record):
    return (
        str(record["name"]).strip()
        + "|"
        + str(record["spawned"]).strip()
    )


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


# =====================================================
# RARE EGG MONITOR
# =====================================================

def check_rare_eggs():
    global state

    try:
        records = get_history()

        if not records:
            print("History unavailable. Will retry later.")
            return

        seen = set(state.get("seen", []))

        if not state.get("initialized"):
            state["seen"] = [
                make_pet_id(record)
                for record in records
            ][-1000:]

            state["initialized"] = True
            save_json(STATE_FILE, state)

            print(
                "Initial history saved:",
                len(records)
            )
            return

        new_records = [
            record
            for record in records
            if make_pet_id(record) not in seen
        ]

        print("New history records:", len(new_records))

        processed = set(seen)

        for pet in reversed(new_records):
            pet_id = make_pet_id(pet)

            details = get_pet_details(pet)

            rarity = details["rarity"].lower().strip()

            if rarity not in RARE_TYPES:
                print(
                    "Not confirmed rare:",
                    pet["name"],
                    details["rarity"]
                )

                # Unknown rarity remains eligible for retry
                if rarity not in ("غير متوفرة", ""):
                    processed.add(pet_id)

                continue

            caption = make_egg_caption(pet, details)

            sent = broadcast(
                caption,
                details["image"]
            )

            if sent:
                processed.add(pet_id)

                print(
                    "RARE ALERT SENT:",
                    pet["name"],
                    rarity
                )
            else:
                print(
                    "Notification failed; "
                    "will retry:",
                    pet["name"]
                )

            time.sleep(1)

        state["seen"] = list(processed)[-1000:]
        save_json(STATE_FILE, state)

    except requests.RequestException as error:
        print("History connection error:", error)

    except Exception as error:
        print("Rare egg monitor error:", error)


# =====================================================
# GAME EVENT TIMERS
# =====================================================

def utc_now():
    return datetime.now(timezone.utc)


def event_slots(now):
    events = []

    minute = now.minute

    if minute in (0, 30):

        events.append({
            "key": f"mine-{now:%Y%m%d-%H%M}",
            "title": "⛏️ Christmas Mines / المصعد",
            "details": (
                "بدأت نافذة المنجم المتوقعة الآن.\n"
                "📍 Christmas Village – Flint Mine\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 UTC"
            )
        })

        events.append({
            "key": f"skyfall-{now:%Y%m%d-%H%M}",
            "title": "☄️ Skyfall",
            "details": (
                "بدأ موعد Skyfall المتوقع.\n"
                "📍 Stormlands\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 UTC"
            )
        })

    if minute in (25, 55):

        events.append({
            "key": f"cosmic-{now:%Y%m%d-%H%M}",
            "title": "🌌 Cosmic Eclipse",
            "details": (
                "بدأ موعد Cosmic Eclipse المتوقع.\n"
                "📍 Alien Lagoon / Alien Planet\n"
                "⏱️ المدة المتداولة: نحو 5 دقائق\n"
                "🕒 UTC"
            )
        })

    return events


def check_event_timers():
    global event_state

    now = utc_now()

    sent = set(
        event_state.get("sent_slots", [])
    )

    for event in event_slots(now):

        if event["key"] in sent:
            continue

        message = (
            f'{event["title"]}\n\n'
            f'{event["details"]}\n\n'
            "⚠️ موعد متوقع حسب تقارير المجتمع، "
            "وليس تأكيداً لبدء الحدث في سيرفرك."
        )

        success = broadcast(message)

        if success:
            sent.add(event["key"])

            print(
                "Event alert sent:",
                event["key"]
            )

    event_state["sent_slots"] = list(sent)[-500:]

    save_json(EVENT_STATE_FILE, event_state)


def events_help_text():
    return (
        "📅 جدول الأحداث المتداولة في Steal an Egg\n\n"
        "⛏️ Christmas Mines / المصعد: :00 و :30.\n"
        "☄️ Skyfall – Stormlands: :00 و :30.\n"
        "🌌 Cosmic Eclipse: :25 و :55.\n\n"
        "⏱️ بعض النوافذ تستمر نحو 5 دقائق.\n"
        "🕒 جميع المواعيد بتوقيت UTC.\n\n"
        "⚠️ هذه مواعيد متوقعة وليست تأكيداً "
        "لحدوث الحدث في سيرفرك.\n\n"
        "🐛 Gummy Worm Stampede: توقيته عشوائي "
        "ولا يوجد موعد ثابت موثوق.\n\n"
        "🚪 بوابة المنجم:\n"
        "20 Gummy Worms لـ Pepper ثم "
        "Gobstopper Bomb إلى بوابة Flint."
    )


# =====================================================
# TELEGRAM COMMANDS
# =====================================================

def handle_updates():
    global offset

    result = telegram_call(
        "getUpdates",
        params={
            "offset": offset,
            "timeout": COMMAND_POLL_TIMEOUT
        },
        timeout=COMMAND_POLL_TIMEOUT + 10
    )

    for update in result or []:

        offset = update["update_id"] + 1

        message = update.get("message") or {}

        chat = message.get("chat") or {}
        chat_id = chat.get("id")

        if not chat_id:
            continue

        chat_id = str(chat_id)

        message_text = (
            message.get("text") or ""
        ).strip()

        command = (
            message_text.split()[0].split("@")[0].lower()
            if message_text
            else ""
        )

        if command == "/start":

            subscribers.add(chat_id)

            save_json(
                SUBSCRIBERS_FILE,
                sorted(subscribers)
            )

            send_text(
                chat_id,
                "🥚 أهلاً بك في Eggslob Bot!\n\n"
                "تم تفعيل اشتراكك في التنبيهات.\n\n"
                "💎 Secret / Eternal / Divine\n"
                "⛏️ Christmas Mines\n"
                "☄️ Skyfall\n"
                "🌌 Cosmic Eclipse\n\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"
                "/stop - إيقاف التنبيهات"
            )

        elif command == "/stop":

            subscribers.discard(chat_id)

            save_json(
                SUBSCRIBERS_FILE,
                sorted(subscribers)
            )

            send_text(
                chat_id,
                "تم إيقاف اشتراكك.\n"
                "أرسل /start للعودة."
            )

        elif command == "/events":

            send_text(
                chat_id,
                events_help_text()
            )

        elif command == "/status":

            send_text(
                chat_id,
                "🤖 Eggslob Bot\n\n"
                "🥚 مراقبة البيوض: كل 60 ثانية.\n"
                "⛏️ مراقبة الأحداث: كل 10 ثوانٍ.\n"
                f"👥 المشتركين: {len(subscribers)}\n"
                f"📊 السجلات المحفوظة: "
                f"{len(state.get('seen', []))}\n"
                "🕒 توقيت الأحداث: UTC."
            )

        else:

            send_text(
                chat_id,
                "الأوامر المتاحة:\n\n"
                "/start - الاشتراك\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"
                "/stop - إيقاف التنبيهات"
            )


# =====================================================
# MAIN LOOP
# =====================================================

def main():

    load_storage()

    print("===================================")
    print("🥚 EGGSLOB BOT STARTED")
    print("===================================")

    print(
        "Rare egg check:",
        EGG_CHECK_INTERVAL,
        "seconds"
    )

    print(
        "Event check:",
        EVENT_CHECK_INTERVAL,
        "seconds"
    )

    print(
        "Subscribers:",
        len(subscribers)
    )

    next_egg_check = 0
    next_event_check = 0

    while True:

        try:

            now = time.time()

            if now >= next_egg_check:

                check_rare_eggs()

                next_egg_check = (
                    time.time() + EGG_CHECK_INTERVAL
                )

            if now >= next_event_check:

                check_event_timers()

                next_event_check = (
                    time.time() + EVENT_CHECK_INTERVAL
                )

            handle_updates()

        except requests.RequestException as error:

            print("Connection error:", error)
            time.sleep(5)

        except Exception as error:

            print("Unexpected error:", error)
            time.sleep(5)


if __name__ == "__main__":
    main()
