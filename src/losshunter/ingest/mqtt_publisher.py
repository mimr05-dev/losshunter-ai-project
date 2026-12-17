import argparse
import csv
import json
import logging
import tempfile
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import paho.mqtt.client as mqtt

from losshunter.config import settings
from losshunter.factory import load_factory
from losshunter.simulator import generate

logger = logging.getLogger("losshunter.mqtt_publisher")


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def publish_day(day: date, seconds_per_slot: float) -> None:
    # Plays one simulated day over MQTT, one 30-minute interval at a time, like live machines
    factory = load_factory()
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        generate(factory, out, start=day, end=day, with_extras=False)
        meter = _rows(out / "meter.csv")
        events = _rows(out / "events.csv")
        counts = _rows(out / "counts.csv")
        notes = _rows(out / "notes.csv") if (out / "notes.csv").exists() else []

    slots: dict[str, list[dict]] = defaultdict(list)
    for row in meter:
        slots[row["read_at"]].append(row)
    events_by_end: dict[str, list[dict]] = defaultdict(list)
    for row in events:
        events_by_end[row["end_at"]].append(row)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="losshunter-demo-publisher")
    if settings.mqtt_username:
        client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=60)
    client.loop_start()
    try:
        for slot in sorted(slots):
            for row in slots[slot]:
                client.publish(f"losshunter/meter/{row['machine_code']}", json.dumps(row), qos=1)
            finished = [row for end, rows in events_by_end.items() if end <= slot for row in rows]
            for row in finished:
                row["planned"] = row["planned"] == "True"
                client.publish(f"losshunter/events/{row['machine_code']}", json.dumps(row), qos=1)
            for end in [end for end in events_by_end if end <= slot]:
                del events_by_end[end]
            logger.info("Published %s readings and %s events for %s", len(slots[slot]), len(finished), slot)
            time.sleep(seconds_per_slot)
        for rows in events_by_end.values():
            for row in rows:
                row["planned"] = row["planned"] == "True"
                client.publish(f"losshunter/events/{row['machine_code']}", json.dumps(row), qos=1)
        client.publish("losshunter/counts", json.dumps(counts), qos=1)
        if notes:
            client.publish("losshunter/notes", json.dumps(notes), qos=1)
        logger.info("Published %s shift counts and %s notes", len(counts), len(notes))
    finally:
        time.sleep(1)
        client.loop_stop()
        client.disconnect()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Publish one simulated day of machine data over MQTT")
    parser.add_argument("--day", default="2026-12-01", help="Day to simulate, YYYY-MM-DD")
    parser.add_argument("--seconds-per-slot", type=float, default=2.0,
                        help="Real seconds between 30-minute intervals")
    args = parser.parse_args()
    publish_day(date.fromisoformat(args.day), args.seconds_per_slot)


if __name__ == "__main__":
    main()
