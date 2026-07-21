#!/usr/bin/env python3
"""Local Cognee worker for TAARS retrieval experiments.

Run this in a separate virtualenv created from requirements-cognee-worker.txt.
TAARS talks to it over HTTP so Cognee's dependency stack does not constrain the
main backend environment.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field


app = FastAPI(title="TAARS Cognee Worker")


class IndexRequest(BaseModel):
    dataset: str = Field(min_length=1)
    documents: list[str] = Field(default_factory=list)
    node_set: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    dataset: str = Field(min_length=1)
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=100)


@app.get("/health")
async def health() -> dict[str, Any]:
    import cognee

    return {
        "ok": True,
        "cognee_module": getattr(cognee, "__file__", ""),
        "cognee_version": getattr(cognee, "__version__", "unknown"),
    }


@app.post("/index")
async def index(request: IndexRequest) -> dict[str, Any]:
    import cognee

    if request.documents:
        await cognee.add(
            request.documents,
            dataset_name=request.dataset,
            node_set=request.node_set or None,
        )
        await cognee.cognify(
            datasets=[request.dataset],
            incremental_loading=False,
        )
    return {
        "dataset": request.dataset,
        "chunk_count": len(request.documents),
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/search")
async def search(request: SearchRequest) -> dict[str, Any]:
    import cognee
    from cognee import SearchType

    results = await cognee.search(
        request.question,
        query_type=SearchType.CHUNKS,
        datasets=[request.dataset],
        top_k=request.top_k,
        only_context=True,
    )
    return {"dataset": request.dataset, "results": results}
