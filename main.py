import os
import re
import json
import time
import hashlib
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# =========================================================
# EGGSLOB BOT - النسخة العربية السريعة
# =========================================================

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or ""
).strip()

if not TOKEN:
    raise RuntimeError("لم يتم ضبط توكن البوت BOT_TOKEN")

if TOKEN.startswith(("https://", "http://", "t.me/")):
    raise RuntimeError("ضع توكن BotFather وليس رابط البوت")

TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"
BASE_URL = "https://stealegg.com"

HISTORY_URL = os.getenv(
    "LIVE_HISTORY_URL",
    f"{BASE_URL}/api/live-history.php?lang=en"
)

LIVE_PAGE_URL = f"{BASE_URL}/en/live/"

# سرعة الفحص
EGG_CHECK_INTERVAL = 10
EVENT_CHECK_INTERVAL = 10
COMMAND_POLL_TIMEOUT = 2

SUBSCRIBERS_FILE = "subscribers.json"
EGG_STATE_FILE = "egg_state.json"
EVENT_STATE_FILE = "event_state.json"

RARE_TYPES = {"secret", "eternal", "divine"}

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 EggslobBot/5.0",
    "Accept": "application/json,text/html,*/*",
    "Connection": "keep-alive",
})

subscribers = set()

egg_state = {
    "seen": [],
    "initialized": False,
    "seen_octopus": []
}

event_state = {
    "sent_slots": [],
    "live_events": {}
}

offset = 0


# =========================================================
# الترجمة العربية
# =========================================================

RARITY_AR = {
    "secret": "سري",
    "eternal": "أبدي",
    "divine": "إلهي",
}

BIOME_AR = {
    "forest": "الغابة",
    "lake": "البحيرة",
    "desert": "الصحراء",
    "jungle": "الأدغال",
    "snow": "منطقة الثلوج",
    "volcano": "البركان",
    "abyss ocean": "محيط الهاوية",
    "prehistoric": "عالم ما قبل التاريخ",
    "stormlands": "أراضي العواصف",
    "cosmic": "المنطقة الكونية",
    "cherry blossom": "أزهار الكرز",
    "titan temple": "معبد العمالقة",
    "angels & demons": "الملائكة والشياطين",
    "enchanted forest": "الغابة المسحورة",
    "alien planet": "كوكب الفضائيين",
    "tundra": "التندرا",
    "alien lagoon": "البحيرة الفضائية",
}

PET_AR = {
    "octopus": "الأخطبوط",
}

EVENT_TITLES = {
    "alien_tidal_surge": "🌊 موجة المد الفضائية",
    "lake_flood": "🌊 فيضان البحيرة",
    "butterfly_bloom": "🦋 ازدهار الفراشات",
    "slick_rick": "🛒 حدث سليك ريك",
    "skyfall": "☄️ سقوط السماء",
    "cosmic_eclipse": "🌌 الكسوف الكوني",
    "christmas_mines": "⛏️ منجم الكريسماس",
    "mine_elevator": "🛗 فتح مصعد المنجم",
    "mine_gate": "🚪 بوابة المنجم",
}


def translate_rarity(value):
    value = clean_text(value).lower()

    for english, arabic in RARITY_AR.items():
        if english in value:
            return arabic

    return clean_text(value) or "غير متوفرة"


def translate_biome(value):
    value = clean_text(value)

    if not value:
        return "غير متوفرة"

    lowered = value.lower()

    for english, arabic in BIOME_AR.items():
        if english in lowered:
            return arabic

    return value


def translate_pet(value):
    value = clean_text(value)

    if value.lower() in PET_AR:
        return PET_AR[value.lower()]

    return value


# =========================================================
# سرعات المناطق المتداولة
# ليست قيماً رسمية مؤكدة
# =========================================================

BIOME_SPEEDS = {
    "forest": "0",
    "lake": "900",
    "desert": "10K",
    "jungle": "40K",
    "snow": "170K",
    "volcano": "700K",
    "abyss ocean": "2.5M",
    "prehistoric": "18M",
    "stormlands": "150M",
    "cosmic": "700M",
    "cherry blossom": "2.5B",
    "titan temple": "7B",
    "angels & demons": "20B",
    "enchanted forest": "50B",
    "alien planet": "150B",
    "tundra": "300B",
}


