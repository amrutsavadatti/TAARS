"""The language model, behind a small interface so it can be swapped or faked."""

from collections.abc import AsyncIterator
from typing import Protocol, runtime_checkable

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from app.config import Settings


@runtime_checkable  # tool signatures are validated against it
class LLMClient(Protocol):
    # The LangChain model, for the research step's tool loop. None without a key.
    chat: BaseChatModel | None

    async def complete(self, system: str, user: str, json_schema: dict | None = None) -> str:
        """One reply to one message. With a schema, the reply should be JSON matching it."""

    def stream(self, system: str, user: str) -> AsyncIterator[str]:
        """The same, a piece at a time."""


class OpenAICompatibleLLM:
    """OpenAI by default. NVIDIA, OpenRouter and others speak the same API."""

    def __init__(
        self, base_url: str, model: str, api_key: str, reasoning_effort: str | None
    ) -> None:
        self.api_key = api_key
        # Without a key, ChatOpenAI would fall back to OPENAI_API_KEY and send
        # that key to this provider. So no client is made.
        self.chat = None
        if api_key:
            self.chat = ChatOpenAI(
                base_url=base_url,
                model=model,
                api_key=api_key,
                reasoning_effort=reasoning_effort or None,
                temperature=0,
                # Listing a long document's facts takes a while.
                timeout=180,
                max_retries=2,
                use_responses_api=False,  # other providers only have chat completions
                # Token counts for streamed replies. LangChain leaves this off
                # when a base URL is passed, and traces then show zero.
                stream_usage=True,
            )

    def _require_chat(self) -> ChatOpenAI:
        if self.chat is None:
            raise RuntimeError("Set the model's API key in backend_v2/.env to call it.")
        return self.chat

    async def stream(self, system: str, user: str) -> AsyncIterator[str]:
        async for chunk in self._require_chat().astream([("system", system), ("human", user)]):
            if text := str(chunk.text):
                yield text

    async def complete(self, system: str, user: str, json_schema: dict | None = None) -> str:
        self._require_chat()
        messages = [("system", system), ("human", user)]
        if json_schema is None:
            response = await self.chat.ainvoke(messages)
        else:
            chat = self.chat.with_structured_output(
                json_schema, method="json_schema", include_raw=True
            )
            # The caller reads the text itself, so one bad item doesn't lose the rest.
            response = (await chat.ainvoke(messages))["raw"]
        return str(response.text)


def create_llm(settings: Settings) -> LLMClient:
    return OpenAICompatibleLLM(
        settings.llm_base_url, settings.llm_model, settings.llm_key(), settings.llm_reasoning_effort
    )
