"""Which language model an owner's work goes to: their own, or the server's.

Only the model is theirs to choose. Embeddings always use the server's, because
the database holds vectors of one size. The providers are a fixed list, so no
one can point the server at an address of their choosing.

A chosen model is never swapped for the server's if it stops working: that would
send their documents and visitors' questions somewhere they didn't pick.
"""

import asyncio
import base64
import hashlib
import json
import uuid
from typing import NamedTuple
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.llm import LLMClient, OpenAICompatibleLLM
from app.storage.owner_settings import load_llm_choice


class Provider(NamedTuple):
    name: str
    base_url: str


PROVIDERS = {
    "openai": Provider("OpenAI", "https://api.openai.com/v1"),
    "openrouter": Provider("OpenRouter", "https://openrouter.ai/api/v1"),
    "nvidia": Provider("NVIDIA", "https://integrate.api.nvidia.com/v1"),
    "groq": Provider("Groq", "https://api.groq.com/openai/v1"),
    "gemini": Provider("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/"),
}
TEST_SECONDS = 60


def free_service(settings: Settings) -> str:
    """Who receives the data, if the server's model is a free service. Else empty."""
    host = urlsplit(settings.llm_base_url).hostname
    return "NVIDIA" if host == "integrate.api.nvidia.com" else ""


def _box(settings: Settings) -> Fernet | None:
    if not settings.secrets_key:
        return None
    digest = hashlib.sha256(settings.secrets_key.get_secret_value().encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def client_for(provider: str, model: str, api_key: str) -> LLMClient:
    # Thinking is turned off where we know how: it is slow, and OpenAI's models
    # only use tools without it. Other models don't all take the setting.
    quiet = (provider == "openai" and model.startswith(("gpt-5", "gpt-6"))) or (
        provider == "nvidia" and "nemotron" in model
    )
    reasoning = "none" if quiet else None
    return OpenAICompatibleLLM(PROVIDERS[provider].base_url, model, api_key, reasoning)


class OwnerModels:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        settings: Settings,
        default: LLMClient,
    ) -> None:
        self.sessions = sessions
        self.default = default
        self.box = _box(settings)
        self.free_service = free_service(settings)
        self.clients: dict[tuple[str, str, str], LLMClient] = {}

    def encrypt(self, api_key: str) -> str:
        return self.box.encrypt(api_key.encode()).decode()

    def decrypt(self, stored: str) -> str:
        """Empty if it can't be read, for example after SECRETS_KEY changed."""
        try:
            return self.box.decrypt(stored.encode()).decode() if self.box else ""
        except InvalidToken:
            return ""

    async def for_owner(self, owner_id: uuid.UUID) -> LLMClient:
        choice = await load_llm_choice(self.sessions, owner_id)
        if choice is None:
            return self.default
        key = (choice["provider"], choice["model"], choice["key"])
        if key not in self.clients:
            # With no readable key this client refuses every call, which is
            # handled like any other failure of the model.
            self.clients[key] = client_for(key[0], key[1], self.decrypt(key[2]))
        return self.clients[key]


async def _try(llm: LLMClient) -> None:
    schema = {
        "title": "Check",
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
        "required": ["ok"],
        "additionalProperties": False,
    }
    reply = await llm.complete("Reply in the format asked for.", "Set ok to true.", schema)
    if not isinstance(json.loads(reply[reply.find("{") : reply.rfind("}") + 1]), dict):
        raise ValueError("no structured reply")

    def ping() -> str:
        """Check that tools work."""
        return "pong"

    message = await llm.chat.bind_tools([ping]).ainvoke("Call the ping tool.")
    if not message.tool_calls:
        raise ValueError("no tool call")


async def problem_with(llm: LLMClient) -> str | None:
    """Why this model can't be used, or None. Answering needs tools and set formats.

    The provider's own words aren't passed on, as they can quote the key.
    """
    try:
        async with asyncio.timeout(TEST_SECONDS):
            await _try(llm)
    except Exception as error:
        status = getattr(error, "status_code", None)
        reasons = {
            401: "The provider didn't accept that API key.",
            403: "That key isn't allowed to use this model.",
            404: "The provider has no model by that name.",
            429: "The provider is limiting requests or the account has no credit. Try later.",
        }
        if status in reasons:
            return reasons[status]
        return (
            "That model didn't pass the test. It has to support tool calling and "
            "structured (JSON) replies."
        )
    return None
