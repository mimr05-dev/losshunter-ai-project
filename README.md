# LossHunter AI

An agentic Generative AI platform that shows SME factories where they lose money on production downtime and energy waste, and explains why.

Built for Malaysian SME manufacturers (Industry 4.0) that already collect machine status, production counts and electricity readings but have no data analyst or energy manager.

**The rule behind the design:** code calculates every figure, the AI only finds likely causes and answers questions, and supervisors make every decision.

## What it does

| | |
|---|---|
| **Calculates** | OEE (availability × performance × quality) per machine and shift, energy per good unit, idle energy, and the cost of each loss in RM: downtime, slow running, scrap and idle energy |
| **Detects** | Losses against each machine's own 28-day baseline; urgent losses (long stops, shift loss over a limit, a jump above baseline) trigger an immediate Telegram and email alert |
| **Explains** | A LangGraph cause finder reads the evidence with read-only tools and proposes a likely cause, confidence, suggested action and citations. A Python validator checks every number, citation and cause before anything reaches a supervisor |
| **Reports** | Live dashboard, monthly loss report, optional weekly summary (switched on in `factory.yaml`) |
| **Answers** | A chatbot that uses read-only tools scoped to the user's lines, cites the records it used, and refuses safely when an answer cannot be checked |
| **Learns** | Supervisor corrections (Wrong cause + reason) are stored in pgvector and reused as similar cases; cause history per machine; rule suggestions after 3 identical corrections, approved by an admin; override rate on the dashboard; corrections added to the evaluation set |
| **Protects** | Email-verified sign-up, disposable-email blocking, roles (supervisor, manager, admin), line-level access, rate limiting, account lockout, audit log, parameterised queries, upload limits, and a safety screen against prompt injection in shift notes, bills and chat |

## Quick start (Docker)

```cmd
copy .env.example .env
docker compose up -d --build
docker compose exec api python -m losshunter.cli simulate
docker compose exec api python -m losshunter.cli seed-demo --password <choose-a-password>
```

Open http://localhost:3002 and log in as `manager@serimaju.example.com` with the password you chose. `simulate` installs the demo factory, Seri Maju Plastics, with 3 lines and 9 machines.

Ports: frontend 3002, API 8001 (docs at http://localhost:8001/docs), PostgreSQL 5434, MQTT 1884. Langfuse is expected on 3000.

Without an API key, every figure, ranking, alert and report still works; the cause finder falls back to figures only and the chatbot says it needs a model. Add your key to `.env` to switch the AI on.

For running without Docker (conda, PC and laptop), see [docs/setup.md](docs/setup.md).

## Set up your own factory

A fresh download has no factory settings. The first admin to log in is taken to the **Setup** page, a step-by-step wizard for:

1. Company, time zone, working days and shifts
2. Electricity tariff (from your bill)
3. Lines and machines: add, copy and remove as many as you have, with help on where to find each value (cycle time, profit per part, kW ratings, changeover time)
4. Alarm codes and stop reasons your machines send
5. Urgent alert limits and reports

The wizard saves `config/factory.yaml`, which admins can change later on **Factory settings**. Then load your data on **Load data**, or connect machines through the REST API or MQTT ([docs/connect-your-floor.md](docs/connect-your-floor.md)).

Create the first admin account from the command line:

```cmd
python -m losshunter.cli create-user you@yourcompany.com --name "Your Name" --role admin
```

Tried the demo first? Clear the demo data before connecting real machines (users, settings and the audit log are kept), then change the settings:

```cmd
python -m losshunter.cli clear-data --yes
```

`simulate` always uses the demo factory in `config/demo/factory.yaml`. If your own settings are active, it refuses to replace them unless you add `--replace-config` (the old file is kept in `config/history/`).

## How a loss becomes a report

```
machine events, counts, 30-min meter readings, shift notes, bills
        │  CSV / Excel upload · REST API · MQTT · adapter interface (OPC UA, Modbus)
        ▼
validation (rejects impossible values and logs them) ── safety screen on notes and bills
        ▼
OEE + RM calculations (code) ── losses ranked against each machine's baseline (code)
        ▼                                   │
urgent? ── yes ──> Telegram + email alert   │
        ▼                                   ▼
LangGraph cause finder: evidence tools → approved rule? → note extraction → proposal
        → validator (numbers, citations, allowed causes) → one retry → figures only
        ▼
dashboard · monthly report · weekly summary · chatbot
        ▼
supervisor: Approve · Dismiss · Wrong cause ──> corrections → similar cases, cause history, rule suggestions
```

## Project layout

```
config/factory.yaml       lines, machines, shifts, cycle times, profit per part, tariff, alert limits, reports
src/losshunter/           FastAPI app, calculations, detection, AI graphs, auth, reports, worker, CLI
  ai/                     cause finder, chatbot, validator, safety screen, evidence tools, bills OCR
  ingest/                 validation, CSV/Excel, REST, MQTT, adapter interface
  routers/                API endpoints
tests/                    pytest suite (hand-worked calculation cases, security, AI graphs with a fake model)
eval/                     evaluation runner, injection test set, chatbot questions, Locust load test
web/                      Nuxt 4 frontend; server/api proxies every call to FastAPI
docs/                     setup, configuration, connect your production floor, API, architecture, results
```

## Documentation

- [Setup guide (PC and laptop)](docs/setup.md)
- [Configuration reference](docs/configuration.md)
- [Connect your production floor](docs/connect-your-floor.md)
- [API reference](docs/api.md) and interactive docs at http://localhost:8001/docs
- [Architecture and AI workflow](docs/architecture.md)
- [Evaluation results](docs/evaluation-results.md)

## Tech stack

Python 3.12, FastAPI, Pydantic, pydantic-settings, SQLAlchemy, PostgreSQL 16 + pgvector, LangChain, LangGraph, OpenAI (gpt-6-luna, swappable), RapidOCR, Langfuse, Eclipse Mosquitto, Nuxt 4, Tailwind CSS, pytest, Locust, Docker Compose.

## Licence

MIT. See [LICENSE](LICENSE).
