# Setup guide

Ways to run LossHunter:

- **Installer**: for a factory, with nothing else to install. See "Download and install" in the [README](../README.md).
- **A. Everything in Docker**: one command, closest to a server deployment.
- **B. Development mode**: the database and MQTT in Docker, the API and frontend in your conda environment, so you can edit code and see changes straight away.
- **D. Build the installers** from the code.

All commands are for Windows Command Prompt (cmd). Ports are chosen so this project can run next to your own LossHunter build:

| Service | This project | Your own build |
|---|---|---|
| Frontend (Nuxt) | 3002 | 3001 |
| API (FastAPI) | 8001 | 8000 |
| PostgreSQL + pgvector | 5434 | 5433 |
| MQTT (Mosquitto) | 1884 | - |
| Langfuse | 3000 (shared, runs separately) | 3000 |

## Requirements

- Git, Docker Desktop, Anaconda (conda), Node.js 20 or newer
- 8 GB RAM is enough. Stop Langfuse (`docker compose down` in your Langfuse folder) when you don't need tracing, especially while building images.

## First time: get the code and create .env

```cmd
cd /d "<your project folder>"
copy .env.example .env
notepad .env
```

Fill in the values listed in "Values to put in .env" at the end of this guide. Everything else can stay as it is.

## A. Everything in Docker

```cmd
cd /d "<your project folder>"
docker compose up -d --build
docker compose ps
```

The first build takes several minutes. When `losshunter-ai-api` shows `healthy`:

```cmd
docker compose exec api python -m losshunter.cli simulate
docker compose exec api python -m losshunter.cli seed-demo --password <choose-a-password>
```

Open http://localhost:3002. Demo accounts (all use the password you chose):

| Email | Role | Lines |
|---|---|---|
| admin@serimaju.example.com | admin | all |
| manager@serimaju.example.com | manager | all |
| supervisor.l2@serimaju.example.com | supervisor | L2 |
| supervisor.l1@serimaju.example.com | supervisor | L1, L3 |

Run the AI cause finder on the planted problems (needs `OPENAI_API_KEY` in `.env`):

```cmd
docker compose exec api python -m losshunter.cli analyse --limit 40
```

Stop everything: `docker compose down`. Delete the data too: `docker compose down -v`.

## B. Development mode (conda)

### 1. Database and MQTT in Docker

```cmd
cd /d "<your project folder>"
docker compose up -d db mosquitto
```

### 2. Python environment

```cmd
conda create -n losshunter-ai python=3.12 -y
conda activate losshunter-ai
pip install -r requirements.txt
set DISABLE_SQLALCHEMY_CEXT=1
pip install --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy
conda env config vars set PYTHONPATH=src DISABLE_SQLALCHEMY_CEXT_RUNTIME=1
conda deactivate
conda activate losshunter-ai
```

The last three lines store `PYTHONPATH=src` in the environment, so every new window only needs `conda activate losshunter-ai` from the project folder. The SQLAlchemy lines install it as pure Python, which Windows application control policies don't block.

### 3. Load the demo data

```cmd
python -m losshunter.cli simulate
python -m losshunter.cli seed-demo --password <choose-a-password>
python -m pytest
```

### 4. Run the API, worker and MQTT listener (one window each)

```cmd
uvicorn losshunter.api:app --reload --port 8001
```
```cmd
python -m losshunter.worker
```
```cmd
python -m losshunter.ingest.mqtt
```

API docs: http://localhost:8001/docs

### 5. Run the frontend

```cmd
cd web
npm install
npm run dev
```

Open http://localhost:3002.

## C. Set up your own factory instead of the demo

A fresh download has no factory settings. The first admin to log in is taken to the **Setup** page, a step-by-step wizard for:

1. Company, time zone, working days and shifts
2. Electricity tariff (from your bill)
3. Lines and machines: add, copy and remove as many as you have, with help on where to find each value (cycle time, profit per part, kW ratings, changeover time)
4. Alarm codes and stop reasons your machines send
5. Urgent alert limits and reports

The wizard saves `config/factory.yaml`, which admins can change later on **Factory settings**. Then load your data on **Load data**, or connect machines through the REST API or MQTT ([docs/connect-your-floor.md](connect-your-floor.md)).

Create the first admin account from the command line. With Docker (A):

```cmd
docker compose exec api python -m losshunter.cli create-user you@yourcompany.com --name "Your Name" --role admin
```

In development mode (B):

```cmd
python -m losshunter.cli create-user you@yourcompany.com --name "Your Name" --role admin
```

### Opening it from other PCs on the network

The website listens on every network address, so other PCs open `http://<this PC's IP address>:3002` (find the address with `ipconfig`). Allow port 3002 in Windows Defender Firewall on the PC that runs it, and set `FRONTEND_URL` in `.env` to that address so links in emails point there. Machines that send data to the REST API use port 8001 the same way.

