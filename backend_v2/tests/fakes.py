"""Stand-ins for outside services."""

from app.storage.models import EMBEDDING_DIMENSIONS


class FakeLLM:
    """Records what it was asked. Plain requests get `reply`, JSON requests `json_reply`."""

    def __init__(
        self, reply: str, json_reply: str = '{"facts": []}', chat=None, private='{"private": []}'
    ) -> None:
        self.private = private
        self.chat = chat
        self.reply = reply
        self.json_reply = json_reply
        self.calls: list[tuple[str, str]] = []

    async def stream(self, system: str, user: str):
        self.calls.append((system, user))
        for word in self.reply.split(" "):
            yield word if word == self.reply.split(" ")[0] else f" {word}"

    async def complete(self, system: str, user: str, json_schema: dict | None = None) -> str:
        self.calls.append((system, user))
        if json_schema and json_schema["title"] == "Private":
            return self.private
        return self.reply if json_schema is None else self.json_reply


class FakeEmbedder:
    """A made-up vector for each text, and a record of what was asked."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.texts += texts
        return [[float(len(text))] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for text in texts]
