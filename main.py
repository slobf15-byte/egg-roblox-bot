import os
import json
import time
import re
import requests

from bs4 import BeautifulSoup
from urllib.parse import urljoin

# =========================
# SETTINGS
# =========================

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"

HISTORY_URL = "https://stealegg.com/api/live-history.php?lang=en"
BASE_URL = "https://stealegg.com"

CHECK_INTERVAL = 60

SUBSCRIBERS_FILE = "subscribers.json"
STATE_FILE = "egg_state.json"

RARE_TYPES = ("secret", "eternal", "divine")

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; EggslobBot/1.0)"
})

# Telegram updates offset
offset = 0

# =========================
# STORAGE
# =========================

def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(filename, data):
    temp = filename + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    os.replace(temp, filename)


subscribers = set(load_json(SUBSCRIBERS_FILE, []))

state = load_json(STATE_FILE, {
    "seen": [],
    "initialized": False
})

# =========================
# TELEGRAM
# =========================

def send_text(chat_id, text):
    try:
        response = session.post(
            TELEGRAM_API + "/sendMessage",
            data={
                "chat_id": chat_id,
                "text": text
            },
            timeout=20
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            raise RuntimeError(str(result))

        return True

    except (requests.RequestException, ValueError, RuntimeError) as error:
        print("Telegram message error:", error)
        return False


def send_photo(chat_id, image_url, caption):
    try:
        response = session.post(
            TELEGRAM_API + "/sendPhoto",
            data={
                "chat_id": chat_id,
                "photo": image_url,
                "caption": caption
            },
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            raise RuntimeError(str(result))

        return True

    except (requests.RequestException, ValueError, RuntimeError) as error:
        print("Photo error:", error)
        return False


def broadcast(image_url, caption):
    for chat_id in list(subscribers):
        if image_url:
            success = send_photo(chat_id, image_url, caption)

            if not success:
                send_text(chat_id, caption)
        else:
            send_text(chat_id, caption)


# =========================
# WEBSITE
# =========================

def fetch_page(url):
    response = session.get(url, timeout=25)
    response.raise_for_status()

    print("Website status:", response.status_code)
    print("Website type:", response.headers.get("content-type"))

    return BeautifulSoup(response.text, "html.parser")


def get_history():
    soup = fetch_page(HISTORY_URL)

    records = []

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])

            if len(cells) < 2:
                continue

            name = cells[0].get_text(" ", strip=True)
            spawned = cells[1].get_text(" ", strip=True)

            if not name or name.lower() == "egg":
                continue

            link = cells[0].find("a", href=True)

            pet_url = None

            if link:
                pet_url = urljoin(BASE_URL, link["href"])

            records.append({
                "name": name,
                "spawned": spawned,
                "url": pet_url
            })

    print("History records found:", len(records))

    return records


# =========================
# PET INFORMATION
# =========================

def get_pet_details(pet):

    details = {
        "name": pet["name"],
        "rarity": "غير متوفرة",
        "value": "غير متوفر",
        "speed": "غير متوفرة بالمصدر",
        "image": None
    }

    if not pet.get("url"):
        return details

    try:
        soup = fetch_page(pet["url"])

        # Pet image
        image_tag = soup.find(
            "meta",
            property="og:image"
        )

        if not image_tag:
            image_tag = soup.find(
                "meta",
                attrs={"name": "twitter:image"}
            )

        if image_tag and image_tag.get("content"):
            details["image"] = urljoin(
                pet["url"],
                image_tag["content"]
            )

        page_text = soup.get_text(" ", strip=True)

        # Rarity
        rarity_match = re.search(
            r"is a\s+(Secret|Eternal|Divine)\s+pet",
            page_text,
            re.IGNORECASE
        )

        if rarity_match:
            details["rarity"] = rarity_match.group(1).title()

        # Base income
        income_match = re.search(
            r"Reported base income\s+(\$[\d.,]+\s*[KMBT]?/s)",
            page_text,
            re.IGNORECASE
        )

        if income_match:
            details["value"] = income_match.group(1)

        print(
            "Pet details:",
            details["name"],
            details["rarity"],
            details["value"]
        )

    except requests.RequestException as error:
        print("Pet page error:", error)

    return details


