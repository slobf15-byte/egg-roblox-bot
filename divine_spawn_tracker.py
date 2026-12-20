"""Track Divine spawns in local JSON and PostgreSQL.

PostgreSQL is the durable archive. Existing JSON history is retained and
automatically backfilled into PostgreSQL whenever the tracker runs.
"""
import hashlib
import json
import logging
import os
from datetime import datetime, timezone, timedelta

HISTORY_FILE = os.getenv("DIVINE_HISTORY_FILE", "divine_spawn_history.json")
RIYADH = timezone(timedelta(hours=3))
log = logging.getLogger("eggslob.divine")

_DATABASE_URL = (
    os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or os.getenv("POSTGRESQL_URL")
    or os.getenv("PG_DSN")
    or ""
).strip()
_SCHEMA_READY = False
_MISSING_DSN_WARNED = False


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
    raw_identity = "|".join((
        _clean(raw.get("row_text")),
        _clean(raw.get("url")),
        _clean(raw.get("pet_image")),
        _clean(raw.get("egg_image")),
        json.dumps(raw.get("row_attributes", {}), ensure_ascii=False, sort_keys=True),
    ))
    payload = "|".join((
        _clean(record.get("name")),
        _clean(record.get("spawned")),
        _clean(record.get("biome")),
        _clean(record.get("url")),
        _clean(record.get("pet_image")),
        raw_identity,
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


def _persist_postgres(events):
    """Create the archive table if needed and idempotently backfill all JSON rows."""
    global _SCHEMA_READY, _MISSING_DSN_WARNED

    if not _DATABASE_URL:
        if not _MISSING_DSN_WARNED:
            log.error(
                "PostgreSQL is NOT connected: set DATABASE_URL (or POSTGRES_URL) "
                "in the bot host. Divine history is currently only in local JSON."
            )
            _MISSING_DSN_WARNED = True
        return False

    try:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(_DATABASE_URL, connect_timeout=8, row_factory=dict_row) as conn:
            if not _SCHEMA_READY:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS divine_spawn_history (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        rarity TEXT NOT NULL,
                        biome TEXT NOT NULL,
                        spawned TEXT NOT NULL,
                        observed_at TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT 'live_history',
                        inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        pet_image TEXT
                    )
                """)
                # Safe migration for databases created by older bot versions.
                conn.execute("""
                    ALTER TABLE divine_spawn_history
                    ADD COLUMN IF NOT EXISTS pet_image TEXT
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_divine_spawned
                    ON divine_spawn_history (spawned)
                """)
                _SCHEMA_READY = True

            for item in events:
                conn.execute("""
                    INSERT INTO divine_spawn_history
                        (id, name, rarity, biome, spawned, observed_at, source, pet_image)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        pet_image = COALESCE(
                            NULLIF(divine_spawn_history.pet_image, ''),
                            EXCLUDED.pet_image
                        )
                """, (
                    str(item.get("id", "")),
                    _clean(item.get("name")) or "Divine",
                    _clean(item.get("rarity")) or "Divine",
                    _clean(item.get("biome")) or "غير محددة",
                    _clean(item.get("spawned")) or "وقت غير متوفر",
                    _clean(item.get("observed_at")) or datetime.now(RIYADH).isoformat(timespec="seconds"),
                    _clean(item.get("source")) or "live_history",
                    _clean(item.get("pet_image")) or None,
                ))
        log.info("PostgreSQL Divine archive sync complete; JSON rows checked=%s", len(events))
        return True
    except Exception:
        log.exception("PostgreSQL Divine archive write failed; JSON backup remains available")
        return False


def record_divine_history(records):
    """Persist Divine records; first run seeds old rows without sending alerts."""
    data = _load()
    known = {str(x.get("id")) for x in data["events"]}
    changed = not data["initialized"]
    divines = [r for r in (records or []) if isinstance(r, dict) and _is_divine(r)]
    newly_observed = []
    # When the archive is first populated, seed the currently visible history
    # silently; only later newly appearing Divine records are treated as new.
    silent_seed = not data["events"]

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
            "pet_image": _clean(record.get("pet_image")) or None,
        }
        data["events"].append(item)
        changed = True
        known.add(rid)
        if data["initialized"] and not silent_seed:
            newly_observed.append(item)

    data["initialized"] = True
    data["events"] = data["events"][-10000:]
    if changed:
        _save(data)

    # This also migrates records collected before PostgreSQL was configured.
    _persist_postgres(data["events"])
    return newly_observed


def load_divine_history():
    return _load()
