import json
import logging
import signal
import threading
import time
from collections import defaultdict

import paho.mqtt.client as mqtt

from losshunter.config import settings
from losshunter.db import SessionLocal
from losshunter.ingest.pipeline import ingest_rows
from losshunter.ingest.schemas import RECORD_MODELS

logger = logging.getLogger("losshunter.mqtt")

MAX_PAYLOAD_BYTES = 256 * 1024
FLUSH_SECONDS = 5
FLUSH_ROWS = 500


class MqttIngestor:
    """Subscribes to losshunter/<kind>[/<machine>] and stores messages in batches.

    Each message is a JSON object, or a list of objects, with the same fields as
    the CSV templates. Example: topic losshunter/meter/M2-03 with payload
    {"machine_code": "M2-03", "read_at": "2026-12-01T08:00:00", "kwh": 15.2}
    """

    def __init__(self):
        self.buffer: dict[str, list[dict]] = defaultdict(list)
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="losshunter-ingest")
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, reason_code, properties):
        logger.info("Connected to MQTT %s:%s (%s)", settings.mqtt_host, settings.mqtt_port, reason_code)
        client.subscribe(settings.mqtt_topic, qos=1)

    def on_message(self, client, userdata, message):
        # Parses one message and adds its rows to the buffer for its data type
        parts = message.topic.split("/")
        kind = parts[1] if len(parts) > 1 else ""
        if kind not in RECORD_MODELS:
            logger.warning("Ignored message on unknown topic %s", message.topic)
            return
        if len(message.payload) > MAX_PAYLOAD_BYTES:
            logger.warning("Ignored oversized message (%s bytes) on %s", len(message.payload), message.topic)
            return
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Ignored message that is not valid JSON on %s", message.topic)
            return
        rows = payload if isinstance(payload, list) else [payload]
        rows = [row for row in rows if isinstance(row, dict)]
        with self.lock:
            self.buffer[kind].extend(rows)
            full = len(self.buffer[kind]) >= FLUSH_ROWS
        if full:
            self.flush()

    def flush(self) -> None:
        # Sends buffered rows through the shared ingestion pipeline
        with self.lock:
            pending = {kind: rows for kind, rows in self.buffer.items() if rows}
            self.buffer = defaultdict(list)
        for kind, rows in pending.items():
            try:
                with SessionLocal() as db:
                    summary = ingest_rows(db, kind, rows, "mqtt")
                logger.info("MQTT %s: %s inserted, %s rejected", kind, summary.inserted, summary.rejected)
            except Exception:
                logger.exception("Failed to store %s MQTT rows", len(rows))

    def run(self) -> None:
        self.client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=60)
        self.client.loop_start()
        try:
            while not self.stopping.is_set():
                self.stopping.wait(FLUSH_SECONDS)
                self.flush()
        finally:
            self.client.loop_stop()
            self.client.disconnect()
            self.flush()

    def stop(self, *_args) -> None:
        self.stopping.set()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ingestor = MqttIngestor()
    signal.signal(signal.SIGINT, ingestor.stop)
    signal.signal(signal.SIGTERM, ingestor.stop)
    while not ingestor.stopping.is_set():
        try:
            ingestor.run()
        except OSError as exc:
            logger.warning("MQTT broker not reachable (%s); retrying in 10 seconds", exc)
            time.sleep(10)


if __name__ == "__main__":
    main()