# =========================================================
# حفظ البيانات
# =========================================================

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
    global subscribers, egg_state, event_state

    subscribers = set(
        str(x) for x in load_json(SUBSCRIBERS_FILE, [])
    )

    egg_state = load_json(
        EGG_STATE_FILE,
        {"seen": [], "initialized": False, "seen_octopus": []}
    )

    event_state = load_json(
        EVENT_STATE_FILE,
        {"sent_slots": [], "live_events": {}}
    )

    egg_state.setdefault("seen", [])
    egg_state.setdefault("initialized", False)
    egg_state.setdefault("seen_octopus", [])

    event_state.setdefault("sent_slots", [])
    event_state.setdefault("live_events", {})


# =========================================================
# تيليجرام
# =========================================================

def telegram_call(method, params=None, data=None, timeout=15):
    response = session.post(
        f"{TELEGRAM_API}/{method}",
        params=params,
        data=data,
        timeout=timeout,
    )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"خطأ تيليجرام: {result}")

    return result.get("result")


def send_text(chat_id, message):
    try:
        if len(message) > 4000:
            message = message[:3900] + "\n\nتم اختصار الرسالة."

        telegram_call(
            "sendMessage",
            data={
                "chat_id": chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=12,
        )

        return True

    except Exception as error:
        print("خطأ إرسال رسالة:", error)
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
                "caption": caption[:1000],
            },
            timeout=15,
        )

        return True

    except Exception as error:
        print("تعذر إرسال الصورة:", error)
        return send_text(chat_id, caption)


def broadcast(message, image_url=None):
    for chat_id in list(subscribers):
        if image_url:
            send_photo(chat_id, image_url, message)
        else:
            send_text(chat_id, message)


def broadcast_two_photos(message, egg_image, pet_image):
    for chat_id in list(subscribers):

        # إرسال صورة البيضة مع تفاصيل التنبيه
        if egg_image:
            send_photo(
                chat_id,
                egg_image,
                message
            )
        else:
            send_text(chat_id, message)

        # إرسال صورة الحيوان بشكل مستقل
        if pet_image:
            send_photo(
                chat_id,
                pet_image,
                "🐾 صورة الحيوان من المصدر"
            )


# =========================================================
# أدوات الموقع
# =========================================================

def fetch_response(url):
    response = session.get(url, timeout=15)
    response.raise_for_status()
    return response


def fetch_soup(url):
    return BeautifulSoup(
        fetch_response(url).text,
        "html.parser"
    )


def clean_text(value):
    if value is None:
        return ""

    return re.sub(r"\s+", " ", str(value)).strip()


def first_value(data, names):
    if not isinstance(data, dict):
        return None

    lowered = {
        str(key).lower(): value
        for key, value in data.items()
    }

    for name in names:
        value = lowered.get(name.lower())

        if value not in (None, ""):
            return value

    return None


def normalize_image_url(value, page_url=BASE_URL):
    if not value:
        return None

    value = clean_text(value)

    if value.startswith("data:"):
        return None

    return urljoin(page_url, value)


# =========================================================
# قراءة سجل البيوض
# =========================================================

def normalize_json_records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("records", "data", "history", "spawns", "results"):
            value = data.get(key)

            if isinstance(value, list):
                return value

            if isinstance(value, dict):
                for nested in ("records", "items", "results"):
                    if isinstance(value.get(nested), list):
                        return value[nested]

    return []


def parse_json_history(data):
    records = []

    for item in normalize_json_records(data):
        if not isinstance(item, dict):
            continue

        name = first_value(
            item,
            ["pet", "name", "animal", "pet_name", "title"]
        )

        if not name:
            continue

        records.append({
            "name": clean_text(name),

            "spawned": clean_text(first_value(
                item,
                ["spawned", "time", "created_at", "timestamp", "date"]
            ) or "وقت غير متوفر"),

            "url": first_value(
                item,
                ["url", "link", "pet_url", "page"]
            ),

            "egg_image": normalize_image_url(first_value(
                item,
                ["egg_image", "eggImage", "egg_img"]
            )),

            "pet_image": normalize_image_url(first_value(
                item,
                ["pet_image", "petImage", "image", "image_url"]
            )),

            "rarity": first_value(item, ["rarity", "tier"]),

            "biome": first_value(
                item,
                ["biome", "zone", "region", "area"]
            ),

            "egg_price": first_value(
                item,
                ["egg_price", "eggPrice", "price", "cost"]
            ),
        })

    return records


