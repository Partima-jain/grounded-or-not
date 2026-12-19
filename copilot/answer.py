"""Answer from retrieved passages. Gemini is optional; extractive mode is the $0 default."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Sequence

from grounded_or_not.checker import content_tokens, split_claims

from .generate import generate_answer
from .retrieve import Passage

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
REFUSAL = "I cannot answer that from the Northline help document. The retrieved passages do not cover this question."


def cite(sentence: str, index: int) -> str:
    sentence = sentence.strip()
    if sentence.endswith((".", "!", "?")):
        return "{0} [{1}]{2}".format(sentence[:-1], index, sentence[-1])
    return "{0} [{1}].".format(sentence, index)


def extractive_answer(question: str, passages: Sequence[Passage]) -> str:
    query_tokens = set(content_tokens(question))
    candidates = []
    for index, passage in enumerate(passages, start=1):
        for sentence in split_claims(passage.text):
            if sentence.strip() == passage.title:
                continue
            overlap = len(query_tokens & set(content_tokens(sentence)))
            if overlap:
                candidates.append((overlap, index, sentence))
    best = max((item[0] for item in candidates), default=0)
    chosen: List[str] = []
    for overlap, index, sentence in candidates:
        if overlap < best:
            continue
        cited = cite(sentence, index)
        if cited not in chosen:
            chosen.append(cited)
        if len(chosen) >= 3:
            break
    if not chosen and passages:
        first = split_claims(passages[0].text)
        body = [sentence for sentence in first if sentence.strip() != passages[0].title]
        if body:
            chosen.append(cite(body[0], 1))
    return " ".join(chosen[:4]).strip()


def gemini_answer(
    question: str,
    passages: Sequence[Passage],
    api_key: str,
    history: Optional[Sequence[dict]] = None,
) -> Optional[str]:
    context = []
    for index, passage in enumerate(passages, start=1):
        context.append("[{0}] {1}\n{2}".format(index, passage.title, passage.text))
    history_lines = []
    for turn in history or []:
        history_lines.append("{0}: {1}".format(turn.get("role", "user"), turn.get("content", "")))
    prompt = (
        "You are a support copilot. Answer only from the passages below. "
        "Write a short conversational reply, not a raw passage dump. "
        "Cite every sentence with [1], [2], or [3]. "
        "If the passages do not contain the answer, reply exactly: REFUSE\n\n"
        "History:\n{0}\n\nQuestion: {1}\n\nPassages:\n{2}".format(
            "\n".join(history_lines) or "(none)",
            question,
            "\n\n".join(context),
        )
    )
    url = "https://generativelanguage.googleapis.com/v1beta/models/{0}:generateContent".format(GEMINI_MODEL)
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    try:
        text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError):
        return None
    if not text or text.upper().startswith("REFUSE"):
        return REFUSAL
    return text


def build_answer(question: str, passages: Sequence[Passage], history: Optional[Sequence[dict]] = None) -> Dict[str, str]:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if api_key:
        generated = gemini_answer(question, passages, api_key, history=history)
        if generated:
            mode = "gemini" if generated != REFUSAL else "gemini-refuse"
            return {"text": generated, "mode": mode}
    text = generate_answer(question, passages)
    if not text:
        text = extractive_answer(question, passages)
    if not text:
        return {"text": REFUSAL, "mode": "generate-refuse"}
    return {"text": text, "mode": "grounded-generate"}
