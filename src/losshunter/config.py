import logging
import secrets
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Loads values from .env, falling back to these defaults
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "LossHunter AI"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://losshunter:losshunter@localhost:5434/losshunter"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    factory_config_path: Path = PROJECT_ROOT / "config" / "factory.yaml"
    demo_factory_config_path: Path = PROJECT_ROOT / "config" / "demo" / "factory.yaml"
    disposable_domains_path: Path = PROJECT_ROOT / "config" / "disposable_domains.txt"
    data_dir: Path = PROJECT_ROOT / "data"

    # LLM provider: openai, azure_openai, anthropic, google_genai, ollama or none
    llm_provider: str = "openai"
    llm_model: str = "gpt-6-luna"
    llm_reasoning_effort: str = "low"
    llm_timeout_seconds: int = 60
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    google_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Embeddings: openai uses the API, local uses a built-in hashing model that needs no key
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "http://localhost:3000"

    # Auth
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 480
    verify_token_hours: int = 24
    email_check_deliverability: bool = False
    frontend_url: str = "http://localhost:3002"
    trust_forwarded_for: bool = True
    ingest_api_key: str = ""
    cors_origins: str = "http://localhost:3002"

    # Rate limits (requests per minute per client)
    rate_limit_default: int = 120
    rate_limit_auth: int = 10
    rate_limit_chat: int = 20
    rate_limit_upload: int = 10
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    # Uploads
    max_upload_mb: int = 10
    max_upload_rows: int = 200_000

    # Notifications
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "LossHunter AI <noreply@losshunter.local>"
    smtp_starttls: bool = True
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    webhook_url: str = ""

    # MQTT
    mqtt_host: str = "localhost"
    mqtt_port: int = 1884
    mqtt_topic: str = "losshunter/#"
    mqtt_username: str = ""
    mqtt_password: str = ""

    # Worker
    worker_interval_seconds: int = 300

    # Desktop app: the one-time code for creating the first admin, and the .env file the app saves settings to
    setup_code: str = ""
    local_env_path: str = ""

    @property
    def llm_enabled(self) -> bool:
        # True when the chosen provider has what it needs to run
        provider = self.llm_provider.lower()
        if provider in ("", "none"):
            return False
        if provider in ("openai", "azure_openai"):
            return bool(self.openai_api_key)
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        if provider == "google_genai":
            return bool(self.google_api_key)
        return provider == "ollama"

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    @property
    def outbox_dir(self) -> Path:
        return self.data_dir / "outbox"


def save_local_setting(name: str, value: str) -> None:
    # Writes one setting to the desktop app's .env file and applies it to the running app
    path = Path(settings.local_env_path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    entry = f"{name.upper()}={value}"
    matches = [i for i, line in enumerate(lines) if line.strip().startswith(f"{name.upper()}=")]
    if matches:
        lines[matches[0]] = entry
        lines = [line for i, line in enumerate(lines) if i not in matches[1:]]
    else:
        lines.append(entry)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    setattr(settings, name.lower(), value)


settings = Settings()

if len(settings.jwt_secret) < 32:
    # Without a long JWT_SECRET in .env, a random one is used and logins end when the API restarts
    logging.getLogger("losshunter.config").warning(
        "JWT_SECRET is missing or shorter than 32 characters; using a temporary random secret")
    settings.jwt_secret = secrets.token_urlsafe(48)