def parse_html_history(html):
    soup = BeautifulSoup(html, "html.parser")
    records = []

    for row in soup.find_all("tr"):
        cells = row.find_all(["td", "th"])

        if len(cells) < 2:
            continue

        name = clean_text(cells[0].get_text(" ", strip=True))
        spawned = clean_text(cells[1].get_text(" ", strip=True))

        if not name or name.lower() in {
            "egg", "pet", "name", "animal"
        }:
            continue

        link = cells[0].find("a", href=True)

        pet_url = (
            urljoin(BASE_URL, link["href"])
            if link else None
        )

        egg_image = None
        pet_image = None

        for img in row.find_all("img"):
            src = img.get("src") or img.get("data-src")

            if not src:
                continue

            src = normalize_image_url(src)
            alt = clean_text(img.get("alt", "")).lower()

            if "egg" in alt:
                egg_image = src
            else:
                pet_image = pet_image or src

        records.append({
            "name": name,
            "spawned": spawned or "وقت غير متوفر",
            "url": pet_url,
            "egg_image": egg_image,
            "pet_image": pet_image,
            "rarity": None,
            "biome": None,
            "egg_price": None,
        })

    return records


def get_history():
    response = fetch_response(HISTORY_URL)

    try:
        data = response.json()
        records = parse_json_history(data)

        if records:
            print("عدد سجلات البيوض:", len(records))
            return records

    except ValueError:
        pass

    records = parse_html_history(response.text)

    if records:
        print("تمت قراءة سجلات HTML:", len(records))
        return records

    try:
        soup = fetch_soup(LIVE_PAGE_URL)
        records = parse_html_history(str(soup))

        print("السجلات الاحتياطية:", len(records))
        return records

    except Exception as error:
        print("خطأ المصدر الاحتياطي:", error)

    return []


# =========================================================
# تفاصيل الحيوان والبيضة
# =========================================================

def find_biome_speed(biome):
    if not biome:
        return "غير متوفر في المصدر"

    key = clean_text(biome).lower()

    for name, speed in BIOME_SPEEDS.items():
        if name in key:
            return speed

    return "غير متوفر في المصدر"


def get_pet_details(pet):
    details = {
        "name": translate_pet(pet["name"]),
        "rarity": clean_text(pet.get("rarity")) or "غير متوفرة",
        "biome": clean_text(pet.get("biome")) or "",
        "speed": "غير متوفر في المصدر",
        "egg_price": clean_text(pet.get("egg_price")) or "غير متوفر في المصدر",
        "pet_image": pet.get("pet_image"),
        "egg_image": pet.get("egg_image"),
        "pet_income": "غير متوفر في المصدر",
    }

    if pet.get("url"):
        try:
            page_url = urljoin(BASE_URL, pet["url"])
            soup = fetch_soup(page_url)

            if not details["pet_image"]:
                image_tag = (
                    soup.find("meta", property="og:image")
                    or soup.find("meta", attrs={
                        "name": "twitter:image"
                    })
                )

                if image_tag and image_tag.get("content"):
                    details["pet_image"] = normalize_image_url(
                        image_tag["content"],
                        page_url
                    )

            page_text = soup.get_text(" ", strip=True)

            if not details["rarity"]:
                match = re.search(
                    r"\b(Secret|Eternal|Divine)\b",
                    page_text,
                    re.I
                )

                if match:
                    details["rarity"] = match.group(1)

            if not details["biome"]:
                for biome in BIOME_SPEEDS:
                    if re.search(
                        r"\b" + re.escape(biome) + r"\b",
                        page_text,
                        re.I
                    ):
                        details["biome"] = biome
                        break

            income = re.search(
                r"(?:base income|income)\s*[:\-]?\s*"
                r"(\$[\d.,]+\s*[KMBT]?/s)",
                page_text,
                re.I
            )

            if income:
                details["pet_income"] = income.group(1)

            price = re.search(
                r"(?:egg price|price of egg|egg cost|cost to buy egg)"
                r"\s*[:\-]?\s*(\$[\d.,]+\s*[KMBT]?)",
                page_text,
                re.I
            )

            if price:
                details["egg_price"] = price.group(1)

        except Exception as error:
            print("خطأ تفاصيل الحيوان:", pet["name"], error)

    details["rarity"] = translate_rarity(details["rarity"])
    details["biome"] = translate_biome(details["biome"])
    details["speed"] = find_biome_speed(pet.get("biome") or details["biome"])

    # إذا كانت المنطقة مترجمة، نبحث عن سرعتها بالاسم الأصلي
    if details["speed"] == "غير متوفر في المصدر":
        for english, arabic in BIOME_AR.items():
            if details["biome"] == arabic:
                details["speed"] = BIOME_SPEEDS.get(
                    english,
                    "غير متوفر في المصدر"
                )
                break

    return details


