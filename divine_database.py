"""Durable PostgreSQL storage for Divine spawn observations and source polls.

When DATABASE_URL is configured, database errors are fatal to the tracking call:
we never silently fall back to ephemeral container files.
"""
import json
import os
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
_SCHEMA_READY = False


def enabled():
    return bool(DATABASE_URL)


def _connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(DATABASE_URL, connect_timeout=10)


def initialize_database():
    """Create tables safely and return a compact health snapshot."""
    global _SCHEMA_READY
    if not enabled():
        return {"enabled": False, "reason": "DATABASE_URL missing"}
    if _SCHEMA_READY:
        return {"enabled": True, "schema_ready": True}
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS divine_spawns (
                record_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                rarity TEXT,
                biome TEXT,
                spawned TEXT,
                observed_at TIMESTAMPTZ NOT NULL,
                source TEXT NOT NULL DEFAULT 'live_history',
                raw_json JSONB NOT NULL DEFAULT '{}'::jsonb
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS divine_source_polls (
                minute_key TEXT PRIMARY KEY,
                checked_at TIMESTAMPTZ NOT NULL,
                visible_history_rows INTEGER NOT NULL,
                note TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS divine_prediction_snapshots (
                id BIGSERIAL PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                payload JSONB NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS divine_app_state (
                state_key TEXT PRIMARY KEY,
                state_value TEXT NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        spawn_count = conn.execute("SELECT COUNT(*) FROM divine_spawns").fetchone()[0]
        poll_count = conn.execute("SELECT COUNT(*) FROM divine_source_polls").fetchone()[0]
        latest = conn.execute(
            "SELECT observed_at FROM divine_spawns ORDER BY observed_at DESC LIMIT 1"
        ).fetchone()
    _SCHEMA_READY = True
    return {
        "enabled": True,
        "spawn_records": spawn_count,
        "source_polls": poll_count,
        "latest_observed_at": latest[0].isoformat() if latest else None,
    }


def record_divines(records, is_divine, record_id, clean):
    """Insert observations once. Initial seed is stored silently, later inserts alert."""
    now = datetime.now(timezone.utc)
    newly_inserted = []
    with _connect() as conn:
        seeded = conn.execute(
            "SELECT state_value FROM divine_app_state WHERE state_key = 'divine_seed_initialized'"
        ).fetchone()
        is_seed_run = seeded is None
        # Do not mark initialization complete after an empty/failed source read.
        if is_seed_run and not records:
            return []
        for record in records or []:
            if not isinstance(record, dict) or not is_divine(record):
                continue
            rid = record_id(record)
            raw = record.get("raw") if isinstance(record.get("raw"), dict) else {}
            observed_value = clean(record.get("observed_at")) or now.isoformat()
            try:
                observed_at = datetime.fromisoformat(observed_value.replace("Z", "+00:00"))
                if observed_at.tzinfo is None:
                    observed_at = observed_at.replace(tzinfo=timezone.utc)
            except ValueError:
                observed_at = now
            inserted = conn.execute(
                """
                INSERT INTO divine_spawns
                    (record_id, name, rarity, biome, spawned, observed_at, source, raw_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (record_id) DO NOTHING
                RETURNING record_id
                """,
                (
                    rid,
                    clean(record.get("name")) or "Divine",
                    clean(record.get("rarity")) or "Divine",
                    clean(record.get("biome")) or "غير محددة",
                    clean(record.get("spawned")) or "وقت غير متوفر",
                    observed_at,
                    "live_history",
                    Jsonb(raw),
                ),
            ).fetchone()
            if inserted and not is_seed_run:
                newly_inserted.append({
                    "id": rid,
                    "name": clean(record.get("name")) or "Divine",
                    "rarity": clean(record.get("rarity")) or "Divine",
                    "biome": clean(record.get("biome")) or "غير محددة",
                    "spawned": clean(record.get("spawned")) or "وقت غير متوفر",
                    "observed_at": observed_at.isoformat(timespec="seconds"),
                    "source": "live_history",
                })
        if is_seed_run:
            conn.execute(
                """
                INSERT INTO divine_app_state (state_key, state_value)
                VALUES ('divine_seed_initialized', 'true')
                ON CONFLICT (state_key) DO UPDATE SET
                    state_value = 'true', updated_at = NOW()
                """
            )
    return newly_inserted


def record_source_poll(records, now):
    checked_at = now.astimezone(timezone.utc)
    minute_key = now.strftime("%Y-%m-%d %H:%M")
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO divine_source_polls
                (minute_key, checked_at, visible_history_rows, note)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (minute_key) DO NOTHING
            """,
            (
                minute_key,
                checked_at,
                len(records or []),
                "source_poll_only_not_a_complete_egg_cycle_result",
            ),
        )


def load_observations():
    with _connect() as conn:
        spawns = conn.execute(
            """
            SELECT record_id, name, rarity, biome, spawned, observed_at, source
            FROM divine_spawns ORDER BY observed_at ASC
            """
        ).fetchall()
        polls = conn.execute(
            """
            SELECT minute_key, checked_at, visible_history_rows, note
            FROM divine_source_polls ORDER BY checked_at ASC
            """
        ).fetchall()
    events = [
        {
            "id": row[0], "name": row[1], "rarity": row[2], "biome": row[3],
            "spawned": row[4], "observed_at": row[5].isoformat(), "source": row[6],
        }
        for row in spawns
    ]
    poll_rows = [
        {
            "minute": row[0], "checked_at": row[1].isoformat(),
            "visible_history_rows": row[2], "note": row[3],
        }
        for row in polls
    ]
    return {"events": events}, {"polls": poll_rows}


def database_status():
    return initialize_database()



def save_prediction_snapshot(payload):
    """Keep generated analysis durable as well as reproducible from raw observations."""
    with _connect() as conn:
        conn.execute(
            "INSERT INTO divine_prediction_snapshots (payload) VALUES (%s)",
            (Jsonb(payload),),
        )


def load_latest_prediction_snapshot():
    with _connect() as conn:
        row = conn.execute(
            "SELECT payload FROM divine_prediction_snapshots ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return row[0] if row else None
