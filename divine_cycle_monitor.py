"""Record source polling observations without pretending they are egg outcomes.

The current live-history endpoint exposes rare-spawn records, not every egg reset.
"""
import json
import os
import divine_database
from datetime import datetime, timezone, timedelta

FILE = os.getenv("DIVINE_CYCLE_FILE", "divine_cycle_observations.json")
RIYADH = timezone(timedelta(hours=3))


def record_source_poll(records):
    now = datetime.now(RIYADH)
    if divine_database.enabled():
        divine_database.initialize_database()
        divine_database.record_source_poll(records, now)
        return

    # Local development fallback only.
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {"polls": []}
    except (OSError, ValueError, TypeError):
        data = {"polls": []}

    minute_key = now.strftime("%Y-%m-%d %H:%M")
    polls = data.setdefault("polls", [])
    if not polls or polls[-1].get("minute") != minute_key:
        polls.append({
            "minute": minute_key,
            "checked_at": now.isoformat(timespec="seconds"),
            "visible_history_rows": len(records or []),
            "note": "source_poll_only_not_a_complete_egg_cycle_result",
        })
        data["polls"] = polls[-10000:]
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, FILE)
