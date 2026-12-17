# Connect your production floor

LossHunter needs four kinds of data, plus monthly bills. Every source goes through the same pipeline: **validation** (impossible values are rejected and written to `data/rejected/<date>.jsonl`), the **safety screen** for free text, then storage. Re-sending the same record is harmless, because duplicates are skipped.

| Data | Fields | How often |
|---|---|---|
| `events` | `machine_code, start_at, end_at, state, reason_code, planned` | When a machine changes state |
| `counts` | `machine_code, shift_date, shift_code, total_count, scrap_count` | End of each shift |
| `meter` | `machine_code, read_at, kwh` | Every 30 minutes (`read_at` = start of the interval, on :00 or :30) |
| `notes` | `line_code, machine_code, shift_date, shift_code, author, text` | Whenever operators write them |
| `bills` | `period (YYYY-MM), kwh, amount_rm, max_demand_kw, raw_text` | Monthly; or upload a photo of the bill |

`state` is `run`, `stop`, `changeover`, `idle` or `off`. `reason_code` is an alarm code from `factory.yaml` or a built-in reason. Times are factory local time, as `YYYY-MM-DD HH:MM:SS`.

## Step 1: describe your factory

Edit `config/factory.yaml` (or use **Factory settings** as an admin): your lines, machine codes, ideal cycle times, profit per part, power ratings, shifts, tariff and alarm codes. The machine codes must match what your machines send.

## Step 2: pick an adapter

### CSV or Excel (no integration needed)

Most SMEs can export a spreadsheet from their machines or MES. Go to **Load data**, download the template for each data type, fill it in and upload it. Excel files use the first sheet, with the column names in the first row. Rejected rows are listed with their row number and reason.

### REST API (existing systems, scripts, PLC gateways)

Set `INGEST_API_KEY` in `.env`, then post a JSON list of rows:

```cmd
curl -X POST http://localhost:8001/api/ingest/meter ^
  -H "Content-Type: application/json" -H "X-API-Key: <your INGEST_API_KEY>" ^
  -d "[{\"machine_code\":\"M2-03\",\"read_at\":\"2026-12-01 07:00:00\",\"kwh\":15.6}]"
```

The response shows `inserted`, `skipped`, `rejected` and the first 100 errors. A batch can hold up to 5,000 rows.

### MQTT (sensors and smart meters)

Publish JSON to `losshunter/<kind>` or `losshunter/<kind>/<machine>` on the broker (port 1884 from the host, `mosquitto:1883` inside Docker). A message can hold one object or a list. The listener stores messages in batches every 5 seconds.

```
topic:   losshunter/meter/M2-03
payload: {"machine_code": "M2-03", "read_at": "2026-12-01 07:00:00", "kwh": 15.6}
```

Try it with the built-in publisher: `python -m losshunter.ingest.mqtt_publisher --day 2026-12-01`.

For a real deployment, turn off anonymous access in `mosquitto/mosquitto.conf`, add a password file, and set `MQTT_USERNAME` and `MQTT_PASSWORD`.

### OPC UA, Modbus or your own system: the adapter interface

`src/losshunter/ingest/adapters.py` defines `SourceAdapter`. An adapter only reads and maps data; validation, the safety screen, storage and logging are shared.

```python
from losshunter.ingest.adapters import SourceAdapter, run_adapter


class MyMesAdapter(SourceAdapter):
    source_name = "my-mes"

    def __init__(self, client):
        self.client = client

    def read(self):
        for row in self.client.finished_shifts():
            yield "counts", {
                "machine_code": row["asset"],
                "shift_date": row["date"],
                "shift_code": row["shift"],
                "total_count": row["good"] + row["reject"],
                "scrap_count": row["reject"],
            }


run_adapter(MyMesAdapter(client))
```

Two templates are included:

- `ModbusMeterAdapter`: reads a kWh register block per machine from any client with `read_holding_registers` (pymodbus 3 has this shape).
- `OpcUaStateAdapter`: reads the last finished machine state from OPC UA nodes (the asyncua sync wrapper has this shape).

Run an adapter on a schedule (Windows Task Scheduler, cron, or a loop in a small service) every 30 minutes for meters and at shift end for counts.

## Step 3: check the data

- **Machines** page: every machine should show a current state.
- `data/rejected/`: anything rejected and why.
- **Safety screen** page: notes held back from the AI.
- Recalculate losses for the days you loaded on the settings page, or wait for the worker's next cycle.

## Validation rules

| Check | Example rejected value |
|---|---|
| Unknown machine, line, shift or alarm code | `M9-99` |
| End before start; one event over 24 hours | 00:00 to 06:00 the next day |
| Events overlapping on the same machine (a machine booked for more than 24 hours a day) | two `run` events covering 30 hours |
| Negative counts or kWh | `total_count = -20` |
| Scrap greater than total | 150 scrap from 100 parts |
| More parts than the machine can make in a shift at its ideal cycle time (+10%) | 50,000 parts in 8 hours |
| More energy than the machine's rating allows (+50%) | 900 kWh in 30 minutes |
| A meter reading not on :00 or :30 | `07:45` |
| A bill price outside RM0.05 to RM5 per kWh | RM99,999 for 100 kWh |
| Unknown columns | `oee_override` |
