"""Generate a support answer from retrieved passages.

This is the RAG generate step. It writes a reply from retrieved evidence
instead of returning the raw passage list. Gemini can replace this when a key
is present; the local generator keeps the public demo complete at $0.
"""

from __future__ import annotations

import re
from typing import List, Sequence, Tuple

from grounded_or_not.checker import content_tokens, has_negation, split_claims

from .retrieve import QUERY_EXPANSIONS, Passage

YES_NO = re.compile(r"^(can|could|do|does|is|are|will|would|did)\b", re.I)
DENY_MARKERS = (
    "cannot",
    "can't",
    "non-refundable",
    "not refunded",
    "not cover",
    "closed",
    "never asks",
    "only if",
)


def cite(sentence: str, index: int) -> str:
    sentence = sentence.strip()
    if sentence.endswith((".", "!", "?")):
        return "{0} [{1}]{2}".format(sentence[:-1], index, sentence[-1])
    return "{0} [{1}].".format(sentence, index)


def expanded_tokens(question: str) -> set:
    tokens = set(content_tokens(question))
    for token in list(tokens):
        tokens.update(QUERY_EXPANSIONS.get(token, []))
    return tokens


def evidence_sentences(question: str, passages: Sequence[Passage]) -> List[Tuple[int, str]]:
    query_tokens = expanded_tokens(question)
    candidates = []
    for index, passage in enumerate(passages, start=1):
        for sentence in split_claims(passage.text):
            if sentence.strip() == passage.title:
                continue
            overlap = len(query_tokens & set(content_tokens(sentence)))
            if overlap:
                candidates.append((overlap, index, sentence))
    if not candidates:
        if not passages:
            return []
        body = [sentence for sentence in split_claims(passages[0].text) if sentence.strip() != passages[0].title]
        return [(1, body[0])] if body else []
    best = max(item[0] for item in candidates)
    chosen: List[Tuple[int, str]] = []
    for overlap, index, sentence in candidates:
        if overlap < best:
            continue
        chosen.append((index, sentence))
        if len(chosen) >= 2:
            break
    return chosen


def denied(sentence: str) -> bool:
    lowered = sentence.lower()
    return any(marker in lowered for marker in DENY_MARKERS) or (
        has_negation(sentence) and any(word in lowered for word in ("refund", "return", "cover", "cash", "available"))
    )


def generate_answer(question: str, passages: Sequence[Passage]) -> str:
    evidence = evidence_sentences(question, passages)
    if not evidence:
        return ""
    if YES_NO.search(question.strip()):
        denying = [item for item in evidence if denied(item[1])]
        if denying:
            evidence = denying + [item for item in evidence if item not in denying]
        lead = "No, " if denied(evidence[0][1]) else "Yes, "
        parts = [cite(sentence, index) for index, sentence in evidence]
        first = parts[0]
        answer = lead + first[0].lower() + first[1:]
        if len(parts) > 1:
            answer = answer + " " + " ".join(parts[1:])
        return answer.strip()
    return " ".join(cite(sentence, index) for index, sentence in evidence)
