"""Track observed natural Divine entries from the public live-history feed.

Important: this feed is a rare-spawn history, not a complete log of every egg
reset. This module never invents failed cycles or claims to see private server state.
"""
import hashlib
import json
import os
import divine_database
from datetime import datetime, timezone, timedelta

HISTORY_FILE = os.getenv("DIVINE_HISTORY_FILE", "divine_spawn_history.json")
RIYADH = timezone(timedelta(hours=3))


def _clean(value):
    return " ".join(str(value or "").split()).strip()


def _is_divine(record):
    rarity = _clean(record.get("rarity")).lower()
    name = _clean(record.get("name")).lower()
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    source_text = " ".join(
        _clean(raw.get(key)) for key in
        ("source", "method", "obtain", "obtained_from", "category", "type", "origin")
    ).lower()
    excluded = ("fish", "fishing", "صيد", "دمج", "fusion", "fuse",
                "event", "حدث", "gift", "هدية", "trade", "تداول", "shop", "متجر")
    if any(term in source_text for term in excluded):
        return False
    return any(x in rarity for x in ("divine", "إلهي", "إلهية", "ديفاين")) or any(
        x in name for x in ("divine", "ديفاين")
    )


def _record_id(record):
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    for key in ("id", "spawn_id", "record_id", "uuid"):
        if raw.get(key) not in (None, ""):
            return str(raw[key])
    payload = "|".join((
        _clean(record.get("name")),
        _clean(record.get("spawned")),
        _clean(record.get("biome")),
    ))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            data.setdefault("initialized", False)
            data.setdefault("events", [])
            data.setdefault("last_source_poll", None)
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"initialized": False, "events": [], "last_source_poll": None}


def _save(data):
    tmp = HISTORY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, HISTORY_FILE)


def record_divine_history(records):
    """Persist Divine records in PostgreSQL when configured; JSON is local-dev fallback."""
    if divine_database.enabled():
        divine_database.initialize_database()
        return divine_database.record_divines(records, _is_divine, _record_id, _clean)

    # Local development fallback only. On hosting, DATABASE_URL errors never fall back.
    data = _load()
    known = {str(x.get("id")) for x in data["events"]}
    changed = not data["initialized"]
    divines = [r for r in (records or []) if isinstance(r, dict) and _is_divine(r)]
    newly_observed = []

    for record in divines:
        rid = _record_id(record)
        if rid in known:
            continue
        item = {
            "id": rid,
            "name": _clean(record.get("name")) or "Divine",
            "rarity": _clean(record.get("rarity")) or "Divine",
            "biome": _clean(record.get("biome")) or "غير محددة",
            "spawned": _clean(record.get("spawned")) or "وقت غير متوفر",
            "observed_at": datetime.now(RIYADH).isoformat(timespec="seconds"),
            "source": "live_history",
        }
        data["events"].append(item)
        changed = True
        known.add(rid)
        if data["initialized"]:
            newly_observed.append(item)

    data["initialized"] = True
    data["events"] = data["events"][-10000:]
    if changed:
        _save(data)
    return newly_observed

def load_divine_history():
    if divine_database.enabled():
        divine_database.initialize_database()
        history, _ = divine_database.load_observations()
        return {"initialized": True, **history}
    return _load()
