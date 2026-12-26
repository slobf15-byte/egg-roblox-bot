"""Track Divine spawns in local JSON and PostgreSQL.

PostgreSQL is the durable archive. Existing JSON history is retained and
automatically backfilled into PostgreSQL whenever the tracker runs.
"""
import hashlib
import json
import logging
import os
import requests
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
_SITE_SYNC_WARNED = False
SITE_INGEST_URL = os.getenv(
    "DASHBOARD_DIVINE_INGEST_URL",
    "https://eggslob-control-git-feat-eggslob-dashboard-royal-draw.vercel.app/api/divine/ingest",
).strip()


def _persist_site_archive(data):
    """Send unsynced Divine-only records to the website archive; never sends Telegram."""
    global _SITE_SYNC_WARNED
    token = (
        os.getenv("BOT_INGEST_TOKEN", "")
        or os.getenv("DASHBOARD_INGEST_TOKEN", "")
    ).strip()
    if not token or not SITE_INGEST_URL:
        if not _SITE_SYNC_WARNED:
            log.error(
                "Website Divine archive sync is not configured: set BOT_INGEST_TOKEN "
                "on the bot host (same secret as the website)."
            )
            _SITE_SYNC_WARNED = True
        return 0

    synced = 0
    changed = False
    for item in data.get("events", []):
        if not isinstance(item, dict) or item.get("site_synced_at"):
            continue
        payload = {
            "source_event_id": str(item.get("id") or ""),
            "divine_name": _clean(item.get("name")) or "Divine",
            "rarity": _clean(item.get("rarity")) or "Divine",
            "location": _clean(item.get("biome")) or None,
            "spawn_time": _clean(item.get("spawned")) or None,
            "observed_at": _clean(item.get("observed_at")) or None,
            "source_name": "Eggslob Divine Tracker",
            "source_url": _clean(item.get("url")) or None,
            "pet_image": _clean(item.get("pet_image")) or None,
            "egg_image": _clean(item.get("egg_image")) or None,
            "raw_payload": {
                "source": item.get("source") or "live_history",
                "raw": item.get("raw") if isinstance(item.get("raw"), dict) else {},
            },
        }
        if not payload["source_event_id"]:
            continue
        try:
            response = requests.post(
                SITE_INGEST_URL,
                json=payload,
                headers={"Authorization": "Bearer " + token},
                timeout=6,
            )
            response.raise_for_status()
            result = response.json()
            if result.get("ok"):
                item["site_synced_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                changed = True
                synced += 1
            else:
                log.warning(
                    "Website Divine archive rejected record: %s",
                    result.get("error", "unknown_error"),
                )
        except Exception as exc:
            # Keep the local JSON backup pending; the next poll retries it.
            log.warning("Website Divine archive sync failed; will retry: %s", exc)

    if changed:
        _save(data)
    if synced:
        log.info("Website Divine archive sync complete; records synced=%s", synced)
    return synced


def _clean(value):
    return " ".join(str(value or "").split()).strip()


def _is_divine(record):
    rarity = _clean(record.get("rarity")).lower()
    name = _clean(record.get("name")).lower()
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    row_text = _clean(raw.get("row_text")).lower()
    source_text = " ".join(
        _clean(raw.get(key)) for key in
        ("source", "method", "obtain", "obtained_from", "category", "type", "origin")
    ).lower()
    excluded = ("fish", "fishing", "صيد", "دمج", "fusion", "fuse",
                "event", "حدث", "gift", "هدية", "trade", "تداول", "shop", "متجر")
    if any(term in source_text for term in excluded):
        return False
    return (any(x in rarity or x in row_text for x in ("divine", "إلهي", "إلهية", "ديفاين"))
            or any(x in name for x in ("divine", "ديفاين")))


def _record_id(record):
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    for key in ("id", "spawn_id", "record_id", "uuid"):
        if raw.get(key) not in (None, ""):
            return str(raw[key])
    attrs = raw.get("row_attributes") if isinstance(raw.get("row_attributes"), dict) else {}
    for key in ("data-id", "id", "data-spawn-id", "data-record-id"):
        if attrs.get(key) not in (None, ""):
            return str(attrs[key])
    # Stable fingerprint: exclude image URLs and changing presentation attributes.
    payload = "|".join((
        _clean(record.get("name")).casefold(),
        _clean(record.get("spawned")),
        _clean(record.get("biome")).casefold(),
        _clean(record.get("url")).casefold(),
        _clean(raw.get("row_text")).casefold(),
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
                        pet_image TEXT,
                        egg_image TEXT,
                        source_url TEXT,
                        raw_record TEXT
                    )
                """)
                # Safe migrations retain all historical rows.
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS pet_image TEXT")
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS egg_image TEXT")
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS source_url TEXT")
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS raw_record TEXT")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_divine_observed_at ON divine_spawn_history (observed_at)")
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_divine_spawned
                    ON divine_spawn_history (spawned)
                """)
                _SCHEMA_READY = True

            for item in events:
                conn.execute("""
                    INSERT INTO divine_spawn_history
                        (id, name, rarity, biome, spawned, observed_at, source, pet_image, egg_image, source_url, raw_record)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        pet_image = COALESCE(NULLIF(divine_spawn_history.pet_image, ''), EXCLUDED.pet_image),
                        egg_image = COALESCE(NULLIF(divine_spawn_history.egg_image, ''), EXCLUDED.egg_image),
                        source_url = COALESCE(NULLIF(divine_spawn_history.source_url, ''), EXCLUDED.source_url),
                        raw_record = COALESCE(NULLIF(divine_spawn_history.raw_record, ''), EXCLUDED.raw_record),
                        biome = CASE WHEN divine_spawn_history.biome IN ('', 'غير محددة')
                                     THEN EXCLUDED.biome ELSE divine_spawn_history.biome END
                """, (
                    str(item.get("id", "")),
                    _clean(item.get("name")) or "Divine",
                    _clean(item.get("rarity")) or "Divine",
                    _clean(item.get("biome")) or "غير محددة",
                    _clean(item.get("spawned")) or "وقت غير متوفر",
                    _clean(item.get("observed_at")) or datetime.now(RIYADH).isoformat(timespec="seconds"),
                    _clean(item.get("source")) or "live_history",
                    _clean(item.get("pet_image")) or None,
                    _clean(item.get("egg_image")) or None,
                    _clean(item.get("url")) or None,
                    json.dumps(item.get("raw", {}), ensure_ascii=False, default=str),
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
    # Local files may disappear on redeploy; consult the durable archive before alerting.
    if _DATABASE_URL:
        try:
            import psycopg
            with psycopg.connect(_DATABASE_URL, connect_timeout=8) as conn:
                ids = conn.execute("SELECT id FROM divine_spawn_history").fetchall()
            known.update(str(row[0]) for row in ids)
        except Exception:
            # First startup may not have created the table yet; the normal
            # PostgreSQL sync below creates it and reports any real write failure.
            pass
    changed = not data["initialized"]
    divines = [r for r in (records or []) if isinstance(r, dict) and _is_divine(r)]
    newly_observed = []
    # When the archive is first populated, seed the currently visible history
    # silently; only later newly appearing Divine records are treated as new.
    silent_seed = not known

    for record in divines:
        rid = _record_id(record)
        raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
        if rid in known:
            # Enrich a previously recorded spawn when the source reveals more metadata later.
            for old in data["events"]:
                if str(old.get("id")) == rid:
                    for key in ("pet_image", "egg_image", "url"):
                        if not old.get(key) and record.get(key):
                            old[key] = record.get(key)
                            changed = True
                    if old.get("biome") in ("", None, "غير محددة") and record.get("biome"):
                        old["biome"] = _clean(record.get("biome"))
                        changed = True
                    break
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
            "egg_image": _clean(record.get("egg_image")) or None,
            "url": _clean(record.get("url")) or None,
            "raw": raw,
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
    _persist_site_archive(data)
    return newly_observed


def load_divine_history():
    """Load from PostgreSQL (durable source) and merge any local backup rows."""
    local = _load().get("events", [])
    remote = []
    if _DATABASE_URL:
        try:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(_DATABASE_URL, connect_timeout=8, row_factory=dict_row) as conn:
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS egg_image TEXT")
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS source_url TEXT")
                conn.execute("ALTER TABLE divine_spawn_history ADD COLUMN IF NOT EXISTS raw_record TEXT")
                rows = conn.execute("""
                    SELECT id,name,rarity,biome,spawned,observed_at,source,
                           pet_image,egg_image,source_url,raw_record
                    FROM divine_spawn_history ORDER BY observed_at ASC
                """).fetchall()
            for row in rows:
                try:
                    raw = json.loads(row.get("raw_record") or "{}")
                except (ValueError, TypeError):
                    raw = {}
                remote.append({
                    "id": row["id"], "name": row["name"], "rarity": row["rarity"],
                    "biome": row["biome"], "spawned": row["spawned"],
                    "observed_at": row["observed_at"], "source": row["source"],
                    "pet_image": row.get("pet_image"), "egg_image": row.get("egg_image"),
                    "url": row.get("source_url"), "raw": raw,
                })
        except Exception:
            log.exception("PostgreSQL Divine archive read failed; using local JSON backup")
    merged = {}
    for item in list(local) + remote:
        if isinstance(item, dict) and item.get("id"):
            merged[str(item["id"])] = item
    return {"initialized": True, "events": sorted(
        merged.values(), key=lambda item: str(item.get("observed_at") or "")
    ), "last_source_poll": None}
