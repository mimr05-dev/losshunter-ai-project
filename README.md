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

## Download and install

For a factory that just wants to use it: no Python, Node.js, Docker or database to install. The installer bundles everything, including PostgreSQL 16 with pgvector.

**➡ [Download the latest version from the Releases page](https://github.com/mimr05-dev/losshunter-ai-project/releases/latest)**

| Your computer | File to download |
|---|---|
| Windows 10 or 11 (64-bit) | `LossHunterAI-Setup-<version>.exe` |
| Linux: Ubuntu 22.04 or newer, Debian 12 or newer (64-bit) | `LossHunterAI-<version>.deb` |

1. **Install it on one PC** that stays on during working hours, for example the office PC. Everyone else uses a browser.
   - **Windows:** double-click the `.exe`, then **Next** and **Finish**. Windows may show **"Windows protected your PC"** because the installer is not code-signed: click **More info**, then **Run anyway**. Installing for all users (as administrator) also offers to open the firewall for other PCs.
   - **Linux:** double-click the `.deb` and click **Install**, or run `sudo apt install ./LossHunterAI-<version>.deb`.
2. **Start LossHunter AI** from the Start menu or desktop icon (Windows) or the applications menu (Linux). A window shows the addresses and a **setup code**, and the browser opens. **Keep that window open: closing it stops LossHunter AI for everyone.**
3. **First start only:** create the admin account with the setup code, and paste your OpenAI API key (you can leave it empty and add it later).
4. **Set up your factory** in the wizard: company and shifts, electricity tariff, lines and machines, alarm codes, alert limits and reports.
5. **Load your data** on **Load data** (CSV or Excel), or connect machines through the REST API or MQTT ([docs/connect-your-floor.md](docs/connect-your-floor.md)).
6. **Add your team** on **Users**, and tell them the address shown in the window, for example `http://192.168.1.20:3002`. If Windows asks whether to allow LossHunter AI or Node.js on the network, click **Allow**.

Where the data lives: `%LOCALAPPDATA%\LossHunterAI` on Windows and `~/.local/share/LossHunterAI` on Linux. It holds the database, the factory settings and `.env`, where you can add Telegram, email, MQTT and Langfuse settings (restart the app after editing). Uninstalling on Windows asks whether to delete it too.

To build the installers yourself, see [docs/setup.md](docs/setup.md#d-build-the-installers).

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

The installed app creates the first admin on its first-run page. With Docker or from source, create it from the command line:

```cmd
docker compose exec api python -m losshunter.cli create-user you@yourcompany.com --name "Your Name" --role admin
```

From source (conda), leave out `docker compose exec api`.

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
installer/                desktop app recipe (PyInstaller), Windows installer (Inno Setup), Linux .deb, release workflow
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

Python 3.12, FastAPI, Pydantic, pydantic-settings, SQLAlchemy, PostgreSQL 16 + pgvector, LangChain, LangGraph, OpenAI (gpt-6-luna, swappable), RapidOCR, Langfuse, Eclipse Mosquitto, Nuxt 4, Tailwind CSS, pytest, Locust, Docker Compose, PyInstaller with pgserver (bundled PostgreSQL), Inno Setup.

## Licence

MIT. See [LICENSE](LICENSE).
