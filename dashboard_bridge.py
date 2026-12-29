import os
import re
import threading
import logging
from datetime import datetime, timezone

import requests

log = logging.getLogger("eggslob.dashboard")

DASHBOARD_INGEST_DEFAULT = (
    "https://eggslob-control-royal-draw.vercel.app/api/ingest"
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
    game_match = re.search(r"\bJoin\s+Game\b.*?(?:\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s)]+))", raw, re.I)
    if not game_match:
        game_match = re.search(r"\[[^\]]+\]\((https?://[^)\s]+)\)", formatted_text or "", re.I)
    game_url = (
        (game_match.group(2) or game_match.group(3)).rstrip(".,;")
        if game_match and (game_match.group(2) or game_match.group(3))
        else (game_match.group(1).rstrip(".,;") if game_match and game_match.lastindex == 1 else _field(raw, r"Join Game"))
    )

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



def publish_alert_async(raw_text, formatted_text, images, is_egg_alert, source_event_id=None):
    thread = threading.Thread(
        target=_send,
        args=(raw_text, formatted_text, images or [], is_egg_alert, source_event_id),
        daemon=True,
    )
    thread.start()
