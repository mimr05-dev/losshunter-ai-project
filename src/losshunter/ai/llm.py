import hashlib
import math
import re
from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from losshunter.config import settings
from losshunter.models import EMBEDDING_DIM


class LLMUnavailable(RuntimeError):
    pass


@lru_cache
def get_chat_model() -> BaseChatModel:
    # Builds the chat model named in .env; the provider can be swapped without code changes
    if not settings.llm_enabled:
        raise LLMUnavailable(f"No AI model configured for provider '{settings.llm_provider}'")
    provider = settings.llm_provider.lower()
    kwargs: dict = {"timeout": settings.llm_timeout_seconds, "max_retries": 2}
    if provider in ("openai", "azure_openai"):
        kwargs["api_key"] = settings.openai_api_key
        if settings.llm_reasoning_effort:
            kwargs["reasoning_effort"] = settings.llm_reasoning_effort
    elif provider == "anthropic":
        kwargs["api_key"] = settings.anthropic_api_key
    elif provider == "google_genai":
        kwargs["google_api_key"] = settings.google_api_key
    elif provider == "ollama":
        kwargs = {"base_url": settings.ollama_base_url}
    return init_chat_model(settings.llm_model, model_provider=provider, **kwargs)


class HashingEmbeddings:
    """Local embedding model that needs no API key.

    Words and word pairs are hashed into a fixed-size vector, so cases that share
    machine codes, alarm codes and wording end up close together.
    """

    model_name = "local-hashing-v1"

    def _vector(self, text: str) -> list[float]:
        tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())
        features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
        vector = [0.0] * EMBEDDING_DIM
        for feature in features:
            digest = hashlib.sha256(feature.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIM
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]


class ApiEmbeddings:
    # Wraps a LangChain embeddings client and records which model made each vector
    def __init__(self, client, model_name: str):
        self.client = client
        self.model_name = model_name

    def embed_query(self, text: str) -> list[float]:
        return self.client.embed_query(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.client.embed_documents(texts)


@lru_cache
def get_embedder():
    # Uses OpenAI embeddings when a key is set, otherwise the local hashing model
    if settings.embedding_provider == "openai" and settings.openai_api_key:
        from langchain_openai import OpenAIEmbeddings

        return ApiEmbeddings(OpenAIEmbeddings(model=settings.embedding_model, api_key=settings.openai_api_key,
                                              dimensions=EMBEDDING_DIM), settings.embedding_model)
    return HashingEmbeddings()


def embedding_model_name() -> str:
    return get_embedder().model_name
