"""Runs LossHunter AI as one desktop program.

The installed app starts its own PostgreSQL database (with pgvector), the API,
the background worker and the website, so a factory needs no Docker, Python or
Node.js. Other PCs on the factory network open the website on this PC's address.
"""
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

APP_FOLDER = "LossHunterAI"
API_PORT = 8001
WEB_PORT = 3002
SETUP_CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
database_servers: list = []

ENV_TEMPLATE = """# LossHunter AI settings for this PC. Restart the app after changing this file.

# Signs login sessions. Keep it secret; changing it logs everyone out.
JWT_SECRET={jwt_secret}

# AI model. The first-run page saves OPENAI_API_KEY here.
LLM_PROVIDER=openai
LLM_MODEL=gpt-6-luna
OPENAI_API_KEY=

# Urgent alerts and reports by Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Email for verification links, password resets and reports
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=LossHunter AI <noreply@losshunter.local>

# Key machines and scripts send with X-API-Key to the ingest API on port 8001
INGEST_API_KEY={ingest_key}

# MQTT broker for live machine data. The app listens only when MQTT_HOST is set.
MQTT_HOST=
MQTT_PORT=1883
MQTT_TOPIC=losshunter/#
MQTT_USERNAME=
MQTT_PASSWORD=

# Langfuse tracing
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=http://localhost:3000
"""


def bundle_dir() -> Path:
    # Folder with the bundled files: the PyInstaller folder when installed, the project folder when run from source
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def home_dir() -> Path:
    # Where this PC keeps the database, settings and files; LOSSHUNTER_HOME moves it
    custom = os.environ.get("LOSSHUNTER_HOME")
    if custom:
        return Path(custom).expanduser().resolve()
    import platformdirs

    return Path(platformdirs.user_data_dir(APP_FOLDER, appauthor=False))


def lan_address() -> str:
    # The IP address other PCs on the network use to reach this PC
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return socket.gethostname()


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def already_running() -> bool:
    # True when another copy of the app is answering on this PC
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/api/health", timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def prepare_home(home: Path) -> Path:
    # Creates the data folders and the settings file with a new JWT secret on first start
    for folder in (home, home / "config", home / "data", home / "logs"):
        folder.mkdir(parents=True, exist_ok=True)
    env_path = home / ".env"
    if not env_path.exists():
        env_path.write_text(ENV_TEMPLATE.format(jwt_secret=secrets.token_urlsafe(48),
                                                ingest_key=secrets.token_urlsafe(24)), encoding="utf-8")
        if os.name != "nt":
            env_path.chmod(0o600)
    return env_path


def initialise_database_folder(pgdata: Path) -> None:
    # On Windows, initdb drops administrator rights and cannot change a folder an administrator created,
    # so it creates the data folder itself; a folder left without PG_VERSION by a failed start is removed first
    from pgserver._commands import initdb

    if pgdata.exists():
        shutil.rmtree(pgdata)
    initdb(["--auth=trust", "--auth-local=trust", "--encoding=utf8", "-U", "postgres"], pgdata=pgdata)


