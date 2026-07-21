#!/usr/bin/env python3
"""Validate that TAARS can use local open-source Cognee for retrieval A/B runs."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _json_print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _validate_taars_config() -> dict[str, Any]:
    from backend.config import settings
    from backend.knowledge_backend import knowledge_backend_by_name

    backend = knowledge_backend_by_name("cognee")
    return {
        "retrieval_backend": settings.retrieval_backend,
        "cognee_backend_name": backend.name,
        "cognee_backend_version": backend.version,
        "cognee_dataset_prefix": settings.cognee_dataset_prefix,
        "cognee_service_url": settings.cognee_service_url,
    }


def _worker_health(args: argparse.Namespace) -> dict[str, Any]:
    response = httpx.get(
        f"{args.cognee_service_url.rstrip('/')}/health",
        timeout=args.timeout,
    )
    response.raise_for_status()
    return response.json()


def _post(client: httpx.Client, path: str) -> dict[str, Any]:
    response = client.post(path)
    response.raise_for_status()
    return response.json()


def _api_smoke(args: argparse.Namespace) -> dict[str, Any]:
    result: dict[str, Any] = {}
    with httpx.Client(
        base_url=args.api_base_url,
        headers={"X-API-Key": args.api_key},
        timeout=args.timeout,
    ) as client:
        if args.index:
            index_body = _post(client, "/profile/index")
            result["index"] = {
                "indexed_version": index_body.get("indexed_version"),
                "indexed_backend_version": index_body.get("indexed_backend_version"),
                "chunk_count": index_body.get("chunk_count"),
                "is_stale": index_body.get("is_stale"),
            }
        if args.eval:
            eval_body = _post(client, "/profile/retrieval-eval")
            result["eval"] = {
                "total": eval_body.get("total"),
                "passed": eval_body.get("passed"),
                "failed": eval_body.get("failed"),
                "pass_rate": eval_body.get("pass_rate"),
                "category_results": eval_body.get("category_results", {}),
                "backend_summaries": eval_body.get("backend_summaries", {}),
            }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-base-url",
        default=os.getenv("TAARS_API_BASE_URL", "http://localhost:8000/api/v1"),
    )
    parser.add_argument(
        "--cognee-service-url",
        default=os.getenv("COGNEE_SERVICE_URL", "http://localhost:8765"),
    )
    parser.add_argument("--api-key", default=os.getenv("TAARS_API_KEY", "dev-key"))
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--worker-health", action="store_true", help="Check the isolated Cognee worker health endpoint.")
    parser.add_argument("--index", action="store_true", help="Call the running TAARS profile index endpoint.")
    parser.add_argument("--eval", action="store_true", help="Call the running TAARS retrieval eval endpoint.")
    args = parser.parse_args()

    payload: dict[str, Any] = {
        "cognee_worker": None,
        "taars_config": None,
        "api_smoke": None,
    }
    try:
        payload["taars_config"] = _validate_taars_config()
        if args.worker_health:
            payload["cognee_worker"] = _worker_health(args)
        if args.index or args.eval:
            payload["api_smoke"] = _api_smoke(args)
    except Exception as exc:
        payload["error"] = str(exc)
        _json_print(payload)
        return 1

    _json_print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