# =========================
# MESSAGE FORMAT
# =========================

def make_caption(pet, details):

    return (
        "🥚 ظهور حيوان نادر جديد!\n\n"
        f"🐾 الحيوان: {pet['name']}\n"
        f"💎 ندرة البيضة: {details['rarity']}\n"
        f"💰 قيمة الحيوان (الدخل الأساسي): {details['value']}\n"
        f"⚡ السرعة المطلوبة: {details['speed']}\n"
        f"🕒 وقت الظهور: {pet['spawned']} UTC\n\n"
        "🌐 المصدر: STEAL EGG"
    )


# =========================
# SPAWN CHECK
# =========================

def make_id(record):
    return record["name"] + "|" + record["spawned"]


def check_spawns():

    try:
        records = get_history()

        if not records:
            print("No history records found")
            return

        current_ids = [make_id(r) for r in records]

        seen = set(state.get("seen", []))

        # First run: save existing records
        if not state.get("initialized"):

            state["seen"] = current_ids[-1000:]
            state["initialized"] = True

            save_json(STATE_FILE, state)

            print("Initial history saved:", len(records))

            return

        new_records = [
            r for r in records
            if make_id(r) not in seen
        ]

        # Process older records first
        for pet in reversed(new_records):

            details = get_pet_details(pet)

            # Only Secret, Eternal and Divine
            if details["rarity"].lower() not in RARE_TYPES:

                print(
                    "Skipped non-rare or unknown pet:",
                    pet["name"],
                    details["rarity"]
                )

                continue

            caption = make_caption(pet, details)

            broadcast(
                details["image"],
                caption
            )

            print(
                "Spawn notification processed:",
                pet["name"]
            )

            time.sleep(1)

        # Save processed records
        state["seen"] = list(
            seen.union(current_ids)
        )[-1000:]

        save_json(STATE_FILE, state)

        print("New records:", len(new_records))

    except requests.RequestException as error:
        print("Website connection error:", error)

    except Exception as error:
        print("Spawn check error:", error)


# =========================
# TELEGRAM COMMANDS
# =========================

def handle_updates():
    global offset

    response = session.get(
        TELEGRAM_API + "/getUpdates",
        params={
            "offset": offset,
            "timeout": 20
        },
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    if not data.get("ok"):
        print("Telegram updates error:", data)
        return

    for update in data.get("result", []):

        offset = update["update_id"] + 1

        message = update.get("message", {})
        chat = message.get("chat", {})
        chat_id = chat.get("id")

        if not chat_id:
            continue

        message_text = message.get("text", "").strip()

        if message_text == "/start":

            subscribers.add(chat_id)

            save_json(
                SUBSCRIBERS_FILE,
                list(subscribers)
            )

            send_text(
                chat_id,
                "🥚 أهلاً بك في Eggslob Bot!\n\n"
                "تم تفعيل اشتراكك في تنبيهات البيوض النادرة.\n"
                "سيصلك تنبيه عند ظهور Secret أو Eternal أو Divine."
            )

        elif message_text == "/stop":

            subscribers.discard(chat_id)

            save_json(
                SUBSCRIBERS_FILE,
                list(subscribers)
            )

            send_text(
                chat_id,
                "تم إيقاف اشتراكك في التنبيهات."
            )

        else:

            send_text(
                chat_id,
                "استخدم /start للاشتراك.\n"
                "استخدم /stop لإيقاف التنبيهات."
            )


# =========================
# MAIN
# =========================

print("🥚 Eggslob bot started!")
print("Checking rare egg history every 60 seconds")

next_check = 0

while True:

    try:

        if time.time() >= next_check:

            check_spawns()

            next_check = time.time() + CHECK_INTERVAL

        handle_updates()

    except requests.RequestException as error:

        print("Connection error:", error)
        time.sleep(5)

    except Exception as error:

        print("Unexpected error:", error)
        time.sleep(5)