def start_database(home: Path) -> str:
    # Starts the bundled PostgreSQL 16 with pgvector and returns the SQLAlchemy address of the losshunter database
    import pgserver
    from sqlalchemy import create_engine, text

    pgdata = home / "pgdata"
    if os.name == "nt" and not (pgdata / "PG_VERSION").exists():
        initialise_database_folder(pgdata)
    for attempt in range(1, 4):
        try:
            server = pgserver.get_server(pgdata, cleanup_mode=None)
            break
        except Exception:
            # A first start can outlast pg_ctl's 10-second wait while initdb runs or antivirus scans the files
            if attempt == 3:
                raise
            print(f"The database is slow to start; trying again ({attempt + 1} of 3)...", flush=True)
            time.sleep(5)
    admin = create_engine(server.get_uri("postgres").replace("postgresql://", "postgresql+psycopg://", 1),
                          isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'losshunter'")):
            conn.execute(text("CREATE DATABASE losshunter"))
    admin.dispose()
    database_servers.append(server)
    return server.get_uri("losshunter").replace("postgresql://", "postgresql+psycopg://", 1)


def stop_database() -> None:
    # Stops the bundled PostgreSQL cleanly when the app closes
    from pgserver._commands import pg_ctl

    for server in database_servers:
        try:
            pg_ctl(["-w", "-m", "fast", "stop"], pgdata=server.pgdata, user=server.system_user, timeout=30)
        except Exception:
            pass


def configure_environment(home: Path, env_path: Path, database_url: str) -> None:
    # Points the app at this PC's data folder and database before its settings are loaded
    bundle = bundle_dir()
    os.chdir(home)
    os.environ.update({
        "ENVIRONMENT": "desktop",
        "DATABASE_URL": database_url,
        "FACTORY_CONFIG_PATH": str(home / "config" / "factory.yaml"),
        "DEMO_FACTORY_CONFIG_PATH": str(bundle / "config" / "demo" / "factory.yaml"),
        "DISPOSABLE_DOMAINS_PATH": str(bundle / "config" / "disposable_domains.txt"),
        "DATA_DIR": str(home / "data"),
        "LOCAL_ENV_PATH": str(env_path),
    })
    os.environ.setdefault("FRONTEND_URL", f"http://{lan_address()}:{WEB_PORT}")
    os.environ.setdefault("CORS_ORIGINS", f"http://localhost:{WEB_PORT},http://{lan_address()}:{WEB_PORT}")


def new_setup_code() -> str:
    return "".join(secrets.choice(SETUP_CODE_LETTERS) for _ in range(8))


def node_executable() -> str:
    # The bundled Node.js when installed, otherwise the one on PATH
    bundled = bundle_dir() / "node" / ("node.exe" if os.name == "nt" else "node")
    if bundled.exists():
        return str(bundled)
    found = shutil.which("node")
    if not found:
        raise SystemExit("Node.js was not found. Build the installer, or install Node.js 22 to run from source.")
    return found


def website_entry() -> Path:
    # The built Nuxt server: bundled as web/ when installed, web/.output/ when run from source
    bundle = bundle_dir()
    for candidate in (bundle / "web" / "server" / "index.mjs", bundle / "web" / ".output" / "server" / "index.mjs"):
        if candidate.exists():
            return candidate
    raise SystemExit("The website is not built. Run: cd web && npm run build")


def start_website(home: Path) -> subprocess.Popen:
    # Runs the Nuxt server on every network address, forwarding API calls to the local API
    env = os.environ | {
        "HOST": "0.0.0.0",
        "PORT": str(WEB_PORT),
        "NUXT_API_BASE": f"http://127.0.0.1:{API_PORT}",
        "NODE_ENV": "production",
    }
    log = (home / "logs" / "website.log").open("a", encoding="utf-8")
    return subprocess.Popen([node_executable(), str(website_entry())], env=env, stdout=log,
                            stderr=subprocess.STDOUT)


def run_worker(stop: threading.Event) -> None:
    # Finds and explains losses, sends alerts and scheduled reports, on the worker interval
    import logging

    from losshunter.config import settings
    from losshunter.factory import FactoryNotConfigured
    from losshunter.worker import run_cycle

    logger = logging.getLogger("losshunter.worker")
    delay = 30
    while not stop.wait(delay):
        delay = settings.worker_interval_seconds
        try:
            logger.info("Cycle finished: %s", run_cycle())
        except FactoryNotConfigured:
            logger.info("Waiting for the factory to be set up on the Setup page")
        except Exception:
            logger.exception("Worker cycle failed")


def run_mqtt(stop: threading.Event) -> None:
    # Listens to the MQTT broker named in .env, reconnecting when it drops
    import logging

    from losshunter.ingest.mqtt import MqttIngestor

    logger = logging.getLogger("losshunter.mqtt")
    while not stop.is_set():
        ingestor = MqttIngestor()
        try:
            ingestor.run()
        except OSError as exc:
            logger.warning("MQTT broker not reachable (%s); retrying in 10 seconds", exc)
            stop.wait(10)


def wait_until_ready(timeout_seconds: int = 120) -> bool:
    # Waits until the website answers and can reach the API
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/api/setup/first-run", timeout=2):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def open_browser_when_ready(path: str) -> None:
    # Opens this PC's browser once the website and API both answer
    if wait_until_ready():
        webbrowser.open(f"http://localhost:{WEB_PORT}{path}")


def print_banner(home: Path, setup_code: str) -> None:
    lan = lan_address()
    print("=" * 64)
    print("  LossHunter AI is running")
    print(f"  On this PC:      http://localhost:{WEB_PORT}")
    print(f"  On other PCs:    http://{lan}:{WEB_PORT}")
    print(f"  Machine data:    http://{lan}:{API_PORT}/api/ingest (key in .env)")
    print(f"  Data and .env:   {home}")
    if setup_code:
        print()
        print(f"  First start: create the admin account with setup code  {setup_code}")
    print()
    print("  Keep this window open. Closing it stops LossHunter AI for everyone.")
    print("=" * 64, flush=True)


def stop_on_signal(*_args) -> None:
    # Turns Ctrl+C and termination into a normal exit, so the website and database are stopped too
    raise SystemExit(0)


def report_crash(message: str) -> None:
    # Shows why the app stopped, saves it to logs/crash.log, and keeps a Windows window open so it can be read
    print(message, file=sys.stderr, flush=True)
    try:
        log_dir = home_dir() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "crash.log").open("a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n{message}\n\n")
    except OSError:
        pass
    if os.name == "nt" and sys.stdin and sys.stdin.isatty():
        try:
            input("\nLossHunter AI could not start. Press Enter to close this window.")
        except EOFError:
            pass


