"""Text embeddings, behind a small interface so the provider can be swapped or faked."""

from typing import Protocol, runtime_checkable

from langchain_openai import OpenAIEmbeddings

from app.config import Settings


@runtime_checkable  # tool signatures are validated against it
class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector for each text, in the same order."""


class OpenAICompatibleEmbedder:
    def __init__(self, base_url: str, model: str, api_key: str) -> None:
        # Without a key, no client is made, so none can be picked up from elsewhere.
        self.client = None
        if api_key:
            self.client = OpenAIEmbeddings(
                base_url=base_url,
                model=model,
                api_key=api_key,
                # Send text, not token numbers. Chunks are far below the model's
                # limit, and other providers only accept text.
                check_embedding_ctx_length=False,
                chunk_size=100,  # texts in one request
                timeout=60,
                max_retries=2,
            )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if self.client is None:
            raise RuntimeError("Set OPENAI_API_KEY in backend_v2/.env to embed text.")
        return await self.client.aembed_documents(texts)


def create_embedder(settings: Settings) -> Embedder:
    key = settings.embedding_api_key.get_secret_value() if settings.embedding_api_key else ""
    return OpenAICompatibleEmbedder(settings.embedding_base_url, settings.embedding_model, key)
