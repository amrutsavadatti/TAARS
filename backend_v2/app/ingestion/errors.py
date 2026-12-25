"""Errors shared by the ingestion steps."""


class PermanentError(Exception):
    """A failure that retrying can't fix. The message is shown to the owner."""