def main() -> None:
    try:
        run()
    except SystemExit as exc:
        if exc.code not in (None, 0):
            report_crash(str(exc.code))
        raise
    except Exception:
        report_crash("LossHunter AI stopped because of an error:\n" + traceback.format_exc())
        raise SystemExit(1)


def run() -> None:
    if already_running():
        print(f"LossHunter AI is already running. Opening http://localhost:{WEB_PORT}")
        webbrowser.open(f"http://localhost:{WEB_PORT}")
        return
    for port in (API_PORT, WEB_PORT):
        if port_in_use(port):
            raise SystemExit(f"Port {port} is used by another program. Close it and start LossHunter AI again.")

    home = home_dir()
    env_path = prepare_home(home)
    print("Starting the database...", flush=True)
    configure_environment(home, env_path, start_database(home))

    import logging

    import uvicorn
    from dotenv import dotenv_values
    from sqlalchemy import select

    from losshunter.config import settings
    from losshunter.db import SessionLocal, create_tables
    from losshunter.models import User

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(home / "logs" / "losshunter.log", encoding="utf-8")])
    create_tables()
    with SessionLocal() as db:
        first_start = db.scalar(select(User.id).limit(1)) is None
    settings.setup_code = new_setup_code() if first_start else ""

    from losshunter.api import app

    stop = threading.Event()
    website = start_website(home)
    threading.Thread(target=run_worker, args=(stop,), daemon=True).start()
    if dotenv_values(env_path).get("MQTT_HOST"):
        threading.Thread(target=run_mqtt, args=(stop,), daemon=True).start()
    print_banner(home, settings.setup_code)
    if "--no-browser" not in sys.argv:
        path = f"/first-run?code={settings.setup_code}" if settings.setup_code else "/"
        threading.Thread(target=open_browser_when_ready, args=(path,), daemon=True).start()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop_on_signal)
    try:
        uvicorn.run(app, host="0.0.0.0", port=API_PORT, log_level="warning")
    finally:
        stop.set()
        website.terminate()
        stop_database()


if __name__ == "__main__":
    main()