def record_id(record):
    raw = "|".join([
        clean_text(record.get("name")),
        clean_text(record.get("spawned")),
        clean_text(record.get("url")),
    ])

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def is_rare(details):
    rarity = clean_text(details.get("rarity")).lower()

    return any(
        word in rarity
        for word in ("سري", "أبدي", "إلهي")
    )


def make_egg_message(pet, details):
    return (
        "🚨 ظهور بيضة نادرة!\n\n"
        f"🐾 اسم الحيوان: {details['name']}\n"
        f"💎 الندرة: {details['rarity']}\n"
        f"📍 المنطقة: {details['biome']}\n"
        f"⚡ سرعة المنطقة: {details['speed']}\n"
        f"🥚 سعر البيضة: {details['egg_price']}\n"
        f"💰 دخل الحيوان بعد الفقس: {details['pet_income']}\n"
        f"🕒 وقت البلاغ: {pet.get('spawned', 'غير متوفر')}\n\n"
        "⚠️ قد يكون البلاغ من سيرفر آخر.\n"
        "🌐 المصدر: سجل البيوض"
    )


# =========================================================
# تنبيه الأخطبوط
# =========================================================

def is_octopus(pet_name):
    name = clean_text(pet_name).lower()

    return (
        "octopus" in name
        or "أخطبوط" in name
        or "اخطبوط" in name
    )


def send_octopus_alert(pet, details):
    message = (
        "🐙 ظهور الأخطبوط في سجل الحيوانات!\n\n"
        f"🐾 اسم الحيوان: {details['name']}\n"
        f"💎 الندرة: {details['rarity']}\n"
        f"📍 المنطقة: {details['biome']}\n"
        f"⚡ سرعة المنطقة: {details['speed']}\n"
        f"🥚 سعر البيضة: {details['egg_price']}\n"
        f"🕒 وقت البلاغ: {pet.get('spawned', 'غير متوفر')}\n\n"
        "🌐 المصدر: سجل البيوض"
    )

    broadcast_two_photos(
        message,
        details["egg_image"],
        details["pet_image"]
    )


# =========================================================
# فحص البيوض النادرة والأخطبوط
# =========================================================

def check_rare_eggs():
    global egg_state

    try:
        records = get_history()

        if not records:
            print("لا توجد سجلات متاحة حالياً")
            return

        seen = set(egg_state.get("seen", []))
        octopus_seen = set(egg_state.get("seen_octopus", []))

        current_ids = [record_id(x) for x in records]

        # أول تشغيل: حفظ السجلات القديمة دون إرسالها
        if not egg_state.get("initialized"):
            egg_state["seen"] = current_ids[-1500:]
            egg_state["initialized"] = True

            # منع إرسال أخطبوطات قديمة عند أول تشغيل
            for record in records:
                if is_octopus(record.get("name", "")):
                    octopus_seen.add(record_id(record))

            egg_state["seen_octopus"] = list(octopus_seen)[-500:]
            save_json(EGG_STATE_FILE, egg_state)

            print("تم حفظ السجل الأولي:", len(records))
            return

        new_records = [
            record for record in records
            if record_id(record) not in seen
        ]

        # معالجة الأحدث أولاً
        for pet in reversed(new_records):
            details = get_pet_details(pet)
            identifier = record_id(pet)

            # تنبيه الأخطبوط بشكل مستقل
            if is_octopus(pet.get("name", "")):
                if identifier not in octopus_seen:
                    send_octopus_alert(pet, details)
                    octopus_seen.add(identifier)
                    print("تم إرسال تنبيه الأخطبوط")

            # تنبيهات البيوض النادرة
            if is_rare(details):
                message = make_egg_message(pet, details)

                broadcast_two_photos(
                    message,
                    details["egg_image"],
                    details["pet_image"]
                )

                print(
                    "تم إرسال تنبيه بيضة نادرة:",
                    details["name"],
                    details["rarity"]
                )

            seen.add(identifier)

        egg_state["seen"] = list(seen)[-1500:]
        egg_state["seen_octopus"] = list(octopus_seen)[-500:]

        save_json(EGG_STATE_FILE, egg_state)

        print("عدد السجلات الجديدة:", len(new_records))

    except Exception as error:
        print("فشل فحص البيوض:", error)


