#!/usr/bin/env python3
"""Run a small retrieval-quality eval against a running TAARS API."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "backend" / "evals" / "retrieval_cases.json"


def _load_cases(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        cases = json.load(handle)
    if not isinstance(cases, list):
        raise ValueError("Retrieval eval cases must be a JSON list.")
    return cases


def _matches_expected_types(
    selected_types: set[str],
    expected_types: list[str],
    expected_status: str,
) -> bool:
    if expected_status == "UNANSWERABLE":
        return not selected_types
    return bool(selected_types & set(expected_types))


def _run_case(client: httpx.Client, case: dict[str, Any]) -> tuple[bool, str]:
    response = client.post(
        "/profile/retrieval-debug",
        json={"question": case["question"]},
    )
    response.raise_for_status()
    body = response.json()
    selected = body.get("selected_evidence", [])
    selected_types = {item["source_type"] for item in selected}
    selected_ids = {item["source_id"] for item in selected}

    expected_status = case["expected_status"]
    expected_types = case.get("expected_source_types", [])
    forbidden_ids = set(case.get("forbidden_source_ids", []))

    status_ok = body["answer_status"] == expected_status
    types_ok = _matches_expected_types(selected_types, expected_types, expected_status)
    forbidden_ok = not (selected_ids & forbidden_ids)
    ok = status_ok and types_ok and forbidden_ok

    top = body["candidates"][0] if body.get("candidates") else None
    detail = (
        f"{case['id']}: expected={expected_status} actual={body['answer_status']} "
        f"selected_types={sorted(selected_types)}"
    )
    if top:
        detail += (
            f" top={top['source_type']}:{top['title']} "
            f"relevance={top['final_relevance']:.3f}"
        )
    return ok, detail


def main() -> int:
    cases_path = Path(os.getenv("TAARS_RETRIEVAL_EVAL_CASES", str(DEFAULT_CASES)))
    base_url = os.getenv("TAARS_API_BASE_URL", "http://localhost:8000/api/v1")
    api_key = os.getenv("TAARS_API_KEY", "dev-key")

    cases = _load_cases(cases_path)
    failures = 0
    with httpx.Client(
        base_url=base_url,
        headers={"X-API-Key": api_key},
        timeout=10,
    ) as client:
        for case in cases:
            try:
                ok, detail = _run_case(client, case)
            except Exception as exc:
                ok, detail = False, f"{case.get('id', '<unknown>')}: ERROR {exc}"
            print(("PASS " if ok else "FAIL ") + detail)
            failures += 0 if ok else 1

    print(f"\n{len(cases) - failures}/{len(cases)} retrieval eval cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
