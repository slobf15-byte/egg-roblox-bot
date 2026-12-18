"""Analyze recorded Divine spawn times; predictions are advisory, not guarantees."""
import json
import os
from datetime import datetime, timezone, timedelta

HISTORY_FILE = os.getenv("DIVINE_HISTORY_FILE", "divine_spawn_history.json")
PREDICTIONS_FILE = os.getenv("DIVINE_PREDICTIONS_FILE", "divine_predictions.json")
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
                "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=RIYADH)
        except ValueError:
            continue
    return None


def analyze():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)
    except (OSError, ValueError, TypeError):
        history = {"events": []}

    events = history.get("events", []) if isinstance(history, dict) else []
    valid = []
    for item in events:
        dt = _parse_spawned(item.get("spawned"))
        if dt:
            valid.append((item, dt))

    counts = {}
    dates = set()
    for item, dt in valid:
        hour = dt.hour
        counts[hour] = counts.get(hour, 0) + 1
        dates.add(dt.date().isoformat())

    total = len(valid)
    observed_dates = []
    for item in events:
        observed = _parse_spawned(item.get("observed_at"))
        if observed:
            observed_dates.append(observed)
    observation_span_days = (
        (max(observed_dates) - min(observed_dates)).total_seconds() / 86400
        if len(observed_dates) >= 2 else 0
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
