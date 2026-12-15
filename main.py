
import os
import json
import time
import requests

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"

# رابط سجل البلاغات - يحتاج تأكيد الاستجابة
SOURCE_URL = "https://stealegg.com/api/live-history.php?lang=en"

INTERVAL = 60
SUBSCRIBERS_FILE = "subscribers.json"
STATE_FILE = "egg_state.json"

session = requests.Session()
subscribers = set()
state = {"seen": [], "initialized": False}
offset = 0


def load_json(file, default):
    try:
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(file, data):
    temp = file + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(temp, file)


subscribers = set(load_json(SUBSCRIBERS_FILE, []))
state = load_json(STATE_FILE, state)


def send_message(chat_id, text):
    try:
        session.post(
            TELEGRAM + "/sendMessage",
            data={"chat_id": chat_id, "text": text},
            timeout=20
        ).raise_for_status()
    except requests.RequestException as e:
        print("Send message error:", e)


def send_spawn(record):
    pet = get_value(record, [
        "petName", "pet_name", "animal",
        "creature", "name", "pet"
    ]) or "غير معروف"

    rarity = get_value(record, [
        "rarity", "eggRarity", "egg_rarity"
    ]) or "غير معروف"

    value = get_value(record, [
        "eggValue", "egg_value", "value",
        "price", "worth"
    ]) or "غير متوفر"

    speed = get_value(record, [
        "recommendedSpeed", "recommended_speed",
        "requiredSpeed", "required_speed",
        "speed"
    ]) or "غير متوفر"

    spawned = get_value(record, [
        "spawned", "spawnedAt", "spawned_at",
        "time", "created_at", "timestamp"
    ]) or "غير معروف"

    image_url = get_value(record, [
        "image", "imageUrl", "image_url",
        "petImage", "pet_image", "thumbnail"
    ])

    caption = (
        "🥚 ظهور بيضة نادرة جديدة!\n\n"
        f"🐾 الحيوان: {pet}\n"
        f"💎 ندرة البيضة: {rarity}\n"
        f"💰 قيمة البيضة: {value}\n"
        f"⚡ السرعة المطلوبة: {speed}\n"
        f"🕒 الوقت: {spawned}\n\n"
        "🌐 المصدر: Steal An Egg"
    )

    for chat_id in list(subscribers):
        try:
            if image_url and str(image_url).startswith("https://"):
                r = session.post(
                    TELEGRAM + "/sendPhoto",
                    data={
                        "chat_id": chat_id,
                        "photo": image_url,
                        "caption": caption
                    },
                    timeout=25
                )
                r.raise_for_status()
            else:
                send_message(chat_id, caption)

        except requests.RequestException as e:
            print("Photo/message error:", e)


def get_value(record, names):
    if not isinstance(record, dict):
        return None

    for name in names:
        value = record.get(name)
        if isinstance(value, (str, int, float)):
            return value

        if isinstance(value, dict):
            for key in ("name", "value", "url", "src"):
                if value.get(key):
                    return value[key]

    # البحث داخل بيانات الحيوان المتداخلة
    for key in ("pet", "animal", "egg", "creature"):
        nested = record.get(key)
        if isinstance(nested, dict):
            for name in names:
                value = nested.get(name)
                if isinstance(value, (str, int, float)):
                    return value

    return None


def extract_records(data):
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]

    if not isinstance(data, dict):
        return []

    for key in ("records", "spawns", "history",
                "items", "results", "data"):
        value = data.get(key)

        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]

        if isinstance(value, dict):
            found = extract_records(value)
            if found:
                return found

    return []


def record_id(record):
    for key in ("id", "spawnId", "spawn_id", "uuid"):
        if record.get(key) is not None:
            return str(record[key])

    # معرف بديل لمنع تكرار السجل نفسه
    return json.dumps(record, sort_keys=True, ensure_ascii=False)


def check_spawns():
    try:
        response = session.get(
            SOURCE_URL,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=25
        )
        response.raise_for_status()

        print("STATUS:", response.status_code)
print("CONTENT TYPE:", response.headers.get("content-type"))
print("PAGE DATA:", response.text[:2000])

data = response.json()
        records = extract_records(data)

        if not records:
            print("No records found. API structure:", str(data)[:1500])
            return

        rare_records = [
            r for r in records
            if str(get_value(r, [
                "rarity", "eggRarity", "egg_rarity"
            ]) or "").lower() in ("secret", "eternal", "divine")
        ]

        ids = [record_id(r) for r in rare_records]
        seen = set(state.get("seen", []))

        # أول تشغيل: حفظ السجلات القديمة دون إرسالها
        if not state.get("initialized"):
            state["seen"] = ids[-500:]
            state["initialized"] = True
            save_json(STATE_FILE, state)
            print("Initial history saved:", len(ids))
            return

        new_records = [r for r in rare_records
                       if record_id(r) not in seen]

        # الأقدم أولاً عند إرسال عدة بلاغات
        for record in reversed(new_records):
            send_spawn(record)

        state["seen"] = list(seen.union(ids))[-500:]
        save_json(STATE_FILE, state)

        print("Checked:", len(records),
              "Rare:", len(rare_records),
              "New:", len(new_records))

    except (requests.RequestException, ValueError) as e:
        print("Source/API error:", e)


def handle_updates():
    global offset

    response = session.get(
        TELEGRAM + "/getUpdates",
        params={"offset": offset, "timeout": 20},
        timeout=30
    )
    response.raise_for_status()

    for update in response.json().get("result", []):
        offset = update["update_id"] + 1

        message = update.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        text = message.get("text", "").strip()

        if not chat_id:
            continue

        if text == "/start":
            subscribers.add(chat_id)
            save_json(SUBSCRIBERS_FILE, list(subscribers))
            send_message(
                chat_id,
                "🥚 تم اشتراكك في تنبيهات البيوض النادرة!\n"
                "سأرسل لك Secret وEternal وDivine."
            )

        elif text == "/stop":
            subscribers.discard(chat_id)
            save_json(SUBSCRIBERS_FILE, list(subscribers))
            send_message(chat_id, "تم إيقاف اشتراكك.")

        else:
            send_message(
                chat_id,
                "استخدم /start للاشتراك أو /stop لإيقاف التنبيهات."
            )


print("🥚 Eggslob bot started!")
next_check = 0

while True:
    try:
        if time.time() >= next_check:
            check_spawns()
            next_check = time.time() + INTERVAL

        handle_updates()

    except Exception as e:
        print("Bot error:", e)
        time.sleep(5)
