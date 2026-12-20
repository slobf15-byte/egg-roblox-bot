"""Analyze recorded Divine spawn times; predictions are advisory, not guarantees."""
import json
import os
from datetime import datetime, timezone, timedelta

from divine_spawn_tracker import load_divine_history

HISTORY_FILE = os.getenv("DIVINE_HISTORY_FILE", "divine_spawn_history.json")
PREDICTIONS_FILE = os.getenv("DIVINE_PREDICTIONS_FILE", "divine_predictions.json")
CYCLE_FILE = os.getenv("DIVINE_CYCLE_FILE", "divine_cycle_observations.json")
RIYADH = timezone(timedelta(hours=3))


def _parse_spawned(value):
    value = str(value or "").strip()
    if not value or value.lower() == "وقت غير متوفر":
        return None
    candidates = [value, value.replace("Z", "+00:00")]
    for candidate in candidates:
        try:
            dt = datetime.fromisoformat(candidate)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(RIYADH)
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
                "%Y/%m/%d %H:%M:%S", "%Y/%m/%d - %I:%M:%S %p",
                "%d/%m/%Y %H:%M:%S", "%b %d, %Y %H:%M UTC",
                "%d %b %Y %H:%M UTC", "%b %d %Y %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=RIYADH)
        except ValueError:
            continue
    return None


def analyze():
    # PostgreSQL is the durable archive; local JSON is merged as a backup.
    history = load_divine_history()
    events = history.get("events", []) if isinstance(history, dict) else []
    valid = []
    for item in events:
        dt = _parse_spawned(item.get("spawned"))
        if dt:
            valid.append((item, dt))

    counts = {}
    dates = set()
    by_pet = {}
    by_biome = {}
    for item, dt in valid:
        hour = dt.hour
        counts[hour] = counts.get(hour, 0) + 1
        dates.add(dt.date().isoformat())
        pet_name = str(item.get("name") or "غير معروف")
        biome_name = str(item.get("biome") or "غير محددة")
        by_pet[pet_name] = by_pet.get(pet_name, 0) + 1
        by_biome[biome_name] = by_biome.get(biome_name, 0) + 1

    ordered_times = sorted(dt for _, dt in valid)
    intervals_hours = [
        (ordered_times[i] - ordered_times[i - 1]).total_seconds() / 3600
        for i in range(1, len(ordered_times))
    ]
    interval_summary = {
        "count": len(intervals_hours),
        "average_hours": round(sum(intervals_hours) / len(intervals_hours), 2)
        if intervals_hours else None,
        "minimum_hours": round(min(intervals_hours), 2) if intervals_hours else None,
        "maximum_hours": round(max(intervals_hours), 2) if intervals_hours else None,
    }

    total = len(valid)
    # Measure the bot's own collection window from minute-level source polls,
    # not from Divine appearances (which may be sparse).
    poll_times = []
    # Durable polling coverage survives host restarts and redeployments.
    database_url = (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
                    or os.getenv("POSTGRESQL_URL") or os.getenv("PG_DSN") or "").strip()
    if database_url:
        try:
            import psycopg
            with psycopg.connect(database_url, connect_timeout=8) as conn:
                rows = conn.execute(
                    "SELECT checked_at FROM divine_source_polls ORDER BY minute_key"
                ).fetchall()
            for row in rows:
                checked = _parse_spawned(row[0])
                if checked:
                    poll_times.append(checked)
        except Exception:
            pass
    try:
        with open(CYCLE_FILE, "r", encoding="utf-8") as f:
            cycle_data = json.load(f)
        for poll in cycle_data.get("polls", []):
            checked = _parse_spawned(poll.get("checked_at"))
            if checked:
                poll_times.append(checked)
    except (OSError, ValueError, TypeError):
        pass
    poll_times = sorted(set(poll_times))
    observation_span_days = (
        (max(poll_times) - min(poll_times)).total_seconds() / 86400
        if len(poll_times) >= 2 else 0
    )
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    # Wait for a full week of this bot's own collection before enabling predictions.
    enough_data = total >= 5 and len(dates) >= 3 and observation_span_days >= 7
    top_hours = [hour for hour, count in ranked[:4]] if enough_data else []
    result = {
        "updated_at": datetime.now(RIYADH).isoformat(timespec="seconds"),
        "total_divine_records": len(events),
        "records_with_parseable_spawn_time": total,
        "distinct_spawn_dates": len(dates),
        "observation_span_days": round(observation_span_days, 2),
        "hour_counts_saudi_time": {str(h): counts[h] for h in sorted(counts)},
        "divine_counts_by_pet": by_pet,
        "divine_counts_by_biome": by_biome,
        "intervals_between_recorded_divines_hours": interval_summary,
        "top_watch_hours_saudi_time": top_hours,
        "prediction_ready": enough_data,
        "minimum_sample_rule": "at least 5 timed Divine records across at least 3 spawn dates and 7 days of bot-collected observations",
        "warning": "Historical frequency only; does not prove a fixed schedule or guarantee a spawn.",
    }
    tmp = PREDICTIONS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, PREDICTIONS_FILE)
    return result
