"""Adapter interface for connecting a production floor to LossHunter.

Every data source (CSV upload, REST API, MQTT, or a new OPC UA or Modbus
connector) turns its raw readings into plain dictionaries with the same fields
as the CSV templates, then hands them to ``ingest_rows``. Validation, the
safety screen, storage and rejection logging are shared, so a new adapter only
has to read and map data.

To add a source, subclass ``SourceAdapter``, implement ``read`` and run it
with ``run_adapter``. See docs/connect-your-floor.md for a worked example.
"""

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator

from losshunter.db import SessionLocal
from losshunter.ingest.pipeline import IngestSummary, ingest_rows
from losshunter.ingest.schemas import RECORD_MODELS

logger = logging.getLogger("losshunter.adapters")


class SourceAdapter(ABC):
    # Name stored in the source column of every record this adapter writes
    source_name: str = "adapter"

    @abstractmethod
    def read(self) -> Iterable[tuple[str, dict]]:
        """Yields (kind, row) pairs, where kind is events, counts, meter, notes or bills."""

    def close(self) -> None:
        """Releases connections; called once after read() is exhausted."""


def _batches(pairs: Iterable[tuple[str, dict]], size: int) -> Iterator[tuple[str, list[dict]]]:
    # Groups consecutive rows of the same kind into batches
    current_kind = None
    batch: list[dict] = []
    for kind, row in pairs:
        if kind not in RECORD_MODELS:
            logger.warning("Adapter produced unknown kind %r; row skipped", kind)
            continue
        if kind != current_kind or len(batch) >= size:
            if batch:
                yield current_kind, batch
            current_kind, batch = kind, []
        batch.append(row)
    if batch:
        yield current_kind, batch


def run_adapter(adapter: SourceAdapter, batch_size: int = 500) -> list[IngestSummary]:
    # Reads everything from an adapter and pushes it through the shared ingestion pipeline
    summaries = []
    try:
        for kind, rows in _batches(adapter.read(), batch_size):
            with SessionLocal() as db:
                summaries.append(ingest_rows(db, kind, rows, adapter.source_name))
    finally:
        adapter.close()
    return summaries


class ModbusMeterAdapter(SourceAdapter):
    """Template for a Modbus TCP energy meter, one register block per machine.

    ``client`` is any object with ``read_holding_registers(address, count, slave)``
    returning ``.registers`` (pymodbus 3 has this shape). ``register_map`` maps a
    machine code to (slave id, register address). The register is read as a kWh
    total for the last 30-minute interval scaled by ``scale``.
    """

    source_name = "modbus"

    def __init__(self, client, register_map: dict[str, tuple[int, int]], read_at, scale: float = 0.01):
        self.client = client
        self.register_map = register_map
        self.read_at = read_at
        self.scale = scale

    def read(self) -> Iterable[tuple[str, dict]]:
        for machine_code, (slave, address) in self.register_map.items():
            response = self.client.read_holding_registers(address, count=2, slave=slave)
            high, low = response.registers[0], response.registers[1]
            kwh = ((high << 16) + low) * self.scale
            yield "meter", {"machine_code": machine_code, "read_at": self.read_at.isoformat(), "kwh": kwh}


class OpcUaStateAdapter(SourceAdapter):
    """Template for OPC UA machine states.

    ``nodes`` maps a machine code to an object with ``read_value()`` (asyncua's
    sync wrapper has this shape) that returns a dict with ``state``,
    ``reason_code``, ``start_at`` and ``end_at`` for the last finished state.
    """

    source_name = "opcua"

    def __init__(self, nodes: dict):
        self.nodes = nodes

    def read(self) -> Iterable[tuple[str, dict]]:
        for machine_code, node in self.nodes.items():
            value = node.read_value()
            yield "events", {"machine_code": machine_code, **value}
