import os
import re
import threading
import logging
from datetime import datetime, timezone

import requests

log = logging.getLogger("eggslob.dashboard")

DASHBOARD_INGEST_DEFAULT = (
    "https://eggslob-control-git-feat-eggslob-dashboard-royal-draw.vercel.app/api/ingest"
)

FIELD_LABELS = (
    r"Egg Name|Egg|اسم البيضة|Pet Name|Animal Name|Hatched Pet|Hatched Animal|اسم الحيوان|Pet|Animal|Name|"
    r"Rarity|Tier|Location|Biome|Region|Area|المنطقة|الموقع|Money|Value|Income|Speed|Recommended Speed|"
    r"Join Game|Spawn Time|Appearance Time|Spawned"
)


def _field(raw, names):
    pattern = (
        r"(?:^|\s)(?:" + names + r")\s*:\s*(.*?)"
        r"(?=\s*(?:" + FIELD_LABELS + r")\s*:|$)"
    )
    match = re.search(pattern, raw or "", re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    return re.sub(r"\s+", " ", match.group(1)).strip(" *_")


def _send(raw_text, formatted_text, images, is_egg_alert, source_event_id):
    url = os.getenv("DASHBOARD_INGEST_URL", DASHBOARD_INGEST_DEFAULT).strip()
    token = (
        os.getenv("BOT_INGEST_TOKEN", "")
        or os.getenv("DASHBOARD_INGEST_TOKEN", "")
    ).strip()
    if not url or not token:
        log.info("Dashboard sync skipped: BOT_INGEST_TOKEN is not configured.")
        return

    raw = raw_text or ""
    low = raw.lower()
    rarity = next(
        (value for value in ("Divine", "Eternal", "Secret", "Rare") if value.lower() in low),
        "Unknown",
    )
    egg_name = _field(raw, r"Egg Name|Egg|اسم البيضة") or _field(formatted_text, r"اسم البيضة")
    pet_name = (_field(raw, r"Pet Name|Animal Name|Hatched Pet|Hatched Animal|اسم الحيوان|Pet|Animal|Name")
                or _field(formatted_text, r"اسم الحيوان"))
    location = (_field(raw, r"Location|Biome|Region|Area|المنطقة|الموقع")
                or _field(formatted_text, r"المنطقة|الموقع"))
    income = _field(raw, r"Hatched Value|Pet Value|Egg Value|Value|Money|Income")
    speed = _field(raw, r"Recommended Speed|Speed")
    game_url = _field(raw, r"Join Game")

    stamp = re.search(r"<t:(\d+):[tTRDdFf]>", raw)
    spawn_at = (
        datetime.fromtimestamp(int(stamp.group(1)), timezone.utc).isoformat()
        if stamp else None
    )

    payload = {
        "source_event_id": source_event_id,
        "alert_type": "egg" if is_egg_alert else "event",
        "rarity": rarity if is_egg_alert else "Event",
        "egg_name": egg_name or (
            None if is_egg_alert else (raw.splitlines()[0][:180] if raw else "حدث")
        ),
        "pet_name": pet_name,
        "location": location,
        "income": income,
        "speed": speed,
        "game_url": game_url,
        "image_url": images[0] if images else None,
        # Discord embed.image is the main pet artwork; embed.thumbnail is the egg icon.
        "pet_image": images[0] if images else None,
        "egg_image": images[1] if len(images) > 1 else None,
        "message_text": formatted_text,
        "source_name": "عبدالله الحربي",
        "spawn_at": spawn_at,
        "alert_sent_at": datetime.now(timezone.utc).isoformat(),
        "raw_payload": {"source_text": raw, "images": images or []},
    }

    try:
        response = requests.post(
            url,
            json=payload,
            headers={"Authorization": "Bearer " + token},
            timeout=5,
        )
        if response.status_code >= 400:
            log.warning(
                "Dashboard sync rejected: HTTP %s (event=%s)",
                response.status_code,
                source_event_id,
            )
    except Exception as exc:
        # Dashboard sync must never delay or interrupt Telegram alert delivery.
        log.warning("Dashboard sync failed without affecting Telegram: %s", exc)



def _send_history_record(record):
    """Publish a newly observed StealEgg live-history record to the website."""
    url = os.getenv("DASHBOARD_INGEST_URL", DASHBOARD_INGEST_DEFAULT).strip()
    token = (
        os.getenv("BOT_INGEST_TOKEN", "")
        or os.getenv("DASHBOARD_INGEST_TOKEN", "")
    ).strip()
    if not url or not token:
        log.warning("StealEgg website alerts skipped: dashboard ingest token is not configured.")
        return

    rarity_key = str(record.get("rarity") or "").lower()
    rarity = {"secret": "Secret", "eternal": "Eternal", "divine": "Divine"}.get(rarity_key, "Unknown")
    rarity_ar = {"secret": "سيكريت", "eternal": "إترنال", "divine": "ديفاين"}.get(rarity_key, "نادرة")
    pet_name = str(record.get("pet_name") or "غير معروف").strip()
    egg_name = str(record.get("egg_name") or "غير محددة").strip()
    location = str(record.get("location") or "غير محددة").strip()
    spawned = str(record.get("spawned") or "وقت غير متوفر").strip()
    message = (
        "🚨 تم رصد ظهور بيضة نادرة من المصدر المباشر!\n\n"
        f"🐾 الحيوان: {pet_name}\n"
        f"🥚 البيضة: {egg_name}\n"
        f"💎 الندرة: {rarity_ar}\n"
        f"📍 المنطقة: {location}\n"
        f"⚡ السرعة المطلوبة للمنطقة: {record.get('speed') or 'غير متوفرة في المصدر'}\n"
        f"💰 قيمة الحيوان بعد الفقس: {record.get('income') or 'غير متوفرة في المصدر'}\n"
        f"🥚 حجم البيضة: {record.get('egg_size') or 'غير متوفر في المصدر'}\n"
        f"🕒 وقت الظهور في المصدر: {spawned}\n\n"
        "⚠️ قد يكون البلاغ من سيرفر آخر؛ تحقق من المنطقة داخل اللعبة."
    )
    images = [record.get("pet_image"), record.get("egg_image")]
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    payload = {
        "source_event_id": str(record.get("source_event_id") or ""),
        "alert_type": "egg",
        "rarity": rarity,
        "egg_name": egg_name,
        "pet_name": pet_name,
        "location": location,
        "income": record.get("income"),
        "speed": record.get("speed"),
        "egg_size": record.get("egg_size") or "غير متوفر في المصدر",
        "image_url": record.get("pet_image"),
        "pet_image": record.get("pet_image"),
        "egg_image": record.get("egg_image"),
        "message_text": message,
        "source_name": "StealEgg Live Stock",
        "spawn_at": None,
        "alert_sent_at": datetime.now(timezone.utc).isoformat(),
        "raw_payload": {
            "source": "stealegg_live_history",
            "source_url": record.get("pet_url"),
            "source_text": spawned,
            "pet_image": record.get("pet_image"),
            "egg_image": record.get("egg_image"),
            "income": record.get("income"),
            "speed": record.get("speed"),
            "egg_size": record.get("egg_size"),
            "images": [image for image in images if image],
            "raw": raw,
        },
    }
    try:
        response = requests.post(
            url,
            json=payload,
            headers={"Authorization": "Bearer " + token},
            timeout=8,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            log.warning("StealEgg dashboard ingest rejected record: %s", result.get("error", "unknown"))
        else:
            log.info(
                "StealEgg dashboard alert synced: inserted=%s alert_id=%s pet=%s",
                result.get("inserted"), result.get("alert_id"), pet_name
            )
    except Exception as exc:
        log.warning("StealEgg dashboard alert sync failed: %s", exc)


def publish_history_alert_async(record):
    """Publish live-history alerts without waiting for the dashboard request."""
    thread = threading.Thread(
        target=_send_history_record,
        args=(record,),
        daemon=True,
        name="stealegg-dashboard-alert",
    )
    thread.start()

def publish_alert_async(raw_text, formatted_text, images, is_egg_alert, source_event_id=None):
    thread = threading.Thread(
        target=_send,
        args=(raw_text, formatted_text, images or [], is_egg_alert, source_event_id),
        daemon=True,
    )
    thread.start()
