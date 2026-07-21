"""Question decomposition and domain gating before profile retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field

from backend.config import settings
from backend.core.llm_client import complete_structured_response


OFF_DOMAIN_RE = re.compile(
    r"\b("
    r"weather|temperature|forecast|current location|"
    r"news|stock|price|recipe|pancake|medical|legal|diagnose|prescribe"
    r")\b",
    re.IGNORECASE,
)
PROFILE_DOMAIN_RE = re.compile(
    r"\b("
    r"experience|work|job|role|project|built|build|skill|technology|tech|education|study|"
    r"school|university|certification|achievement|award|interest|profile|portfolio|resume|"
    r"amrut|he|his|they|their"
    r")\b",
    re.IGNORECASE,
)
SUBQUESTION_SPLIT_RE = re.compile(
    r"\?\s+|(?:,\s*)?\band\b\s+(?=(?:what|where|when|who|why|how|does|did|can)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PlannedSubquestion:
    text: str
    allowed: bool
    domain: str
    reason: str


@dataclass(frozen=True)
class QuestionPlan:
    subquestions: list[PlannedSubquestion]

    @property
    def allowed(self) -> list[PlannedSubquestion]:
        return [item for item in self.subquestions if item.allowed]

    @property
    def disallowed(self) -> list[PlannedSubquestion]:
        return [item for item in self.subquestions if not item.allowed]


class QuestionPlanner(Protocol):
    async def plan(self, question: str) -> QuestionPlan: ...


class PlannerSubquestionResponse(BaseModel):
    text: str = Field(min_length=1)
    allowed: bool
    domain: str
    reason: str


class PlannerResponse(BaseModel):
    subquestions: list[PlannerSubquestionResponse]


def _clean_subquestion(value: str) -> str:
    return value.strip(" ,.;\n\t")


def split_subquestions(question: str) -> list[str]:
    parts = [_clean_subquestion(part) for part in SUBQUESTION_SPLIT_RE.split(question)]
    meaningful = [part for part in parts if part]
    if not meaningful:
        return [_clean_subquestion(question)]
    return meaningful


def classify_subquestion(text: str) -> PlannedSubquestion:
    if OFF_DOMAIN_RE.search(text):
        return PlannedSubquestion(
            text=text,
            allowed=False,
            domain="external_or_live",
            reason="Requires live, external, or non-profile information.",
        )
    if PROFILE_DOMAIN_RE.search(text):
        return PlannedSubquestion(
            text=text,
            allowed=True,
            domain="profile",
            reason="Asks about owner-approved profile information.",
        )
    return PlannedSubquestion(
        text=text,
        allowed=True,
        domain="profile",
        reason="No off-domain requirement detected; retrieve only owner-approved profile evidence.",
    )


def deterministic_question_plan(question: str) -> QuestionPlan:
    return QuestionPlan([classify_subquestion(part) for part in split_subquestions(question)])


def _planner_prompt() -> str:
    return """Break a visitor message into atomic subquestions and classify whether each can be answered
by an assistant that may only use Amrut's published profile: experience, projects, skills, education,
certifications, achievements, and approved interests.

Mark allowed=false for live/current data, weather, current location tracking, news, prices, generic web
facts, medical/legal advice, recipes, or anything that needs facts outside the published profile.
Return JSON matching the requested schema. Do not answer the question."""


class DefaultQuestionPlanner:
    async def plan(self, question: str) -> QuestionPlan:
        fallback = deterministic_question_plan(question)
        if (
            not settings.enable_llm_question_planner
            or not settings.llm_api_key
            or settings.llm_api_key.startswith("sk-...")
        ):
            return fallback
        try:
            response = await complete_structured_response(
                _planner_prompt(),
                question,
                PlannerResponse,
                max_tokens=1_200,
            )
        except Exception:
            return fallback

        planned = [
            PlannedSubquestion(
                text=item.text,
                allowed=item.allowed,
                domain=item.domain,
                reason=item.reason,
            )
            for item in response.subquestions
            if item.text.strip()
        ]
        return QuestionPlan(planned) if planned else fallback


DEFAULT_QUESTION_PLANNER = DefaultQuestionPlanner()
