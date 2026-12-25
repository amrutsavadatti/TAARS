"""Stand-ins for outside services."""


class FakeLLM:
    """Records what it was asked. Plain requests get `reply`, JSON requests `json_reply`."""

    def __init__(self, reply: str, json_reply: str = '{"facts": []}') -> None:
        self.reply = reply
        self.json_reply = json_reply
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system: str, user: str, json_schema: dict | None = None) -> str:
        self.calls.append((system, user))
        return self.reply if json_schema is None else self.json_reply
