"""FastAPI app for the Grounded Support Copilot."""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from copilot.pipeline import Copilot

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RATE_LIMIT = 30
RATE_WINDOW_SEC = 600

app = FastAPI(title="Grounded Support Copilot", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

copilot = Copilot()
cache: Dict[str, dict] = {}
hits: Dict[str, Deque[float]] = defaultdict(deque)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    history: Optional[List[dict]] = None


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(ip: str) -> None:
    now = time.time()
    bucket = hits[ip]
    while bucket and now - bucket[0] > RATE_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try a demo question or wait a few minutes.")
    bucket.append(now)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "passages": len(copilot.passages),
        "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "cache_entries": len(cache),
    }


@app.get("/sample")
def sample() -> dict:
    return {
        "title": "Northline Help Center",
        "document": copilot.document,
        "passages": [{"id": item.id, "title": item.title, "text": item.text} for item in copilot.passages],
    }


@app.post("/ask")
def ask(payload: AskRequest, request: Request) -> dict:
    enforce_rate_limit(client_ip(request))
    key = payload.question.strip().lower()
    if key in cache and not payload.history:
        cached = dict(cache[key])
        cached["cached"] = True
        return cached
    try:
        result = copilot.ask(payload.question, history=payload.history)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result["cached"] = False
    cache[key] = result
    return result


if DOCS.exists():
    app.mount("/", StaticFiles(directory=str(DOCS), html=True), name="ui")
