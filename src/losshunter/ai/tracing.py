import logging
from functools import lru_cache

from losshunter.config import settings

logger = logging.getLogger("losshunter.tracing")


@lru_cache
def _langfuse_client():
    # Starts the Langfuse client once with the keys from .env
    from langfuse import Langfuse

    return Langfuse(public_key=settings.langfuse_public_key, secret_key=settings.langfuse_secret_key,
                    host=settings.langfuse_host)


def trace_config(name: str, metadata: dict | None = None, user_id: str | None = None) -> dict:
    # LangChain run config that sends the run to Langfuse when keys are set
    config: dict = {"run_name": name, "metadata": {**(metadata or {})}}
    if not settings.langfuse_enabled:
        return config
    try:
        from langfuse.langchain import CallbackHandler

        _langfuse_client()
        config["callbacks"] = [CallbackHandler()]
        config["metadata"]["langfuse_tags"] = ["losshunter", name]
        if user_id:
            config["metadata"]["langfuse_user_id"] = user_id
    except Exception as exc:
        logger.warning("Langfuse tracing disabled: %s", exc)
    return config


def flush() -> None:
    # Sends buffered traces before a short-lived command exits
    if settings.langfuse_enabled:
        try:
            _langfuse_client().flush()
        except Exception as exc:
            logger.warning("Langfuse flush failed: %s", exc)
