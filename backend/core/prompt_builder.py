"""Prompt helpers shared by the active profile-grounded answer engine."""

from __future__ import annotations

from backend.config import settings


def build_history_block(history: list[dict]) -> str:
    """
    Format conversation history into a readable block injected into the
    system prompt.

    history is a list of dicts: [{"role": "user"|"assistant", "content": "..."}]
    We only include the last SESSION_CONTEXT_WINDOW turns (configured in .env).

    Returns an empty string if there's no history (first message of session).
    """
    if not history:
        return ""

    # Trim to the configured context window
    window = settings.session_context_window
    recent = history[-window * 2 :]  # *2 because each turn = user + assistant

    lines = ["<conversation_history>"]
    for turn in recent:
        role = turn.get("role", "user")
        content = turn.get("content", "").strip()
        prefix = "Visitor" if role == "user" else "Assistant"
        lines.append(f"{prefix}: {content}")
    lines.append("</conversation_history>")
    lines.append("")  # blank line before the new question

    return "\n".join(lines) + "\n"
