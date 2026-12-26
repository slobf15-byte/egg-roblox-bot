import os
import re
import threading
from datetime import datetime, timezone
import requests

def _field(raw, names):
    labels = r"Egg|Pet Name|Animal Name|Pet|Animal|Name|Rarity|Tier|Location|Biome|Money|Value|Income|Speed|Recommended Speed|Join Game|Spawn Time|Appearance Time|Spawned"
    m = re.search(r"(?:^|\\s)(?:" + names + r")\\s*:\\s*(.+?)(?=\\s*(?:" + labels + r")\\s*:|$)", raw or "", re.I)
    return re.sub(r"\\s+", " ", m.group(1)).strip(" *_") if m else None

def _send(raw_text, formatted_text, images, is_egg_alert, source_event_id):
    url = os.getenv("DASHBOARD_INGEST_URL", "").strip()
    token = os.getenv("DASHBOARD_INGEST_TOKEN", "").strip()
    if not url or not token:
        return
    raw = raw_text or ""
    low = raw.lower()
    rarity = next((x for x in ("Divine", "Eternal", "Secret", "Rare") if x.lower() in low), "Unknown")
    egg_name = _field(raw, r"Egg")
    pet_name = _field(raw, r"Pet Name|Animal Name|Hatched Pet|Hatched Animal|Pet|Animal|Name")
    location = _field(raw, r"Location|Biome")
    income = _field(raw, r"Hatched Value|Pet Value|Egg Value|Value|Money|Income")
    speed = _field(raw, r"Recommended Speed|Speed")
    game_url = _field(raw, r"Join Game")
    stamp = re.search(r"<t:(\\d+):[tTRDdFf]>", raw)
    spawn_at = datetime.fromtimestamp(int(stamp.group(1)), timezone.utc).isoformat() if stamp else None
    payload = {
        "source_event_id": source_event_id,
        "alert_type": "egg" if is_egg_alert else "event",
        "rarity": rarity if is_egg_alert else "Event",
        "egg_name": egg_name or (None if is_egg_alert else (raw.splitlines()[0][:180] if raw else "حدث")),
        "pet_name": pet_name,
        "location": location,
        "income": income,
        "speed": speed,
        "game_url": game_url,
        "image_url": images[0] if images else None,
        "message_text": formatted_text,
        "source_name": "عبدالله الحربي",
        "spawn_at": spawn_at,
        "alert_sent_at": datetime.now(timezone.utc).isoformat(),
        "raw_payload": {"source_text": raw, "images": images or []}
    }
    try:
        requests.post(url, json=payload, headers={"Authorization": "Bearer " + token}, timeout=5)
    except Exception:
        # Dashboard sync must never delay or interrupt Telegram alert delivery.
        pass

def publish_alert_async(raw_text, formatted_text, images, is_egg_alert, source_event_id=None):
    t = threading.Thread(target=_send, args=(raw_text, formatted_text, images or [], is_egg_alert, source_event_id), daemon=True)
    t.start()