# =========================================================
# مؤقت تجدد البيض
# =========================================================

def next_egg_reset():
    now = datetime.now(timezone.utc)

    next_minute = ((now.minute // 5) + 1) * 5

    if next_minute >= 60:
        next_time = now.replace(
            minute=0,
            second=0,
            microsecond=0
        ) + timedelta(hours=1)
    else:
        next_time = now.replace(
            minute=next_minute,
            second=0,
            microsecond=0
        )

    seconds_left = int(
        (next_time - now).total_seconds()
    )

    return next_time, seconds_left


# =========================================================
# مواعيد الأحداث المتداولة
# =========================================================

def utc_now():
    return datetime.now(timezone.utc)


def event_slots(now):
    events = []
    minute = now.minute

    if minute in (0, 30):
        events.append({
            "key": f"mines-{now:%Y%m%d-%H%M}",
            "title": "⛏️ تذكير المنجم والمصعد",
            "details": (
                "بدأ موعد المنجم المتداول.\n"
                "📍 منجم الكريسماس\n"
                "🕒 عند الدقيقة 00 و30 من كل ساعة.\n"
                "⏱️ المدة المتداولة نحو 5 دقائق."
            ),
        })

        events.append({
            "key": f"skyfall-{now:%Y%m%d-%H%M}",
            "title": "☄️ تذكير سقوط السماء",
            "details": (
                "بدأ موعد سقوط السماء المتوقع.\n"
                "📍 أراضي العواصف\n"
                "🕒 عند الدقيقة 00 و30 من كل ساعة."
            ),
        })

    if minute in (25, 55):
        events.append({
            "key": f"cosmic-{now:%Y%m%d-%H%M}",
            "title": "🌌 تذكير الكسوف الكوني",
            "details": (
                "بدأ موعد الكسوف الكوني المتوقع.\n"
                "📍 البحيرة الفضائية\n"
                "🕒 عند الدقيقة 25 و55 من كل ساعة."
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
            f"{event['title']}\n\n"
            f"{event['details']}\n\n"
            "⚠️ هذا تذكير بموعد متداول، وليس تأكيداً "
            "أن الحدث بدأ في سيرفرك."
        )

        broadcast(message)
        sent.add(event["key"])

        print("تم إرسال التذكير:", event["key"])

    event_state["sent_slots"] = list(sent)[-500:]
    save_json(EVENT_STATE_FILE, event_state)


# =========================================================
# مراقبة الأحداث الحية
# =========================================================

LIVE_EVENT_NAMES = {
    "alien_tidal_surge": [
        "Alien Tidal Surge",
        "Tidal Surge",
    ],

    "lake_flood": [
        "Lake Flood",
        "Lake Flooding",
    ],

    "butterfly_bloom": [
        "Butterfly Bloom",
    ],

    "slick_rick": [
        "Slick Rick",
    ],

    "skyfall": [
        "Skyfall",
    ],

    "cosmic_eclipse": [
        "Cosmic Eclipse",
    ],

    "christmas_mines": [
        "Christmas Mines",
    ],

    "mine_elevator": [
        "Mine Elevator",
        "Christmas Elevator",
        "Elevator Opening",
    ],

    "mine_gate": [
        "Mine Gate",
        "Mining Gate",
        "Mines Gate",
    ],
}


ACTIVE_WORDS = [
    "active now",
    "currently active",
    "event is active",
    "live now",
    "started now",
    "happening now",
    "open now",
    "is open",
]


INACTIVE_WORDS = [
    "no live confirmation",
    "not active",
    "ended",
    "inactive",
    "closed",
]


def detect_event_status(page_text, names):
    text = page_text.lower()

    for name in names:
        position = text.find(name.lower())

        if position < 0:
            continue

        section = text[
            max(0, position - 150):
            position + 600
        ]

        if any(word in section for word in INACTIVE_WORDS):
            return "inactive"

        if any(word in section for word in ACTIVE_WORDS):
            return "active"

    return "unknown"


def check_live_events():
    global event_state

    try:
        soup = fetch_soup(LIVE_PAGE_URL)

        page_text = clean_text(
            soup.get_text(" ", strip=True)
        )

        old_events = event_state.get("live_events", {})

        for event_key, names in LIVE_EVENT_NAMES.items():
            status = detect_event_status(page_text, names)

            previous = old_events.get(event_key, {})
            old_status = previous.get("status", "unknown")

            title = EVENT_TITLES.get(event_key, event_key)

            if status == "active" and old_status != "active":
                started = utc_now().strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )

                old_events[event_key] = {
                    "status": "active",
                    "started": started,
                    "last_seen": started,
                }

                broadcast(
                    "🚨 تم رصد إشارة نشاط للحدث!\n\n"
                    f"{title}\n"
                    f"🕒 أول رصد: {started}\n\n"
                    "⚠️ الرصد من صفحة المصدر، وليس اتصالاً "
                    "مباشراً بسيرفرك."
                )

                print("تم رصد حدث:", title)

            elif status == "active":
                old_events.setdefault(event_key, {})
                old_events[event_key]["status"] = "active"
                old_events[event_key]["last_seen"] = (
                    utc_now().strftime("%Y-%m-%d %H:%M:%S UTC")
                )

            elif status == "inactive" and old_status == "active":
                ended = utc_now().strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )

                old_events[event_key]["status"] = "inactive"
                old_events[event_key]["ended"] = ended

                broadcast(
                    "✅ انتهى الحدث:\n"
                    f"{title}\n"
                    f"🕒 وقت الرصد: {ended}"
                )

        event_state["live_events"] = old_events
        save_json(EVENT_STATE_FILE, event_state)

    except Exception as error:
        print("فشل فحص الأحداث الحية:", error)


# =========================================================
# جدول الأحداث بالعربي
# =========================================================

def events_help_text():
    next_time, seconds_left = next_egg_reset()

    minutes = seconds_left // 60
    seconds = seconds_left % 60

    return (
        "📅 جدول متابعة Eggslob\n\n"

        "🥚 تجدد البيض:\n"
        "كل 5 دقائق حسب الجدول المتداول.\n"
        f"⏳ الدورة التالية خلال: {minutes}:{seconds:02d}\n"
        f"🕒 الموعد بتوقيت UTC: {next_time:%H:%M:%S}\n\n"

        "💎 البيوض النادرة:\n"
        "🔹 سري\n"
        "🔹 أبدي\n"
        "🔹 إلهي\n\n"

        "🐙 الأخطبوط:\n"
        "تنبيه مستقل عند ظهوره في سجل الحيوانات.\n\n"

        "⛏️ منجم الكريسماس والمصعد:\n"
        "تذكير عند الدقيقة 00 و30.\n\n"

        "🚪 بوابة المنجم:\n"
        "متابعة إشارات ظهورها من المصدر.\n\n"

        "☄️ سقوط السماء:\n"
        "تذكير عند الدقيقة 00 و30.\n\n"

        "🌌 الكسوف الكوني:\n"
        "تذكير عند الدقيقة 25 و55.\n\n"

        "🌊 موجة المد الفضائية:\n"
        "متابعة إشارات الحدث من المصدر.\n\n"

        "🌊 فيضان البحيرة:\n"
        "تمت إعادة مراقبة إشارات الفيضان.\n\n"

        "🦋 ازدهار الفراشات:\n"
        "متابعة إشارات الحدث من المصدر.\n\n"

        "🛒 حدث سليك ريك:\n"
        "متابعة إشارات الحدث من المصدر.\n\n"

        "⚠️ المواعيد تذكيرات متداولة وليست تأكيداً "
        "لبداية الحدث في سيرفرك.\n"
        "⚠️ سجل البيوض قد يجمع بلاغات من عدة سيرفرات."
    )


# =========================================================
# أوامر تيليجرام
# =========================================================

def handle_updates():
    global offset

    result = telegram_call(
        "getUpdates",
        params={
            "offset": offset,
            "timeout": COMMAND_POLL_TIMEOUT,
        },
        timeout=COMMAND_POLL_TIMEOUT + 5,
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

        command = (
            text.split()[0].split("@")[0].lower()
            if text else ""
        )

        if command == "/start":
            subscribers.add(chat_id)

            save_json(
                SUBSCRIBERS_FILE,
                sorted(subscribers)
            )

            send_text(
                chat_id,
                "🥚 أهلاً بك في بوت تنبيهات البيوض!\n\n"
                "✅ تم تفعيل اشتراكك بنجاح.\n\n"

                "💎 تنبيهات البيوض النادرة:\n"
                "🔹 البيضة السرية\n"
                "🔹 البيضة الأبدية\n"
                "🔹 البيضة الإلهية\n\n"

                "🐾 اسم الحيوان والندرة والمنطقة.\n"
                "🖼️ صورة البيضة والحيوان من المصدر إذا توفرت.\n"
                "⚡ سرعة المنطقة إذا توفرت البيانات.\n"
                "💰 سعر البيضة ودخل الحيوان إذا توفرت البيانات.\n\n"

                "🐙 تنبيه ظهور الأخطبوط.\n"
                "🌊 فيضان البحيرة وموجة المد الفضائية.\n"
                "🦋 ازدهار الفراشات.\n"
                "🛒 حدث سليك ريك.\n"
                "⛏️ منجم الكريسماس والمصعد.\n"
                "🚪 بوابة المنجم.\n"
                "☄️ سقوط السماء.\n"
                "🌌 الكسوف الكوني.\n\n"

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
            next_time, left = next_egg_reset()

            live_events = event_state.get(
                "live_events", {}
            )

            active_count = sum(
                1
                for item in live_events.values()
                if item.get("status") == "active"
            )

            send_text(
                chat_id,
                "🤖 حالة بوت تنبيهات البيوض\n\n"
                "✅ مراقبة البيوض: كل 10 ثوانٍ.\n"
                "✅ مراقبة الأحداث: كل 10 ثوانٍ.\n"
                f"👥 عدد المشتركين: {len(subscribers)}\n"
                f"🚨 الأحداث النشطة المرصودة: {active_count}\n"
                f"🥚 دورة البيض التالية UTC: {next_time:%H:%M:%S}\n"
                f"⏳ الثواني المتبقية: {left}\n"
                "🌊 فيضان البحيرة: مراقبة مفعّلة.\n"
                "🐙 الأخطبوط: مراقبة مفعّلة.\n"
                "🕒 التوقيت: UTC."
            )

        else:
            send_text(
                chat_id,
                "أوامر البوت:\n\n"
                "/start - الاشتراك\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"
                "/stop - إيقاف التنبيهات"
            )


# =========================================================
# التشغيل الرئيسي
# =========================================================

def main():
    load_storage()

    print("===================================")
    print("🥚 تم تشغيل بوت تنبيهات البيوض")
    print("فحص البيوض: كل", EGG_CHECK_INTERVAL, "ثوانٍ")
    print("فحص الأحداث: كل", EVENT_CHECK_INTERVAL, "ثوانٍ")
    print("تنبيهات الندرات: مفعلة")
    print("فيضان البحيرة: مراقبة مفعلة")
    print("الأخطبوط: مراقبة مفعلة")
    print("عدد المشتركين:", len(subscribers))
    print("===================================")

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
                check_live_events()
                next_event_check = time.time() + EVENT_CHECK_INTERVAL

            handle_updates()

        except requests.RequestException as error:
            print("خطأ اتصال:", error)
            time.sleep(2)

        except Exception as error:
            print("خطأ في التشغيل:", error)
            time.sleep(2)


if __name__ == "__main__":
    main()
