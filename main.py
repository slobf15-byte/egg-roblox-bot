import os
import re
import json
import time
import hashlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from datetime import datetime, timezone, timedelta

from PIL import Image, ImageOps, ImageFont
from urllib.parse import urljoin

import requests
import discord
from bs4 import BeautifulSoup

from divine_spawn_tracker import record_divine_history
from divine_cycle_monitor import record_source_poll
from divine_pattern_analyzer import analyze as analyze_divine_patterns
from dashboard_bridge import publish_alert_async

# =========================================================
# EGGSLOB BOT - نسخة محسنة لتنبيهات البيوض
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
# وجهة التنبيهات المباشرة: قناة EGGSLOB (يمكن تغييرها من متغير البيئة)
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@s_lobegg").strip()
BASE_URL = "https://stealegg.com"

HISTORY_URL = os.getenv(
    "LIVE_HISTORY_URL",
    f"{BASE_URL}/api/live-history.php?lang=en"
)
LIVE_PAGE_URL = f"{BASE_URL}/en/live/"

# الفحص كل 10 ثوانٍ؛ تكرار الفحص لا يجعل تحديث المصدر أسرع من تحديثه الفعلي.
EGG_CHECK_INTERVAL = 10
EVENT_CHECK_INTERVAL = 10
COMMAND_POLL_TIMEOUT = 2

# Discord -> Telegram bridge.
# Reactivated by owner request: ignore a stale ENABLE_DISCORD_BRIDGE=false
# value left in the hosting environment during the temporary website-source test.
ENABLE_DISCORD_BRIDGE = True
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
DISCORD_CHANNEL_ID = os.getenv("DISCORD_CHANNEL_ID", "1364868330879713345").strip()
DISCORD_SOURCE_AUTHOR_IDS = {
    item.strip()
    for item in os.getenv("DISCORD_SOURCE_AUTHOR_IDS", "").split(",")
    if item.strip()
}

# Website polling remains available for Divine history/archive only.
# No website-derived alert is allowed to reach Telegram; Discord is the alert source.
SITE_ALERTS_ENABLED = False

SUBSCRIBERS_FILE = "subscribers.json"
EGG_STATE_FILE = "egg_state.json"
EVENT_STATE_FILE = "event_state.json"
DISCORD_STATE_FILE = "discord_state.json"

MAX_SEEN_EGGS = 3000
MAX_SEEN_OCTOPUS = 1000
MAX_SENT_EVENT_SLOTS = 500

RARITY_TERMS = {
    "secret": ("secret", "سيكريت", "سري", "سرية", "سكرت"),
    "eternal": ("eternal", "أبدي", "أبدية", "إترنال", "اترنال"),
    "divine": ("divine", "إلهي", "إلهية", "ديفاين"),
    "rare": ("rare", "نادر", "نادرة"),
}

RARITY_AR = {
    "secret": "سيكريت",
    "eternal": "إترنال",
    "divine": "ديفاين",
    "rare": "نادرة",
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

PET_AR = {"octopus": "الأخطبوط"}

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

EVENT_TITLES = {
    "alien_tidal_surge": "🌊 موجة المد الفضائية",
    "lake_flood": "🌊 فيضان البحيرة",
    "butterfly_bloom": "🦋 ازدهار الفراشات",
    "slick_rick": "🛒 حدث سليك ريك",
    "cosmic_eclipse": "🌌 الكسوف الكوني",
    "christmas_mines": "⛏️ منجم الكريسماس",
    "mine_elevator": "🛗 فتح مصعد المنجم",
    "mine_gate": "🚪 بوابة المنجم",
}

LIVE_EVENT_NAMES = {
    "alien_tidal_surge": ["Alien Tidal Surge", "Tidal Surge"],
    "lake_flood": ["Lake Flood", "Lake Flooding"],
    "butterfly_bloom": ["Butterfly Bloom"],
    "slick_rick": ["Slick Rick"],
    "cosmic_eclipse": ["Cosmic Eclipse"],
    "christmas_mines": ["Christmas Mines"],
    "mine_elevator": ["Mine Elevator", "Christmas Elevator", "Elevator Opening"],
    "mine_gate": ["Mine Gate", "Mining Gate", "Mines Gate"],
}

ACTIVE_WORDS = [
    "active now", "currently active", "event is active",
    "live now", "started now", "happening now", "open now", "is open",
]
INACTIVE_WORDS = [
    "no live confirmation", "not active", "ended", "inactive", "closed",
]

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; EggslobBot/6.0)",
    "Accept": "application/json,text/html,*/*",
    "Connection": "keep-alive",
})

subscribers = set()
egg_state = {"seen": [], "initialized": False, "seen_octopus": []}
event_state = {"sent_slots": [], "live_events": {}}
offset = 0
discord_seen = set()
discord_client_thread = None

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
log = logging.getLogger("eggslob")


# =========================================================
# أدوات عامة وحفظ البيانات
# =========================================================

def clean_text(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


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
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, filename)


def load_storage():
    global subscribers, egg_state, event_state, discord_seen

    subscribers = set(str(x) for x in load_json(SUBSCRIBERS_FILE, []))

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
    discord_data = load_json(DISCORD_STATE_FILE, {"seen_messages": []})
    discord_seen = set(str(x) for x in discord_data.get("seen_messages", []))


def first_value(data, names):
    if not isinstance(data, dict):
        return None
    lowered = {str(k).lower(): v for k, v in data.items()}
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


def translate_rarity(value):
    text = clean_text(value).lower()
    for english, arabic in RARITY_AR.items():
        if english in text:
            return arabic
    for terms in RARITY_TERMS.values():
        for term in terms:
            if term in text:
                return term
    return clean_text(value) or "غير متوفرة"


def rarity_key(value):
    text = clean_text(value).lower()
    for key, terms in RARITY_TERMS.items():
        if any(term in text for term in terms):
            return key
    return None


def translate_biome(value):
    value = clean_text(value)
    if not value:
        return "غير متوفرة"
    low = value.lower()
    for english, arabic in BIOME_AR.items():
        if english in low:
            return arabic
    return value




# ترجمة تلقائية لأسماء البيوض والحيوانات الإنجليزية مع تخزين النتائج.
_NAME_TRANSLATION_CACHE = {}


def translate_name_to_arabic(value):
    name = clean_text(value).strip("*_ ")
    if not name:
        return ""
    if re.search(r"[\u0600-\u06FF]", name) and not re.search(r"[A-Za-z]", name):
        return name
    cache_key = name.lower()
    if cache_key in _NAME_TRANSLATION_CACHE:
        return _NAME_TRANSLATION_CACHE[cache_key]
    try:
        response = session.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "ar", "dt": "t", "q": name},
            timeout=6,
        )
        response.raise_for_status()
        payload = response.json()
        translated = "".join(
            part[0] for part in payload[0]
            if isinstance(part, list) and part and part[0]
        ).strip()
        result = translated or name
    except Exception as exc:
        log.warning("تعذرت الترجمة التلقائية للاسم %r: %s", name, exc)
        result = name
    _NAME_TRANSLATION_CACHE[cache_key] = result
    return result

def translate_pet(value):
    value = clean_text(value)
    if not value:
        return ""
    return PET_AR.get(value.lower(), translate_name_to_arabic(value))

def is_rare(details):
    return rarity_key(details.get("rarity")) is not None


def find_biome_speed(biome):
    low = clean_text(biome).lower()
    for name, speed in BIOME_SPEEDS.items():
        if name in low:
            return speed
    return "غير متوفر في المصدر"


# =========================================================
# اتصالات الموقع وتيليجرام
# =========================================================

def fetch_response(url, timeout=12):
    started = time.monotonic()
    response = session.get(
        url,
        timeout=timeout,
        headers={
            "Cache-Control": "no-cache, no-store, max-age=0",
            "Pragma": "no-cache",
        },
    )
    elapsed_ms = int((time.monotonic() - started) * 1000)
    response.raise_for_status()

    # تساعد هذه البيانات على تحديد هل التأخير من اتصال البوت أم من كاش المصدر.
    age = response.headers.get("Age", "n/a")
    cache_status = (
        response.headers.get("CF-Cache-Status")
        or response.headers.get("X-Cache")
        or response.headers.get("Cache-Status")
        or "n/a"
    )
    source_date = response.headers.get("Date", "n/a")
    log.info(
        "SOURCE_CHECK url=%s elapsed_ms=%s age=%s cache=%s date=%s",
        url,
        elapsed_ms,
        age,
        cache_status,
        source_date,
    )
    return response


def fetch_soup(url):
    return BeautifulSoup(fetch_response(url).text, "html.parser")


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
        raise RuntimeError(f"Telegram API error: {result}")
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
    except Exception as exc:
        log.warning("فشل إرسال رسالة إلى %s: %s", chat_id, exc)
        return False


def send_photo(chat_id, image_url, caption, small_square=False, compact=False):
    if not image_url:
        return send_text(chat_id, caption)
    try:
        # صور الحيوانات المصغرة تكون 96×96؛ وباقي الصور تُحدّ إلى 640px.
        image_response = session.get(image_url, timeout=10)
        image_response.raise_for_status()
        with Image.open(BytesIO(image_response.content)) as original:
            rgb = original.convert("RGB")
            if small_square:
                image = ImageOps.fit(
                    rgb, (96, 96), method=Image.Resampling.LANCZOS
                )
            elif compact:
                image = ImageOps.contain(
                    rgb, (96, 96), method=Image.Resampling.LANCZOS
                )
            else:
                image = ImageOps.contain(
                    rgb, (640, 640), method=Image.Resampling.LANCZOS
                )
            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=55, optimize=True)
            buffer.seek(0)

        response = session.post(
            f"{TELEGRAM_API}/sendPhoto",
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"photo": ("image.jpg", buffer, "image/jpeg")},
            timeout=15,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API error: {result}")
        return True
    except Exception as exc:
        log.warning("تعذر إرسال الصورة إلى %s: %s", chat_id, exc)
        return send_text(chat_id, caption)