Tried the demo first? Clear the demo data before connecting real machines (users, settings and the audit log are kept), then change the settings:

```cmd
python -m losshunter.cli clear-data --yes
```

`simulate` always uses the demo factory in `config/demo/factory.yaml`. If your own settings are active, it refuses to replace them unless you add `--replace-config` (the old file is kept in `config/history/`).

## D. Build the installers

The installed app is one program, `LossHunterAI`, that starts a bundled PostgreSQL 16 with pgvector ([pgserver](https://github.com/orm011/pgserver)), the API, the worker and the website (on a bundled Node.js), then opens the browser. Its code is `src/losshunter/desktop.py`; the recipe is in `installer/`.

The easiest way is GitHub: push a version tag and the Release workflow (`.github/workflows/release.yml`) runs the tests, builds both installers, starts each one to check it works, and attaches them to the release.

```cmd
git tag v1.0.0
git push origin v1.0.0
```

To build on your own PC (Python 3.12, Node.js 22 and [Inno Setup 6](https://jrsoftware.org/isdl.php) installed), in PowerShell from the project folder:

```powershell
conda activate losshunter-ai
.\installer\build_windows.ps1 -Version 1.0.0
```

The installer is written to `dist\LossHunterAI-Setup-1.0.0.exe`. On Ubuntu 22.04 the Linux package is built with `bash installer/build_linux.sh 1.0.0`.

To run the desktop program from source without building, after `cd web && npm run build`:

```cmd
pip install pgserver==0.1.4
python -m losshunter.desktop
```

It keeps its data in `%LOCALAPPDATA%\LossHunterAI` (set `LOSSHUNTER_HOME` to use another folder), so it never touches the Docker database.

## On the laptop

The steps are the same. Differences:

- Use the laptop's project folder in every `cd /d` command.
- The old Langfuse Postgres on the laptop uses port 5433. LossHunter's database uses 5434, so there is no clash.
- The laptop's Langfuse has its own keys. Put the laptop's `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in the laptop's `.env`.
- `.env` is never committed, so create it on each machine.

## Langfuse tracing

Start your local Langfuse when you want traces:

```cmd
cd /d "<your Langfuse folder>"
docker compose up -d
```

In Langfuse (http://localhost:3000), create a project called "LossHunter AI", create API keys, and put them in `.env`. Each cause-finder run and chatbot turn then appears as a trace (`cause_finder`, `chatbot`, `bill_extraction`). With empty keys, tracing is simply off.

## Live data demo over MQTT

With the MQTT listener running (Docker service `mqtt-ingest`, or `python -m losshunter.ingest.mqtt`):

```cmd
python -m losshunter.ingest.mqtt_publisher --day 2026-12-01 --seconds-per-slot 2
```

This plays one simulated day, one 30-minute interval every 2 seconds. The worker detects losses for the new day within `WORKER_INTERVAL_SECONDS`, or run `python -m losshunter.cli detect --start 2026-12-01 --end 2026-12-01`.

## Tests, evaluation and load test

```cmd
python -m pytest
python eval\run_eval.py --skip-ai
python eval\run_eval.py
```

The tests use a separate database (`losshunter_test`), and the evaluation uses `losshunter_eval`, so demo data is never changed. The full evaluation calls the AI model about 150 times.

Load test (start the API with high limits so the rate limiter does not block Locust):

```cmd
set RATE_LIMIT_DEFAULT=1000000
set RATE_LIMIT_AUTH=1000000
uvicorn losshunter.api:app --port 8001 --workers 2
```
In another window:
```cmd
set LOCUST_PASSWORD=<demo password>
locust -f eval\locustfile.py --host http://localhost:8001 --users 100 --spawn-rate 10 --run-time 2m --headless --csv eval\results\locust
python eval\run_eval.py --skip-ai
```

## Values to put in .env

| Setting | Where to get it | Needed for |
|---|---|---|
| `OPENAI_API_KEY` | Your OpenAI project | Cause finder, chatbot, AI bill reading, OpenAI embeddings |
| `JWT_SECRET` | Any random string of 32+ characters, for example the output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` | Keeping people logged in across API restarts. Without it a temporary secret is used |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Langfuse → project → Settings → API Keys (different on PC and laptop) | Tracing |
| `INGEST_API_KEY` | Any random string | Machines posting to `/api/ingest/<kind>` with the `X-API-Key` header |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Your email provider (for Gmail: smtp.gmail.com, 587, an app password) | Real verification emails, alerts and reports. Without them, emails are saved in `data\outbox` |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | @BotFather in Telegram, then the chat or group id | Urgent alerts in Telegram. Without them, messages are saved in `data\outbox` |
| `POSTGRES_PASSWORD` and the password in `DATABASE_URL` | Your choice (both must match) | A stronger database password for deployment |
