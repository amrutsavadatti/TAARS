"""The owner's questionnaire: which fields exist and what each may hold (PRD section 14).

Gender and identity are deliberately not asked (C29).
"""

from typing import Literal, NamedTuple

from app.ingestion.parse.urls import web_url

Kind = Literal["line", "text", "email", "link"]
MAX_LENGTHS: dict[Kind, int] = {"line": 200, "text": 1000, "email": 254, "link": 500}


class Field(NamedTuple):
    key: str
    group: str
    label: str
    kind: Kind = "line"
    # Also needs the logistics opt-in before visitors are told (C26).
    logistics: bool = False


FIELDS = [
    Field("name", "About", "Name"),
    Field("pronouns", "About", "Pronouns"),
    Field("headline", "About", "Headline"),
    Field("email", "Contact", "Email", "email"),
    Field("phone", "Contact", "Phone"),
    Field("linkedin", "Contact", "LinkedIn", "link"),
    Field("github", "Contact", "GitHub", "link"),
    Field("website", "Contact", "Website", "link"),
    Field("work_authorization", "Logistics", "Work authorization", logistics=True),
    Field("sponsorship", "Logistics", "Visa sponsorship", logistics=True),
    Field("notice_period", "Logistics", "Notice period", logistics=True),
    Field("relocation", "Logistics", "Relocation", logistics=True),
    Field("salary_expectation", "Logistics", "Salary expectation", logistics=True),
    Field("target_roles", "Career and vibe", "Target roles", "text"),
    Field("working_style", "Career and vibe", "Working style", "text"),
    Field("motivation", "Career and vibe", "What motivates you", "text"),
    Field("interests", "Career and vibe", "Interests", "text"),
]
BY_KEY = {field.key: field for field in FIELDS}


class Answer(NamedTuple):
    value: str
    share: bool


def clean(field: Field, value: str) -> str:
    """The value as it is stored. Raises ValueError, without repeating the value."""
    value = value.strip()
    if not value:
        return ""
    if len(value) > MAX_LENGTHS[field.kind]:
        raise ValueError(f"{field.label} can be at most {MAX_LENGTHS[field.kind]} characters.")
    if "\x00" in value or (field.kind != "text" and len(value.splitlines()) > 1):
        raise ValueError(f"{field.label} must be a single line of text.")
    if field.kind == "email" and ("@" not in value or " " in value):
        raise ValueError(f"{field.label} doesn't look like an email address.")
    if field.kind == "link":
        url = web_url(value)
        if url is None or " " in url:
            raise ValueError(f"{field.label} must be a web address.")
        return url
    return value
