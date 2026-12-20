"""Persist source polling coverage for the Divine observation window."""
import json
import os
from datetime import datetime, timezone, timedelta

FILE = os.getenv("DIVINE_CYCLE_FILE", "divine_cycle_observations.json")
RIYADH = timezone(timedelta(hours=3))
DATABASE_URL = (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
                or os.getenv("POSTGRESQL_URL") or os.getenv("PG_DSN") or "").strip()


def _is_divine(record):
    if not isinstance(record, dict):
        return False
    raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
    text = " ".join(str(x or "") for x in (
        record.get("rarity"), record.get("name"), raw.get("row_text")
    )).lower()
    return any(term in text for term in ("divine", "ديفاين", "إلهي", "إلهية"))


def record_source_poll(records):
    now = datetime.now(RIYADH)
    minute_key = now.strftime("%Y-%m-%d %H:%M")
    polls = []
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            polls = data.setdefault("polls", [])
    except (OSError, ValueError, TypeError):
        data = {"polls": []}
        polls = data["polls"]

    if not polls or polls[-1].get("minute") != minute_key:
        item = {
            "minute": minute_key,
            "checked_at": now.isoformat(timespec="seconds"),
            "visible_history_rows": len(records or []),
            "divine_rows": sum(1 for row in (records or []) if _is_divine(row)),
            "note": "source_poll_only_not_a_complete_egg_cycle_result",
        }
        polls.append(item)
        data["polls"] = polls[-50000:]
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, FILE)

    # Keep collection coverage after redeploys; one row per minute is sufficient.
    if DATABASE_URL:
        try:
            import psycopg
            with psycopg.connect(DATABASE_URL, connect_timeout=8) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS divine_source_polls (
                        minute_key TEXT PRIMARY KEY,
                        checked_at TEXT NOT NULL,
                        visible_history_rows INTEGER NOT NULL DEFAULT 0,
                        divine_rows INTEGER NOT NULL DEFAULT 0,
                        inserted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                """)
                conn.execute("""
                    INSERT INTO divine_source_polls
                        (minute_key, checked_at, visible_history_rows, divine_rows)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (minute_key) DO UPDATE SET
                        checked_at = EXCLUDED.checked_at,
                        visible_history_rows = EXCLUDED.visible_history_rows,
                        divine_rows = GREATEST(divine_source_polls.divine_rows, EXCLUDED.divine_rows)
                """, (
                    minute_key, now.isoformat(timespec="seconds"), len(records or []),
                    sum(1 for row in (records or []) if _is_divine(row)),
                ))
        except Exception:
            import logging
            logging.getLogger("eggslob.divine").exception("DIVINE_POLL_DB_WRITE_FAILED")