def create_pet_info_card(details):
    """Create one Telegram image containing a small pet thumbnail beside its details."""
    width, height = 820, 430
    card = Image.new("RGB", (width, height), "#111827")
    draw = __import__("PIL.ImageDraw", fromlist=["ImageDraw"]).Draw(card)

    font = None
    for font_path in (
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ):
        try:
            font = ImageFont.truetype(font_path, 27)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    draw.rounded_rectangle((12, 12, width - 12, height - 12), radius=26,
                           fill="#1f2937", outline="#374151", width=3)
    title_font = ImageFont.truetype(font.path, 34) if getattr(font, "path", None) else font
    draw.text((width - 42, 52), _card_arabic("🐙 ظهور الأخطبوط"),
              font=title_font, fill="#f9fafb", anchor="ra")

    # صورة الحيوان صغيرة على يسار بطاقة المعلومات.
    thumb_box = (48, 150, 190, 292)
    draw.rounded_rectangle(thumb_box, radius=18, fill="#374151")
    pet_url = details.get("pet_image")
    if pet_url:
        try:
            response = session.get(pet_url, timeout=8)
            response.raise_for_status()
            with Image.open(BytesIO(response.content)) as original:
                thumb = ImageOps.fit(original.convert("RGB"), (112, 112),
                                     method=Image.Resampling.LANCZOS)
                card.paste(thumb, (64, 165))
        except Exception as exc:
            log.warning("تعذر تحميل صورة الحيوان للبطاقة: %s", exc)

    rows = [
        ("🐾 اسم الحيوان", details.get("name", "غير متوفر")),
        ("💎 الندرة", details.get("rarity", "غير متوفرة")),
        ("📍 المنطقة", details.get("biome", "غير متوفرة")),
        ("⚡ سرعة المنطقة", details.get("speed", "غير متوفرة")),
        ("🥚 سعر البيضة", details.get("egg_price", "غير متوفر")),
        ("🕒 وقت البلاغ", details.get("spawned", "غير متوفر")),
    ]
    y = 112
    for label, value in rows:
        line = f"{label}: {value}"
        draw.text((width - 42, y), _card_arabic(line), font=font,
                  fill="#e5e7eb", anchor="ra")
        y += 48

    draw.text((width - 42, height - 38), _card_arabic("المصدر: سجل البيوض"),
              font=font, fill="#9ca3af", anchor="ra")
    output = BytesIO()
    card.save(output, format="JPEG", quality=78, optimize=True)
    output.seek(0)
    return output


def broadcast_pet_card(details):
    if not SITE_ALERTS_ENABLED:
        log.info("SITE_TELEGRAM_SUPPRESSED type=pet_card")
        return 0, []
    successes = 0
    failed = []
    targets = notification_targets()
    if not targets:
        log.error("لا توجد وجهة Telegram محددة لإرسال تنبيهات الحيوانات.")
        return successes, failed

    try:
        image_buffer = create_pet_info_card(details)
    except Exception:
        log.exception("تعذر إنشاء بطاقة معلومات الحيوان")
        image_buffer = None

    for chat_id in targets:
        try:
            if image_buffer is None:
                ok = send_text(chat_id, "🐙 ظهور الأخطبوط!\n" +
                               f"🐾 اسم الحيوان: {details.get('name', 'غير متوفر')}")
            else:
                image_buffer.seek(0)
                response = session.post(
                    f"{TELEGRAM_API}/sendPhoto",
                    data={"chat_id": chat_id},
                    files={"photo": ("pet-info.jpg", image_buffer, "image/jpeg")},
                    timeout=15,
                )
                response.raise_for_status()
                result = response.json()
                if not result.get("ok"):
                    raise RuntimeError(f"Telegram API error: {result}")
                ok = True
            if ok:
                successes += 1
            else:
                failed.append(chat_id)
        except Exception as exc:
            log.warning("تعذر إرسال بطاقة الحيوان إلى %s: %s", chat_id, exc)
            failed.append(chat_id)
            send_text(chat_id, "🐙 ظهور الأخطبوط!\n" +
                      f"🐾 اسم الحيوان: {details.get('name', 'غير متوفر')}")
    return successes, failed


def notification_targets():
    """القناة هي الوجهة الأساسية؛ المشتركون الحاليون يستمرون باستقبال التنبيهات أيضاً."""
    targets = []
    if TELEGRAM_CHANNEL_ID:
        targets.append(TELEGRAM_CHANNEL_ID)
    targets.extend(list(subscribers))
    # إزالة التكرار مع الحفاظ على ترتيب الوجهات.
    return list(dict.fromkeys(str(target) for target in targets if str(target).strip()))


def broadcast(message, image_url=None):
    if not SITE_ALERTS_ENABLED:
        log.info("SITE_TELEGRAM_SUPPRESSED type=broadcast")
        return 0, []
    successes = 0
    failed = []
    targets = notification_targets()
    if not targets:
        log.error("لا توجد وجهة Telegram محددة لإرسال التنبيهات.")
        return successes, failed
    for chat_id in targets:
        ok = send_photo(chat_id, image_url, message) if image_url else send_text(chat_id, message)
        if ok:
            successes += 1
        else:
            failed.append(chat_id)
    return successes, failed


def broadcast_two_photos(message, egg_image, pet_image):
    if not SITE_ALERTS_ENABLED:
        log.info("SITE_TELEGRAM_SUPPRESSED type=broadcast_two_photos")
        return 0, []
    successes = 0
    failed = []
    targets = notification_targets()
    if not targets:
        log.error("لا توجد وجهة Telegram محددة لإرسال التنبيهات.")
        return successes, failed
    for chat_id in targets:
        # التنبيه النصي أولاً حتى لا يمنع فشل الصور وصول الخبر.
        ok = send_text(chat_id, message)
        if ok:
            successes += 1
        else:
            failed.append(chat_id)

        if egg_image:
            send_photo(chat_id, egg_image, "🥚 صورة البيضة من المصدر")
        if pet_image:
            send_photo(chat_id, pet_image, "🐾 صورة الحيوان من المصدر", small_square=True)
    return successes, failed


# =========================================================
# قراءة سجل البيوض
# =========================================================

def normalize_json_records(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("records", "data", "history", "spawns", "results", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                for nested in ("records", "items", "results", "history"):
                    if isinstance(value.get(nested), list):
                        return value[nested]
    return []


def parse_json_history(data):
    records = []
    for item in normalize_json_records(data):
        if not isinstance(item, dict):
            continue

        name = first_value(item, [
            "pet", "name", "animal", "pet_name", "title", "egg", "egg_name"
        ])
        if isinstance(name, dict):
            name = first_value(name, ["name", "title"])
        if not name:
            continue

        records.append({
            "name": clean_text(name),
            "spawned": clean_text(first_value(
                item, ["spawned", "time", "created_at", "timestamp", "date"]
            ) or "وقت غير متوفر"),
            "url": first_value(item, ["url", "link", "pet_url", "page"]),
            "egg_image": normalize_image_url(first_value(
                item, ["egg_image", "eggImage", "egg_img"]
            )),
            "pet_image": normalize_image_url(first_value(
                item, ["pet_image", "petImage", "image", "image_url", "img"]
            )),
            "rarity": first_value(item, [
                "rarity", "tier", "pet_rarity", "petRarity", "rank"
            ]),
            "biome": first_value(item, ["biome", "zone", "region", "area"]),
            "egg_price": first_value(item, [
                "egg_price", "eggPrice", "price", "cost"
            ]),
            "raw": item,
        })
    return records

def parse_html_history(html, page_url=BASE_URL):
    soup = BeautifulSoup(html, "html.parser")
    records = []

    for row in soup.find_all("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue

        row_text = clean_text(row.get_text(" ", strip=True))
        name = clean_text(cells[0].get_text(" ", strip=True))
        spawned = clean_text(cells[1].get_text(" ", strip=True))

        if not name or name.lower() in {"egg", "pet", "name", "animal"}:
            continue

        link = cells[0].find("a", href=True) or row.find("a", href=True)
        pet_url = urljoin(page_url, link["href"]) if link else None

        images = []
        for img in row.find_all("img"):
            src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
            if src:
                images.append((normalize_image_url(src, page_url), clean_text(img.get("alt", "")).lower()))

        egg_image = next((u for u, alt in images if "egg" in alt), None)
        pet_image = next((u for u, alt in images if "egg" not in alt), None)

        rarity = None
        for key in RARITY_TERMS:
            if any(term in row_text.lower() for term in RARITY_TERMS[key]):
                rarity = key
                break

        records.append({
            "name": name,
            "spawned": spawned or "وقت غير متوفر",
            "url": pet_url,
            "egg_image": egg_image,
            "pet_image": pet_image,
            "rarity": rarity,
            "biome": None,
            "egg_price": None,
            "raw": {
                "row_text": row_text,
                "url": pet_url,
                "pet_image": pet_image,
                "egg_image": egg_image,
                "row_attributes": {
                    str(key): clean_text(value)
                    for key, value in row.attrs.items()
                    if isinstance(value, (str, int, float))
                },
            },
        })
    return records


def get_history():
    # المصدر الأساسي أولاً.
    try:
        response = fetch_response(HISTORY_URL, timeout=10)
        try:
            records = parse_json_history(response.json())
            if records:
                log.info("تمت قراءة %s سجلاً من JSON", len(records))
                return records
        except ValueError:
            pass

        records = parse_html_history(response.text, HISTORY_URL)
        if records:
            log.info("تمت قراءة %s سجلاً من HTML", len(records))
            return records
    except Exception as exc:
        log.warning("تعذر قراءة المصدر الأساسي: %s", exc)

    # المصدر الاحتياطي لا يستخدم إلا إذا فشل الأساسي.
    try:
        response = fetch_response(LIVE_PAGE_URL, timeout=10)
        records = parse_html_history(response.text, LIVE_PAGE_URL)
        log.info("السجلات الاحتياطية: %s", len(records))
        return records
    except Exception as exc:
        log.warning("تعذر المصدر الاحتياطي: %s", exc)
        return []


# Cache pet profile rarity so the live-history poll does not refetch
# the same profile pages on every 10-second cycle.
PET_RARITY_CACHE_FILE = "pet_rarity_cache.json"
PET_RARITY_CACHE_TTL = 24 * 60 * 60


def enrich_history_rarity(records):
    cache = load_json(PET_RARITY_CACHE_FILE, {})
    if not isinstance(cache, dict):
        cache = {}
    now = time.time()
    pending = {}

    for record in records or []:
        if not isinstance(record, dict) or rarity_key(record.get("rarity")):
            continue
        url = clean_text(record.get("url"))
        if not url:
            continue
        entry = cache.get(url)
        if isinstance(entry, dict) and now - float(entry.get("checked_at", 0)) < PET_RARITY_CACHE_TTL:
            if entry.get("rarity"):
                record["rarity"] = entry["rarity"]
            if entry.get("biome") and not record.get("biome"):
                record["biome"] = entry["biome"]
        else:
            pending[url] = None

    def inspect_profile(url):
        try:
            response = session.get(url, timeout=8)
            response.raise_for_status()
            page_text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)
            rarity = extract_rarity_from_text(page_text)
            biome = None
            for candidate in BIOME_SPEEDS:
                if re.search(r"(?<!\w)" + re.escape(candidate) + r"(?!\w)", page_text, re.I):
                    biome = candidate
                    break
            return url, {
                "rarity": rarity,
                "biome": biome,
                "checked_at": now,
            }
        except Exception as exc:
            log.debug("تعذر قراءة تصنيف صفحة الحيوان %s: %s", url, exc)
            return url, {"rarity": None, "biome": None, "checked_at": now}

    if pending:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            for url, result in pool.map(inspect_profile, pending):
                cache[url] = result

    for record in records or []:
        if not isinstance(record, dict) or rarity_key(record.get("rarity")):
            continue
        entry = cache.get(clean_text(record.get("url")), {})
        if entry.get("rarity"):
            record["rarity"] = entry["rarity"]
        if entry.get("biome") and not record.get("biome"):
            record["biome"] = entry["biome"]

    if pending:
        save_json(PET_RARITY_CACHE_FILE, cache)
        divine_count = sum(1 for r in records if isinstance(r, dict)
                           and rarity_key(r.get("rarity")) == "divine")
        log.info("تم إثراء تصنيف السجل من صفحات الحيوانات؛ Divine=%s", divine_count)
    return records


# =========================================================
# تفاصيل الحيوان - لا تؤخر إرسال التنبيه الأساسي
# =========================================================

def extract_rarity_from_text(text):
    low = clean_text(text).lower()
    for key, terms in RARITY_TERMS.items():
        if any(re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", low)
               for term in terms if term.isascii()):
            return key
        if any(term in low for term in terms if not term.isascii()):
            return key
    return None


def get_pet_details(pet, fetch_page=True):
    raw_rarity = pet.get("rarity")
    detected_rarity = rarity_key(raw_rarity) or extract_rarity_from_text(raw_rarity or "")

    details = {
        "name": translate_pet(pet.get("name", "")),
        "rarity": detected_rarity or "غير متوفرة",
        "biome_raw": clean_text(pet.get("biome")),
        "biome": translate_biome(pet.get("biome")),
        "speed": find_biome_speed(pet.get("biome")),
        "egg_price": clean_text(pet.get("egg_price")) or "غير متوفر في المصدر",
        "pet_image": pet.get("pet_image"),
        "egg_image": pet.get("egg_image"),
        "pet_income": "غير متوفر في المصدر",
    }

    if fetch_page and pet.get("url"):
        try:
            page_url = urljoin(BASE_URL, clean_text(pet["url"]))
            soup = fetch_soup(page_url)
            page_text = soup.get_text(" ", strip=True)

            # لا تستخدم قيمة "غير متوفرة" كأنها قيمة مؤكدة.
            if not detected_rarity:
                detected_rarity = extract_rarity_from_text(page_text)
                if detected_rarity:
                    details["rarity"] = detected_rarity

            if not details["pet_image"]:
                image_tag = (
                    soup.find("meta", property="og:image")
                    or soup.find("meta", attrs={"name": "twitter:image"})
                )
                if image_tag and image_tag.get("content"):
                    details["pet_image"] = normalize_image_url(
                        image_tag["content"], page_url
                    )

            if not details["biome_raw"]:
                for biome in BIOME_SPEEDS:
                    if re.search(r"(?<!\w)" + re.escape(biome) + r"(?!\w)", page_text, re.I):
                        details["biome_raw"] = biome
                        details["biome"] = translate_biome(biome)
                        break

            income = re.search(
                r"(?:base income|income)\s*[:\-]?\s*(\$[\d.,]+\s*[KMBT]?/s)",
                page_text, re.I
            )
            if income:
                details["pet_income"] = income.group(1)

            price = re.search(
                r"(?:egg price|price of egg|egg cost|cost to buy egg)"
                r"\s*[:\-]?\s*(\$[\d.,]+\s*[KMBT]?)",
                page_text, re.I
            )
            if price:
                details["egg_price"] = price.group(1)

        except Exception as exc:
            log.warning("تعذر جلب تفاصيل %s: %s", pet.get("name"), exc)

    details["rarity"] = RARITY_AR.get(
        rarity_key(details["rarity"]), clean_text(details["rarity"]) or "غير متوفرة"
    )
    if details["speed"] == "غير متوفر في المصدر":
        details["speed"] = find_biome_speed(details["biome_raw"])
    return details


def record_id(record):
    raw = "|".join([
        clean_text(record.get("name")).lower(),
        clean_text(record.get("spawned")),
        clean_text(record.get("url")),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_octopus(pet_name):
    name = clean_text(pet_name).lower()
    return "octopus" in name or "أخطبوط" in name or "اخطبوط" in name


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


def send_octopus_alert(pet, details):
    # Octopus records come from the website history feed, not Discord.
    # Keep collecting/archive-tracking them, but never send them to Telegram.
    if not SITE_ALERTS_ENABLED:
        log.info("SITE_TELEGRAM_SUPPRESSED type=octopus name=%s", pet.get("name", "unknown"))
        return False
    details["spawned"] = pet.get("spawned", "غير متوفر")
    return broadcast_pet_card(details)


# =========================================================
# فحص البيوض - حفظ كل سجل بعد معالجته لتجنب تكراره
# =========================================================

def check_rare_eggs():
    global egg_state

    records = get_history()
    if records is None:
        records = []

    # The public history endpoint is polled, but it does not expose every egg reset.
    records = enrich_history_rarity(records)
    record_source_poll(records)
    new_divines = record_divine_history(records)
    log.info(
        "DIVINE_TRACKER poll_records=%s detected_divines=%s new_divines=%s",
        len(records),
        sum(1 for r in records if isinstance(r, dict) and rarity_key(r.get("rarity")) == "divine"),
        len(new_divines),
    )
    for divine in new_divines:
        message = (
            "🚨 تم رصد ظهور ديفاين جديد!\n\n"
            f"🥚 الحيوان: {divine.get('name', 'غير معروف')}\n"
            f"📍 المنطقة: {translate_biome(divine.get('biome'))}\n"
            f"🕒 وقت الظهور في المصدر: {divine.get('spawned', 'غير متوفر')}\n"
            f"🛰️ وقت اكتشافه: {divine.get('observed_at', 'غير متوفر')}\n\n"
            "✅ هذا تنبيه رصد من سجل الظهورات، وليس توقعًا.\n"
            "⚠️ قد يكون البلاغ من سيرفر آخر."
        )
        broadcast(message)
        log.info("تم رصد ديفاين جديد: %s | %s", divine.get("name"), divine.get("biome"))

    riyadh_now = datetime.now(timezone(timedelta(hours=3)))
    analysis_minute = riyadh_now.strftime("%Y-%m-%d %H:%M")
    if (event_state.get("divine_last_analysis_minute") != analysis_minute
            or new_divines):
        prediction = analyze_divine_patterns()
        event_state["divine_last_analysis_minute"] = analysis_minute
        save_json(EVENT_STATE_FILE, event_state)
    else:
        prediction = load_json("divine_predictions.json", {})
    sent_predictions = set(event_state.get("divine_prediction_slots", []))
    prediction_key = f"divine-radar-{riyadh_now:%Y%m%d-%H}"
    if (prediction.get("prediction_ready")
            and riyadh_now.hour in prediction.get("top_watch_hours_saudi_time", [])
            and prediction_key not in sent_predictions):
        watch_message = (
            "🔮 رادار الديفاين — نافذة ترقّب إحصائية\n\n"
            f"⏰ الساعة الحالية: {riyadh_now:%I %p} بتوقيت السعودية\n"
            f"📊 السجلات المحللة: {prediction.get('records_with_parseable_spawn_time', 0)}\n"
            "📡 هذه الساعة من أكثر الساعات تكرارًا في السجل المتاح.\n\n"
            "⚠️ هذا تحليل تاريخي وليس موعدًا مؤكدًا أو ضمانًا لنزول ديفاين."
        )
        broadcast(watch_message)
        sent_predictions.add(prediction_key)
        event_state["divine_prediction_slots"] = sorted(sent_predictions)[-500:]
        save_json(EVENT_STATE_FILE, event_state)
        log.info("تم إرسال تنبيه رادار الديفاين: %s", prediction_key)

    if not records:
        log.info("لا توجد سجلات متاحة في هذه الدورة")
        return

    seen = set(egg_state.get("seen", []))
    octopus_seen = set(egg_state.get("seen_octopus", []))
    current_ids = [record_id(r) for r in records]

    if not egg_state.get("initialized"):
        egg_state["seen"] = current_ids[-MAX_SEEN_EGGS:]
        egg_state["initialized"] = True
        for record in records:
            if is_octopus(record.get("name", "")):
                octopus_seen.add(record_id(record))
        egg_state["seen_octopus"] = list(octopus_seen)[-MAX_SEEN_OCTOPUS:]
        save_json(EGG_STATE_FILE, egg_state)
        log.info("تهيئة أولية: تم حفظ %s سجل قديم دون إرسال تنبيهات", len(records))
        return

    new_records = [r for r in records if record_id(r) not in seen]
    log.info("السجلات الجديدة المكتشفة: %s", len(new_records))

    # الأحدث أولاً إذا كان ترتيب المصدر من الأقدم إلى الأحدث.
    for pet in reversed(new_records):
        identifier = record_id(pet)

        # تم إيقاف تنبيهات البيوض النادرة من EGGSLOB؛ مصدرها الآن Discord فقط.
        # نحتفظ بقراءة السجل لاكتشاف الأخطبوط كتنبيه مستقل.
        if is_octopus(pet.get("name", "")) and identifier not in octopus_seen:
            details = get_pet_details(pet, fetch_page=True)
            send_octopus_alert(pet, details)
            octopus_seen.add(identifier)
            log.info("تمت معالجة ظهور الأخطبوط: %s", details["name"])
        # السجل الجديد يسجل بعد انتهاء محاولات التنبيه.
        seen.add(identifier)
        egg_state["seen"] = list(seen)[-MAX_SEEN_EGGS:]
        egg_state["seen_octopus"] = list(octopus_seen)[-MAX_SEEN_OCTOPUS:]
        save_json(EGG_STATE_FILE, egg_state)


# =========================================================
# مؤقت تجدد البيض والأحداث
# =========================================================

def next_egg_reset():
    now = datetime.now(timezone.utc)
    next_minute = ((now.minute // 5) + 1) * 5
    if next_minute >= 60:
        next_time = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    else:
        next_time = now.replace(minute=next_minute, second=0, microsecond=0)
    return next_time, int((next_time - now).total_seconds())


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
    sent = set(event_state.get("sent_slots", []))
    now = utc_now()

    for event in event_slots(now):
        if event["key"] in sent:
            continue
        message = (
            f"{event['title']}\n\n{event['details']}\n\n"
            "⚠️ هذا تذكير بموعد متداول، وليس تأكيداً أن الحدث بدأ في سيرفرك."
        )
        broadcast(message)
        sent.add(event["key"])
        log.info("تم إرسال التذكير: %s", event["key"])

    # تم استبدال تنبيه الساعات الثابتة برادار يعتمد على سجل الظهورات الفعلي.

    event_state["sent_slots"] = list(sent)[-MAX_SENT_EVENT_SLOTS:]
    save_json(EVENT_STATE_FILE, event_state)


def detect_event_status(page_text, names):
    text = page_text.lower()
    for name in names:
        position = text.find(name.lower())
        if position < 0:
            continue
        section = text[max(0, position - 150):position + 600]
        if any(word in section for word in INACTIVE_WORDS):
            return "inactive"
        if any(word in section for word in ACTIVE_WORDS):
            return "active"
    return "unknown"


def check_live_events():
    try:
        soup = fetch_soup(LIVE_PAGE_URL)
        page_text = clean_text(soup.get_text(" ", strip=True))
        old_events = event_state.get("live_events", {})

        for event_key, names in LIVE_EVENT_NAMES.items():
            status = detect_event_status(page_text, names)
            previous = old_events.get(event_key, {})
            old_status = previous.get("status", "unknown")
            title = EVENT_TITLES.get(event_key, event_key)

            if status == "active" and old_status != "active":
                started = utc_now().strftime("%Y-%m-%d %H:%M:%S UTC")
                old_events[event_key] = {
                    "status": "active",
                    "started": started,
                    "last_seen": started,
                }
                broadcast(
                    "🚨 تم رصد إشارة نشاط للحدث!\n\n"
                    f"{title}\n🕒 أول رصد: {started}\n\n"
                    "⚠️ الرصد من صفحة المصدر، وليس اتصالاً مباشراً بسيرفرك."
                )
                log.info("تم رصد حدث: %s", title)

            elif status == "active":
                old_events.setdefault(event_key, {})
                old_events[event_key]["status"] = "active"
                old_events[event_key]["last_seen"] = utc_now().strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )

            elif status == "inactive" and old_status == "active":
                ended = utc_now().strftime("%Y-%m-%d %H:%M:%S UTC")
                old_events[event_key]["status"] = "inactive"
                old_events[event_key]["ended"] = ended
                broadcast(f"✅ انتهى الحدث:\n{title}\n🕒 وقت الرصد: {ended}")

        event_state["live_events"] = old_events
        save_json(EVENT_STATE_FILE, event_state)
    except Exception as exc:
        log.warning("فشل فحص الأحداث الحية: %s", exc)


# =========================================================
# Discord -> Telegram bridge
# =========================================================

def save_discord_seen():
    save_json(DISCORD_STATE_FILE, {"seen_messages": list(discord_seen)[-2000:]})


def extract_discord_alert(message):
    """Build a Telegram-ready alert from Discord text, embeds and image attachments."""
    text_parts = []
    images = []

    if message.content:
        text_parts.append(clean_text(message.content))

    for embed in message.embeds:
        if embed.title:
            text_parts.append(clean_text(embed.title))
        if embed.description:
            text_parts.append(clean_text(embed.description))
        for field in embed.fields:
            field_name = clean_text(field.name)
            field_value = clean_text(field.value)
            if field_name and field_value:
                text_parts.append(f"{field_name}: {field_value}")
            elif field_name:
                text_parts.append(field_name)
            elif field_value:
                text_parts.append(field_value)
        if embed.image and embed.image.url:
            images.append(embed.image.url)
        if embed.thumbnail and embed.thumbnail.url:
            images.append(embed.thumbnail.url)
        if embed.url:
            text_parts.append(embed.url)

    for attachment in message.attachments:
        content_type = (attachment.content_type or "").lower()
        filename = (attachment.filename or "").lower()
        if content_type.startswith("image/") or filename.endswith(
            (".png", ".jpg", ".jpeg", ".webp", ".gif")
        ):
            images.append(attachment.url)

    text = "\n".join(part for part in text_parts if part)
    unique_images = list(dict.fromkeys(images))[:2]
    return text, unique_images


def is_discord_event_alert(text):
    """Event announcements must never be classified as egg-spawn alerts."""
    low = clean_text(text).lower()
    event_terms = (
        "lake flood", "lake flooding", "فيضان البحيرة",
        "alien tidal surge", "tidal surge", "موجة المد",
        "butterfly bloom", "ازدهار الفراشات",
        "cosmic eclipse", "الكسوف الكوني",
        "christmas mines", "christmas elevator", "mine elevator",
        "mine gate", "mining gate", "slick rick",
    )
    return any(term in low for term in event_terms)


def is_lake_flood_spawn_alert(text):
    """Detect the lake-flood announcement that lists possible eggs, not actual spawns."""
    raw = clean_text(text).lower()
    return (
        re.search(r"\bwhere\s*:", raw, re.I) is not None
        and re.search(r"\bflooded\s*:", raw, re.I) is not None
        and re.search(r"possible\s+eggs\s*\(\s*spawn\s+chance\s*\)", raw, re.I) is not None
    )


def looks_like_egg_alert(text):
    """Only classify explicit egg records; event names and generic spawn words are insufficient."""
    raw = clean_text(text)
    if not raw or is_lake_flood_spawn_alert(raw) or is_discord_event_alert(raw):
        return False

    # Source egg alerts have a structured Egg field. A rarity word alone
    # (for example, inside an event description) is not proof of an egg spawn.
    has_egg_field = re.search(r"(?:^|\n|\b)Egg\s*:", raw, re.I) is not None
    has_spawn_fields = (
        re.search(r"\b(?:Location|Spawned|Money|Recommended\s+Speed)\s*:", raw, re.I)
        is not None
    )
    return has_egg_field and has_spawn_fields


def translate_egg_name(value):
    """Translate egg and pet names automatically; preserve source text on failure."""
    name = clean_text(value).strip("*_ ")
    name = re.sub(r"[^\w\s-]", "", name, flags=re.UNICODE).strip()
    known = {
        "general nutcracker": "جنرال كسارة البندق",
        "stag": "الأيل",
        "glacierhorn rhino": "وحيد القرن جليسيهورن",
    }
    if not name:
        return ""
    return known.get(name.lower(), translate_name_to_arabic(name))

def translate_alert_location(value):
    location = clean_text(value).strip("*_ ")
    known = {
        "nutcracker kingdom": "مملكة كسارة البندق",
        "cherry blossom": "أزهار الكرز",
        "tundra": "التندرا",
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
        "titan temple": "معبد العمالقة",
        "angels & demons": "عالم الملائكة والشياطين",
        "enchanted forest": "الغابة المسحورة",
        "alien planet": "كوكب الفضائيين",
        "alien lagoon": "البحيرة الفضائية",
    }
    # Preserve any region name supplied by Discord if it is not in the translation map.
    return known.get(location.lower(), location or "منطقة غير محددة")


def translate_metric(value, per_second=False):
    value = clean_text(value).replace("$", "").replace("~", "")
    match = re.match(r"^([\d.,]+)\s*([KMBT]?)\s*(/s)?$", value, re.I)
    if not match:
        return "غير متوفر"
    number, suffix, _ = match.groups()
    units = {"": "", "K": " ألف", "M": " مليون", "B": " مليار", "T": " تريليون"}
    result = number + units.get(suffix.upper(), "")
    if per_second:
        result += " لكل ثانية"
    return result

def extract_discord_embed_alerts(message):
    """Return one independent (text, images) payload for every Discord embed."""
    payloads = []
    attachment_images = []
    for attachment in message.attachments:
        content_type = (attachment.content_type or "").lower()
        filename = (attachment.filename or "").lower()
        if content_type.startswith("image/") or filename.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
            attachment_images.append(attachment.url)
    for index, embed in enumerate(message.embeds):
        parts = []
        if embed.title:
            parts.append(clean_text(embed.title))
        if embed.description:
            parts.append(clean_text(embed.description))
        for field in embed.fields:
            field_name = clean_text(field.name)
            field_value = clean_text(field.value)
            if field_name and field_value:
                parts.append(f"{field_name}: {field_value}")
            elif field_name:
                parts.append(field_name)
            elif field_value:
                parts.append(field_value)
        if embed.url:
            parts.append(embed.url)

        # The Discord message body may contain the custom egg emoji and the
        # Join Game markdown link outside the embed itself. Include that source
        # text when extracting media/links, without duplicating it in the alert.
        embed_source = "\n".join(parts)
        full_source = "\n".join(
            part for part in (clean_text(message.content), embed_source) if part
        )

        images = []
        # The embed's main image/thumbnail is the animal image.
        if embed.image and embed.image.url:
            images.append(embed.image.url)
        elif embed.thumbnail and embed.thumbnail.url:
            images.append(embed.thumbnail.url)
        elif len(attachment_images) == len(message.embeds):
            images.append(attachment_images[index])

        egg_icons = re.findall(
            r"\[:?([A-Za-z0-9_]*Egg[A-Za-z0-9_]*):?\]\((https?://cdn\.discordapp\.com/emojis/[^)]+)\)",
            full_source,
            re.I,
        )
        # Also support Discord's native custom-emoji markup, which exposes
        # the emoji ID rather than a Markdown CDN link in the raw message.
        for emoji_name, emoji_id in re.findall(
            r"<a?:([A-Za-z0-9_]*Egg[A-Za-z0-9_]*):(\d+)>",
            full_source,
            re.I,
        ):
            egg_icons.append((
                emoji_name,
                f"https://cdn.discordapp.com/emojis/{emoji_id}.webp?size=96&quality=lossless",
            ))
        if egg_icons:
            egg_name_match = re.search(r"\bEgg\s*:\s*([^\n]+)", embed_source, re.I)
            egg_name = clean_text(egg_name_match.group(1)).lower() if egg_name_match else ""
            matching_icons = [
                url for slug, url in egg_icons
                if egg_name and any(
                    token and token in slug.lower().replace("_", " ")
                    for token in re.findall(r"[a-z0-9]+", egg_name)
                )
            ]
            if matching_icons:
                images.append(matching_icons[0])
            elif len(egg_icons) == 1:
                images.append(egg_icons[0][1])
            elif len(egg_icons) == len(message.embeds):
                images.append(egg_icons[index][1])

        # Preserve a direct game URL even when Discord put it in message.content
        # instead of the embed description/fields.
        game_match = re.search(
            r"\bJoin\s+Game\s*:?\s*(?:\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s)]+))",
            full_source,
            re.I,
        )
        game_url = ""
        if game_match:
            game_url = (game_match.group(2) or game_match.group(3) or "").rstrip(".,;")
        elif re.search(r"\bJoin\s+Game\b", full_source, re.I):
            # Some Discord layouts render "Click Here" as a separate embed
            # link/button and put the actual Roblox URL elsewhere in the payload.
            roblox_match = re.search(
                r"https?://(?:www\.)?roblox\.com/[^\s)<>]+",
                full_source,
                re.I,
            )
            if roblox_match:
                game_url = roblox_match.group(0).rstrip(".,;")
        if game_url and game_url not in embed_source:
            parts.append(f"Join Game: [Click Here]({game_url})")

        payload_text = "\n".join(part for part in parts if part)
        if payload_text or images:
            payloads.append((payload_text, list(dict.fromkeys(images))))
    return payloads


def format_discord_egg_alert(raw_text):
    """Read egg spawn fields from Discord and preserve source values faithfully."""
    raw = raw_text or ""

    # Discord commonly formats the direct game URL as a Markdown link:
    # Join Game: [Click Here](https://www.roblox.com/...). Keep the URL
    # before stripping Markdown so Telegram can make the Arabic call-to-action clickable.
    game_match = re.search(
        r"\bJoin\s+Game\s*:?\s*(?:\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s)]+))",
        raw,
        re.I,
    )
    game_url = ""
    if game_match:
        game_url = (game_match.group(2) or game_match.group(3) or "").rstrip(".,;")
    elif re.search(r"\bJoin\s+Game\b", raw, re.I):
        roblox_match = re.search(
            r"https?://(?:www\.)?roblox\.com/[^\s)<>]+",
            raw,
            re.I,
        )
        if roblox_match:
            game_url = roblox_match.group(0).rstrip(".,;")
    text = re.sub(r"<a?:[A-Za-z0-9_]+:\d+>", " ", raw)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text)
    text = text.replace("**", " ").replace("__", " ").replace(chr(96), " ")
    text = re.sub(r"https?://discord\.com/channels/\S+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    labels = (
        r"Hatched Pet|Hatched Animal|Pet Name|Animal Name|Hatched Value|Pet Value|Egg Value|"
        r"Recommended Speed|Appearance Time|Spawn Time|Join Game|"
        r"Egg|Pet|Animal|Name|Rarity|Tier|Location|Biome|Spawned|"
        r"Money|Value|Income|Speed"
    )
    boundary = rf"(?=\s*(?:{labels})\s*:|$)"

    def field(names):
        match = re.search(rf"(?:^|\s)(?:{names})\s*:\s*(.+?){boundary}", text, re.I)
        return clean_text(match.group(1)).strip("*_ ") if match else ""

    egg_value = field(r"Egg")
    pet_name = field(r"Pet Name|Animal Name|Hatched Pet|Hatched Animal|Pet|Animal|Name")
    rarity_text = field(r"Rarity|Tier")

    # Some Discord posts encode the egg rarity directly in the Egg field.
    egg_rarity_key = rarity_key(egg_value)
    if not rarity_text and egg_rarity_key:
        rarity_text = egg_value

    egg_name = "" if egg_rarity_key else egg_value
    if not pet_name and egg_name and not rarity_key(egg_name):
        # Older layouts used Egg as the creature name; keep that source value.
        pet_name = egg_name

    location = field(r"Location|Biome")
    money_raw = field(r"Hatched Value|Pet Value|Egg Value|Value|Money|Income")
    speed_raw = field(r"Recommended Speed|Speed")
    game = game_url or field(r"Join Game")

    money = clean_text(money_raw).replace("~", "") or "غير متوفر"
    speed = clean_text(speed_raw) or "غير متوفرة"
    if money != "غير متوفر":
        money = re.sub(r"^\$", "", money)
        money = re.sub(r"\s*/\s*s$", " لكل ثانية", money, flags=re.I)
    if speed != "غير متوفرة":
        speed = re.sub(r"^\$", "", speed)

    spawned_match = re.search(r"<t:(\d+):[tTRDdFf]>", raw)
    if not spawned_match:
        spawned_match = re.search(
            r"\b(?:Spawned|Spawn Time|Appearance Time)\s*:\s*(\d{9,})",
            text, re.I
        )
    spawned = "غير متوفر"
    if spawned_match:
        try:
            stamp = int(spawned_match.group(1))
            spawned = datetime.fromtimestamp(
                stamp, tz=timezone(timedelta(hours=3))
            ).strftime("%Y/%m/%d - %I:%M:%S %p")
            spawned = spawned.replace("AM", "صباحاً").replace("PM", "مساءً")
        except (ValueError, OverflowError, OSError):
            pass

    # Prefer the explicit rarity field; if the source puts the rarity in the
    # egg title/description instead, recover it from the complete original post.
    rarity_key_value = rarity_key(rarity_text) or rarity_key(raw)
    rarity_labels = {
        "divine": ("✨", "ديفاين"),
        "eternal": ("♾️", "إترنال"),
        "secret": ("🔒", "سيكريت"),
        "rare": ("🥚", "نادرة"),
    }
    emoji, rarity_ar = rarity_labels.get(
        rarity_key_value, ("🥚", "غير محددة")
    )
    heading = (
        f"{emoji} ظهور بيضة {rarity_ar}!"
        if rarity_key_value
        else "🥚 ظهور بيضة جديدة!"
    )

    lines = [
        heading,
        "",
        f"🥚 اسم البيضة: {translate_egg_name(egg_name) if egg_name else 'غير مذكور في المصدر'}",
        f"🐾 اسم الحيوان: {translate_egg_name(pet_name) if pet_name else 'غير مذكور في المصدر'}",
        f"💎 ندرة البيضة: {rarity_ar}",
        f"📍 المنطقة: {translate_alert_location(location)}",
        f"🕒 وقت الظهور: {spawned} بتوقيت السعودية",
        f"💵 قيمة البيضة / الحيوان بعد التفقيس: {money}",
        f"⚡ السرعة المطلوبة: {speed}",
    ]
    if re.match(r"^https?://(?:www\.)?roblox\.com/", game, re.I):
        lines.extend(["", f"🎮 [اضغط هنا للدخول المباشر]({game})"])
    lines.extend(["", "المصدر: عبدالله الحربي"])
    return "\n".join(lines)


def format_lake_flood_spawn_alert(raw_text):
    """Render lake-flood possible-egg odds as a fully Arabic event alert."""
    raw = raw_text or ""

    where_match = re.search(
        r"\bWhere\s*:\s*(.+?)(?=\s+Flooded\s*:|$)", raw, re.I
    )
    where_text = clean_text(where_match.group(1)) if where_match else ""
    location_match = re.match(r"([^()]+)", where_text)
    location_en = clean_text(location_match.group(1)) if location_match else where_text
    biome_match = re.search(r"\(([^,()]+)", where_text)
    biome_en = clean_text(biome_match.group(1)) if biome_match else ""
    speed_match = re.search(r"([\d.,]+\s*[KMBT])\s+Speed", where_text, re.I)
    speed = translate_metric(speed_match.group(1)) if speed_match else "غير محددة"

    location_names = {
        "alien planet": "كوكب الفضائيين",
        "aliens biome": "منطقة الفضائيين",
    }
    location_ar = location_names.get(location_en.lower(), translate_alert_location(location_en))
    biome_ar = location_names.get(biome_en.lower(), translate_alert_location(biome_en)) if biome_en else ""

    flooded_match = re.search(
        r"\bFlooded\s*:\s*(\d{1,2}:\d{2}\s*[AP]M)(?:\s*\(([^)]*)\))?",
        raw, re.I
    )
    if flooded_match:
        flooded_time = flooded_match.group(1).upper()
        flooded_time = re.sub(r"\bAM\b", "صباحاً", flooded_time, flags=re.I)
        flooded_time = re.sub(r"\bPM\b", "مساءً", flooded_time, flags=re.I)
        elapsed = clean_text(flooded_match.group(2))
        if elapsed:
            elapsed = re.sub(r"\bminutes?\s+ago\b", "دقيقة مضت" if elapsed.lower().startswith("1 ") else "دقائق مضت", elapsed, flags=re.I)
            elapsed = re.sub(r"\bhours?\s+ago\b", "ساعة مضت" if elapsed.lower().startswith("1 ") else "ساعات مضت", elapsed, flags=re.I)
            flooded_time += f" ({elapsed})"
    else:
        flooded_time = "غير محدد"

    rarity_ar = {
        "cosmic": "كوني",
        "secret": "سيكريت",
        "eternal": "إترنال",
        "divine": "ديفاين",
    }
    egg_names = {
        "jellynova": "جيلي نوفا",
        "flarefish": "فليرفيش",
        "tideler": "تايدلر",
        "abyssjaw": "أبيس جاو",
        "prismare": "بريزمار",
    }
    # Discord wraps egg names and rarity labels in custom-emoji markdown links.
    odds_text = re.sub(
        r"\[([^\]]+)\]\(https?://[^)]+\)",
        lambda match: match.group(1),
        raw,
    )
    odds_text = odds_text.replace("**", " ").replace("__", " ").replace(chr(96), " ")
    odds_text = re.sub(r"<a?:[A-Za-z0-9_]+:\d+>", " ", odds_text)
    odds_text = re.sub(r"(?<!\w):([A-Za-z][A-Za-z0-9_]*):", r" \1 ", odds_text)
    odds_text = re.sub(r"https?://\S+", " ", odds_text)
    odds_text = re.sub(r"\s+", " ", odds_text)

    rows = re.findall(
        r"\b(Jellynova|Flarefish|Tideler|Abyssjaw|Prismare)\b\s*[·•]\s*"
        r"(Cosmic|Secret|Eternal|Divine)\s*[·•]\s*([\d.]+)\s*%",
        odds_text, re.I
    )
    lines = [
        "🌊 فيضان البحيرة",
        "",
        f"📍 الموقع: {location_ar}",
    ]
    if biome_ar:
        lines.append(f"🗺️ المنطقة الحيوية: {biome_ar}")
    lines.extend([
        f"⚡ السرعة المطلوبة: {speed}",
        f"🕒 وقت الفيضان: {flooded_time}",
        "",
        "🥚 البيوض المحتملة (نسبة الظهور):",
    ])
    for egg_name, rarity, chance in rows:
        name_ar = egg_names.get(egg_name.lower(), egg_name)
        rarity_text = rarity_ar.get(rarity.lower(), rarity)
        line = f"• {name_ar} — {rarity_text} — {chance}%"
        if egg_name.lower() == "prismare":
            income_match = re.search(
                r"\$?([\d.,]+\s*[KMBT])\s*/\s*s",
                odds_text, re.I
            )
            if income_match:
                line += f" — الدخل: {translate_metric(income_match.group(1), per_second=True)}"
        lines.append(line)

    if not rows:
        lines.append("لم ترد قائمة البيوض المحتملة في نص المصدر.")
    lines.extend(["", "المصدر: عبدالله الحربي"])
    return "\n".join(lines)


def format_discord_event_alert(raw_text):
    """Translate Discord event announcements to a consistent Arabic Telegram message."""
    if is_lake_flood_spawn_alert(raw_text):
        return format_lake_flood_spawn_alert(raw_text)
    text = raw_text or ""
    # تحويل طوابع Discord الزمنية إلى توقيت السعودية (UTC+3).
    def local_discord_time(match):
        try:
            stamp = int(match.group(1))
            local = datetime.fromtimestamp(
                stamp, tz=timezone(timedelta(hours=3))
            )
            clock = local.strftime("%I:%M %p")
            clock = clock.replace("AM", "صباحاً").replace("PM", "مساءً")
            return f"{clock} بتوقيت السعودية"
        except (ValueError, OverflowError, OSError):
            return "وقت غير متاح"
    text = re.sub(r"<t:(\d{9,})(?::[tTRDdFf])?>", local_discord_time, text)
    text = re.sub(r"<a?:[A-Za-z0-9_]+:\d+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 - \2", text)
    text = text.replace("**", " ").replace("__", " ").replace(chr(96), " ")
    text = re.sub(r"https?://discord\.com/channels/\S+", " ", text)

    translations = [
        ("Prices scale with your income", "الأسعار تتناسب مع دخلك"),
        ("every player gets their own stock", "لكل لاعب مخزون خاص به"),
        ("250B Speed", "السرعة: 250 مليار"),
        ("Alien Planet", "كوكب الفضائيين"),
        ("Spirit Bloom", "تفتّح الروح"),
        ("Blacklisted", "محظور"),
        ("Fractured", "متصدّع"),
        ("Bat skins", "أشكال المضارب"),
        ("Base skins", "أشكال القواعد"),
        ("Nitro", "نيترو"),
        ("Sells:", "المعروض للبيع:"),
        ("Leaves", "يغادر بعد"),
        ("Click Here", "اضغط هنا"),
        ("Alien Tidal Surge", "موجة المد الفضائية"),
        ("Butterfly Bloom", "ازدهار الفراشات"),
        ("Butterflies are appearing", "بدأ ظهور الفراشات"),
        ("Butterflies will appear", "ستظهر الفراشات"),
        ("Butterfly event", "حدث الفراشات"),
        ("Spawn Time", "وقت الظهور"),
        ("Appearance Time", "وقت الظهور"),
        ("Next Spawn", "الظهور القادم"),
        ("Cosmic Eclipse", "الكسوف الكوني"),
        ("Christmas Mines", "مناجم الكريسماس"),
        ("Christmas Elevator", "مصعد الكريسماس"),
        ("Elevator Opening", "فتح المصعد"),
        ("Mine Elevator", "مصعد المنجم"),
        ("Mining Gate", "بوابة المنجم"),
        ("Mines Gate", "بوابة المنجم"),
        ("Mine Gate", "بوابة المنجم"),
        ("Lake Flooding", "فيضان البحيرة"),
        ("Lake Flood", "فيضان البحيرة"),
        ("Tidal Surge", "موجة المد"),
        ("Slick Rick IS HERE", "💰🤑 سليك ريك – البائع وصل!"),
        ("Slick Rick", "سليك ريك"),
        ("Event Started", "بدأ الحدث"),
        ("Event Ended", "انتهى الحدث"),
        ("has started", "بدأ"),
        ("has ended", "انتهى"),
        ("currently active", "نشط حالياً"),
        ("active now", "نشط الآن"),
        ("starts in", "يبدأ خلال"),
        ("ends in", "ينتهي خلال"),
        ("remaining", "متبقي"),
        ("duration", "المدة"),
        ("location", "المنطقة"),
        ("event", "الحدث"),
        ("time", "الوقت"),
        ("started", "بدأ"),
        ("ended", "انتهى"),
        ("starts", "يبدأ"),
        ("ends", "ينتهي"),
        ("minutes", "دقائق"),
        ("minute", "دقيقة"),
        ("seconds", "ثوانٍ"),
        ("second", "ثانية"),
        ("hours", "ساعات"),
        ("hour", "ساعة"),
        ("server", "السيرفر"),
        ("join game", "رابط دخول اللعبة"),
        ("open now", "مفتوح الآن"),
        ("next", "التالي"),
    ]
    for english, arabic in translations:
        text = re.sub(re.escape(english), arabic, text, flags=re.I)

    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        text = "تم رصد تنبيه حدث جديد من المصدر."
    if "ازدهار الفراشات" in text and not text.startswith("🦋"):
        text = "🦋 ازدهار الفراشات\n\n" + text
    elif not text.startswith(("📢", "🚨", "✅", "🌊", "🦋", "⛏️", "🚪", "🛗", "☄️", "🌌", "🛒")):
        text = "📢 تنبيه حدث جديد\n\n" + text
    text += "\n\nالمصدر: عبد الله الحربي"
    return text

def format_secret_watch_alert(raw_text):
    """Recognize the three requested secret-watch alert types in incoming Discord posts."""
    raw = clean_text(raw_text)
    low = raw.lower()

    open_words = ("open", "opened", "unlock", "unlocked", "available", "دخلت", "فتحت", "فتح")
    castle_words = ("krampus castle", "castle of krampus", "قلعة كرامبوس", "كرامبوس")
    if any(term in low for term in castle_words) and any(word in low for word in open_words):
        return (
            "🏰 تم رصد فتح قلعة كرامبوس!\n\n"
            "📍 الموقع: عالم الكريسماس\n"
            "🔎 الحالة: بلاغ فتح وارد من المصدر المتصل.\n"
            "⏰ وقت الرصد: " + datetime.now(timezone(timedelta(hours=3))).strftime("%Y/%m/%d - %I:%M:%S %p").replace("AM", "صباحاً").replace("PM", "مساءً") +
            " بتوقيت السعودية\n\nالمصدر: عبدالله الحربي"
        )

    boss_context = ("krampus" in low or "كرامبوس" in raw) and any(
        term in low for term in ("boss", "phase", "stage", "defeat", "defeated", "spawn", "زعيم", "مرحلة", "هزم")
    )
    if boss_context:
        stage_match = re.search(r"\b(?:phase|stage)\s*[:#-]?\s*(\d+)\b", raw, re.I)
        stage = ("المرحلة: " + stage_match.group(1)) if stage_match else "المرحلة: لم يحددها المصدر"
        return (
            "👹 تنبيه مواجهة زعيم كرامبوس\n\n"
            "⚔️ تم رصد تحديث متعلق بالزعيم.\n"
            f"📍 الموقع: قلعة كرامبوس\n{stage}\n"
            "⏰ وقت الرصد: " + datetime.now(timezone(timedelta(hours=3))).strftime("%I:%M:%S %p").replace("AM", "صباحاً").replace("PM", "مساءً") +
            " بتوقيت السعودية\n\n⚠️ تفاصيل المرحلة بحسب نص البلاغ الوارد.\nالمصدر: عبدالله الحربي"
        )

    code_match = re.search(
        r"(?:\bcode\b|كود)\s*[:=：-]?\s*([A-Z0-9_-]{3,24})",
        raw, re.I
    )
    secret_gift = any(term in low for term in ("secret gift", "hidden gift", "mystery gift", "هدية سرية", "هدية مخفية"))
    if code_match or secret_gift:
        code = code_match.group(1).upper() if code_match else "لم يُذكر كود في البلاغ"
        return (
            "🎁 تم رصد كود أو هدية سرية جديدة!\n\n"
            f"🎟️ الكود: {code}\n"
            "🎁 المكافأة: تُعرض عند توفر تفاصيل موثوقة.\n"
            "🔎 الحالة: بلاغ جديد من المصدر؛ الصلاحية لم تُؤكد تلقائياً.\n"
            "⏰ وقت الرصد: " + datetime.now(timezone(timedelta(hours=3))).strftime("%I:%M:%S %p").replace("AM", "صباحاً").replace("PM", "مساءً") +
            " بتوقيت السعودية\n\nالمصدر: عبدالله الحربي"
        )
    return None


def send_discord_egg_card(chat_id, image_urls, caption):
    """Send the animal photo and linked egg icon as adjacent 65x65 tiles with one alert."""
    urls = list(dict.fromkeys(url for url in (image_urls or []) if url))[:2]
    if not urls:
        # Even without downloadable images, preserve the hidden clickable game URL.
        fallback_text = caption
        entities = []
        link_match = re.search(r"\[([^\]]+)\]\((https?://[^)]+)\)", fallback_text)
        if link_match:
            visible_text, link_url = link_match.groups()
            prefix = fallback_text[:link_match.start()]
            offset = len(prefix.encode("utf-16-le")) // 2
            entity_length = len(visible_text.encode("utf-16-le")) // 2
            fallback_text = prefix + visible_text + fallback_text[link_match.end():]
            entities.append({
                "type": "text_link", "offset": offset,
                "length": entity_length, "url": link_url
            })
        data = {"chat_id": chat_id, "text": fallback_text}
        if entities:
            data["entities"] = json.dumps(entities, ensure_ascii=False)
        try:
            telegram_call("sendMessage", data=data, timeout=12)
            return True
        except Exception:
            log.exception("تعذر إرسال تنبيه البيضة النصي إلى %s", chat_id)
            return False

    try:
        tile_size = 65
        gap = 4
        tiles = []
        for image_url in urls:
            response = session.get(image_url, timeout=10)
            response.raise_for_status()
            with Image.open(BytesIO(response.content)) as original:
                thumb = ImageOps.contain(
                    original.convert("RGB"), (tile_size, tile_size),
                    method=Image.Resampling.LANCZOS
                )
                tile = Image.new("RGB", (tile_size, tile_size), "#1f2937")
                tile.paste(
                    thumb,
                    ((tile_size - thumb.width) // 2, (tile_size - thumb.height) // 2)
                )
                tiles.append(tile)

        # One compact image strip: each egg/pet thumbnail is exactly 65x65.
        canvas = Image.new(
            "RGB",
            (len(tiles) * tile_size + (len(tiles) - 1) * gap, tile_size),
            "#111827"
        )
        for index, tile in enumerate(tiles):
            canvas.paste(tile, (index * (tile_size + gap), 0))

        buffer = BytesIO()
        canvas.save(buffer, format="JPEG", quality=72, optimize=True)
        buffer.seek(0)
        # Telegram captions do not parse Markdown unless parse_mode is set.
        # Convert our one Markdown text-link into a native text_link entity so
        # the Arabic call-to-action stays clickable without exposing the URL.
        caption_text = caption[:1000]
        caption_entities = []
        link_match = re.search(
            r"\[([^\]]+)\]\((https?://[^)]+)\)",
            caption_text,
        )
        if link_match:
            visible_text, link_url = link_match.groups()
            prefix = caption_text[:link_match.start()]
            offset = len(prefix.encode("utf-16-le")) // 2
            entity_length = len(visible_text.encode("utf-16-le")) // 2
            caption_text = (
                prefix + visible_text + caption_text[link_match.end():]
            )
            caption_entities.append({
                "type": "text_link",
                "offset": offset,
                "length": entity_length,
                "url": link_url,
            })

        send_data = {"chat_id": chat_id, "caption": caption_text}
        if caption_entities:
            send_data["caption_entities"] = json.dumps(caption_entities, ensure_ascii=False)

        response = session.post(
            f"{TELEGRAM_API}/sendPhoto",
            data=send_data,
            files={"photo": ("egg-pet-65px.jpg", buffer, "image/jpeg")},
            timeout=15,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API error: {result}")
        return True
    except Exception as exc:
        log.warning("تعذر إرسال صور البيضة والحيوان المصغرة إلى %s: %s", chat_id, exc)
        # Do not silently discard the clickable game URL on the text fallback.
        fallback_text = caption
        fallback_entities = []
        link_match = re.search(r"\[([^\]]+)\]\((https?://[^)]+)\)", fallback_text)
        if link_match:
            visible_text, link_url = link_match.groups()
            prefix = fallback_text[:link_match.start()]
            offset = len(prefix.encode("utf-16-le")) // 2
            entity_length = len(visible_text.encode("utf-16-le")) // 2
            fallback_text = prefix + visible_text + fallback_text[link_match.end():]
            fallback_entities.append({
                "type": "text_link", "offset": offset,
                "length": entity_length, "url": link_url
            })
        data = {"chat_id": chat_id, "text": fallback_text}
        if fallback_entities:
            data["entities"] = json.dumps(fallback_entities, ensure_ascii=False)
        try:
            telegram_call("sendMessage", data=data, timeout=12)
            return True
        except Exception:
            log.exception("تعذر إرسال نص تنبيه البيضة الاحتياطي إلى %s", chat_id)
            return False


def forward_discord_alert(text, images, is_egg_alert=False, source_event_id=None):
    watch_message = None if is_egg_alert else format_secret_watch_alert(text)
    message = (
        format_discord_egg_alert(text) if is_egg_alert
        else (watch_message or format_discord_event_alert(text))
    )
    targets = notification_targets()
    if not targets:
        log.error("تعذر تحويل تنبيه Discord: لا توجد وجهة Telegram محددة.")
        return 0

    def deliver(chat_id):
        try:
            if is_egg_alert:
                return send_discord_egg_card(chat_id, images, message)

            if "فيضان البحيرة" in message and images:
                return send_photo(chat_id, images[0], message, compact=True)

            if (watch_message or "ازدهار الفراشات" in message or "سليك ريك" in message) and images:
                return send_photo(chat_id, images[0], message, small_square=True)

            ok = send_text(chat_id, message)
            if not is_egg_alert:
                for image_url in images:
                    send_photo(chat_id, image_url, "🖼️ صورة الحدث من المصدر")
            return ok
        except Exception:
            log.exception("فشل إرسال تنبيه Discord إلى %s", chat_id)
            return False

    # إرسال جميع وجهات Telegram بالتوازي حتى لا ينتظر كل مستخدم انتهاء إرسال السابق.
    worker_count = min(20, len(targets))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        results = list(executor.map(deliver, targets))

    successes = sum(1 for result in results if result)
    failed = len(targets) - successes
    if successes:
        # Mirror only alerts that Telegram accepted; this never blocks delivery.
        publish_alert_async(text, message, images, is_egg_alert, source_event_id)
    log.info(
        "Discord alert delivery complete: targets=%s successes=%s failed=%s",
        len(targets), successes, failed
    )
    return successes


def start_discord_bridge():
    global discord_client_thread

    if not ENABLE_DISCORD_BRIDGE:
        log.info("Discord bridge disabled by ENABLE_DISCORD_BRIDGE=false; using Steal a Egg sources only.")
        return

    if not DISCORD_BOT_TOKEN or (not DISCORD_CHANNEL_ID and not DISCORD_SOURCE_AUTHOR_IDS):
        log.error(
            "DISCORD_BRIDGE_NOT_STARTED token_configured=%s channel_configured=%s dm_allowlist_configured=%s",
            bool(DISCORD_BOT_TOKEN),
            bool(DISCORD_CHANNEL_ID),
            bool(DISCORD_SOURCE_AUTHOR_IDS),
        )
        return

    if discord_client_thread and discord_client_thread.is_alive():
        return

    intents = discord.Intents.default()
    intents.guilds = True
    intents.guild_messages = True
    intents.dm_messages = True
    intents.message_content = True

    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        log.info(
            "Discord bridge connected as %s; listening on channel %s",
            client.user,
            DISCORD_CHANNEL_ID,
        )

    @client.event
    async def on_message(message):
        if client.user and message.author.id == client.user.id:
            return

        author_id = str(message.author.id)
        if message.guild:
            # Guild alerts are accepted only from the configured source channel.
            if str(message.channel.id) != DISCORD_CHANNEL_ID:
                return
            if DISCORD_SOURCE_AUTHOR_IDS and author_id not in DISCORD_SOURCE_AUTHOR_IDS:
                return
        else:
            # DMs are private by default: forward only messages from explicitly
            # allowlisted Discord source accounts; never relay arbitrary user DMs.
            if not DISCORD_SOURCE_AUTHOR_IDS or author_id not in DISCORD_SOURCE_AUTHOR_IDS:
                log.info("Discord DM ignored: sender is not in DISCORD_SOURCE_AUTHOR_IDS")
                return

        message_id = str(message.id)
        if message_id in discord_seen:
            return

        text, images = extract_discord_alert(message)
        if not text and not images:
            return

        # Diagnostic only: capture Discord payload structure without logging full URLs.
        safe_preview = re.sub(r"https?://\S+", "[URL]", text)[:700]
        embed_titles = [
            clean_text(embed.title)[:120]
            for embed in message.embeds if embed.title
        ]
        embed_field_names = [
            clean_text(field.name)[:100]
            for embed in message.embeds for field in embed.fields if field.name
        ]
        embed_description_lengths = [
            len(clean_text(embed.description))
            for embed in message.embeds if embed.description
        ]
        attachment_info = [            {
                "filename": clean_text(attachment.filename)[:120],
                "content_type": clean_text(attachment.content_type),
            }
            for attachment in message.attachments
        ]
        log.info(
            "Discord payload diagnostics: message_id=%s content_len=%s embeds=%s "
            "embed_titles=%s embed_fields=%s embed_description_lengths=%s "
            "attachments=%s extracted_text_len=%s images=%s text_preview=%r",
            message_id,
            len(clean_text(message.content)),
            len(message.embeds),
            embed_titles,
            embed_field_names,
            embed_description_lengths,
            attachment_info,
            len(text),
            len(images),
            safe_preview,
        )

        is_egg_alert = looks_like_egg_alert(text)
        alert_type = "egg" if is_egg_alert else "event"
        log.info(
            "Discord %s alert received: message_id=%s author=%s images=%s",
            alert_type,
            message_id,
            message.author,
            len(images),
        )

        # Treat every Discord embed as its own alert. Its text and its own
        # animal image travel together; never merge animals/images from siblings.
        embed_payloads = extract_discord_embed_alerts(message)
        if embed_payloads:
            for embed_index, (embed_text, embed_images) in enumerate(embed_payloads):
                if not embed_text and not embed_images:
                    continue
                embed_is_egg = looks_like_egg_alert(embed_text)
                await __import__("asyncio").to_thread(
                    forward_discord_alert,
                    embed_text,
                    embed_images[:2],
                    embed_is_egg,
                    f"{message_id}:{embed_index}",
                )
        else:
            # Messages without embeds remain a single alert.
            await __import__("asyncio").to_thread(
                forward_discord_alert, text, images[:1], is_egg_alert, message_id
            )
        discord_seen.add(message_id)
        save_discord_seen()

    def run_client():
        try:
            client.run(DISCORD_BOT_TOKEN, log_handler=None)
        except Exception:
            log.exception("Discord bridge stopped unexpectedly")

    discord_client_thread = threading.Thread(
        target=run_client,
        name="discord-bridge",
        daemon=True,
    )
    discord_client_thread.start()
    log.info(
        "DISCORD_BRIDGE_STARTING enabled=%s token_configured=%s channel_configured=%s",
        ENABLE_DISCORD_BRIDGE, bool(DISCORD_BOT_TOKEN), bool(DISCORD_CHANNEL_ID)
    )
    log.info("Discord bridge thread started; approved source-channel alerts and allowlisted DMs enabled.")


# =========================================================
# نصوص المساعدة وأوامر البوت
# =========================================================

def events_help_text():
    next_time, seconds_left = next_egg_reset()
    minutes, seconds = divmod(seconds_left, 60)

    return (
        "📅 جدول متابعة Eggslob\n\n"
        "🥚 تجدد البيض:\n"
        "كل 5 دقائق حسب الجدول المتداول.\n"
        f"⏳ الدورة التالية خلال: {minutes}:{seconds:02d}\n"
        f"🕒 الموعد بتوقيت UTC: {next_time:%H:%M:%S}\n\n"
        "🐙 الأخطبوط: تنبيه مستقل عند ظهوره في سجل الحيوانات.\n\n"
        "⛏️ منجم الكريسماس والمصعد: تذكير عند الدقيقة 00 و30.\n"
        "🚪 بوابة المنجم: متابعة إشارات ظهورها من المصدر.\n"
        "🌌 الكسوف الكوني: تذكير عند الدقيقة 25 و55.\n"
        "🌊 موجة المد الفضائية: متابعة إشارات الحدث من المصدر.\n"
        "🌊 فيضان البحيرة: متابعة إشارات الحدث من المصدر.\n"
        "🦋 ازدهار الفراشات: متابعة إشارات الحدث من المصدر.\n"
        "🛒 حدث سليك ريك: متابعة إشارات الحدث من المصدر.\n\n"
        "⚠️ المواعيد تذكيرات متداولة وليست تأكيداً لبداية الحدث في سيرفرك.\n"
        "⚠️ سجل البيوض قد يجمع بلاغات من عدة سيرفرات."
    )


def handle_updates():
    global offset

    result = telegram_call(
        "getUpdates",
        params={"offset": offset, "timeout": COMMAND_POLL_TIMEOUT},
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
        command = text.split()[0].split("@")[0].lower() if text else ""

        if command == "/start":
            subscribers.add(chat_id)
            save_json(SUBSCRIBERS_FILE, sorted(subscribers))
            send_text(
                chat_id,
                "🥚 أهلاً بك في بوت تنبيهات البيوض!\n\n"
                "✅ تم تفعيل اشتراكك بنجاح.\n\n"
                "🐙 تنبيه ظهور الأخطبوط.\n"
                "🌊 فيضان البحيرة وموجة المد الفضائية.\n"
                "🦋 ازدهار الفراشات.\n"
                "🛒 حدث سليك ريك.\n"
                "⛏️ منجم الكريسماس والمصعد.\n"
                "🚪 بوابة المنجم.\n"
                "🌌 الكسوف الكوني.\n\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"
                "/stop - إيقاف التنبيهات"
            )

        elif command == "/stop":
            subscribers.discard(chat_id)
            save_json(SUBSCRIBERS_FILE, sorted(subscribers))
            send_text(chat_id, "تم إيقاف اشتراكك.\nأرسل /start للعودة.")

        elif command == "/events":
            send_text(chat_id, events_help_text())

        elif command == "/status":
            next_time, left = next_egg_reset()
            live_events = event_state.get("live_events", {})
            active_count = sum(
                1 for item in live_events.values()
                if item.get("status") == "active"
            )
            send_text(
                chat_id,
                "🤖 حالة بوت تنبيهات البيوض\n\n"
                f"🐙 فحص سجل الحيوانات للأخطبوط: كل {EGG_CHECK_INTERVAL} ثوانٍ.\n"
                f"✅ مراقبة الأحداث: كل {EVENT_CHECK_INTERVAL} ثوانٍ.\n"
                f"👥 عدد المشتركين: {len(subscribers)}\n"
                f"🚨 الأحداث النشطة المرصودة: {active_count}\n"
                f"🥚 دورة البيض التالية UTC: {next_time:%H:%M:%S}\n"
                f"⏳ الثواني المتبقية: {left}\n"
                "🌊 مراقبة الأحداث: مفعّلة.\n"
                "🐙 الأخطبوط: مراقبة مفعّلة.\n"
                "🕒 التوقيت: UTC."
            )

        else:
            send_text(
                chat_id,
                "أوامر البوت:\n\n"
                "/start - الاشتراك\n"
                "/events - جدول الأحداث\n"
                "/status - حالة البوت\n"                "/stop - إيقاف التنبيهات"
            )


# =========================================================
# التشغيل الرئيسي
# =========================================================

def main():
    load_storage()
    start_discord_bridge()

    log.info("===================================")
    log.info("🥚 تم تشغيل بوت تنبيهات البيوض - النسخة المحسنة")
    log.info("SITE_ALERTS_ENABLED=%s; website feed is archive-only.", SITE_ALERTS_ENABLED)
    log.info("Discord-to-Telegram bridge requested state: enabled=%s token_configured=%s channel_configured=%s", ENABLE_DISCORD_BRIDGE, bool(DISCORD_BOT_TOKEN), bool(DISCORD_CHANNEL_ID))
    log.info("فحص سجل الحيوانات للأخطبوط فقط: كل %s ثوانٍ", EGG_CHECK_INTERVAL)
    log.info("فحص الأحداث: كل %s ثوانٍ", EVENT_CHECK_INTERVAL)
    log.info("عدد المشتركين: %s", len(subscribers))
    log.info("===================================")

    next_egg_check = 0
    next_event_check = 0

    while True:
        try:
            now = time.monotonic()

            if now >= next_egg_check:
                check_rare_eggs()
                next_egg_check = time.monotonic() + EGG_CHECK_INTERVAL

            if now >= next_event_check:
                check_event_timers()
                check_live_events()
                next_event_check = time.monotonic() + EVENT_CHECK_INTERVAL

            handle_updates()

        except requests.RequestException as exc:
            log.warning("خطأ اتصال: %s", exc)
            time.sleep(2)

        except Exception as exc:
            log.exception("خطأ غير متوقع في التشغيل: %s", exc)
            time.sleep(2)


if __name__ == "__main__":
    main()
