"""End-to-end ask path: retrieve, refuse or answer, then check groundedness."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import re

from grounded_or_not.checker import check, content_tokens

from .answer import REFUSAL, build_answer
from .retrieve import BM25Index, Passage, PassageStore, load_document, overlap_ratio, split_passages

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT / "data" / "northline_help.md"
DEFAULT_DB = ROOT / "data" / "passages.sqlite"
MIN_SCORE = 1.15
MIN_OVERLAP = 0.34


def claim_text(answer: str) -> str:
    text = re.sub(r"^(Yes|No),\s+", "", answer.strip(), flags=re.I)
    return re.sub(r"\s*\[\d+\]", "", text)


class Copilot:
    def __init__(self, document_path: Path = DEFAULT_DOC, db_path: Path = DEFAULT_DB) -> None:
        self.document_path = document_path
        self.document = load_document(document_path)
        self.store = PassageStore(db_path)
        passages = split_passages(self.document)
        self.store.replace_all(passages)
        self.passages = self.store.all()
        self.index = BM25Index(self.passages)

    def retrieve(self, question: str, k: int = 3) -> List[Dict[str, object]]:
        hits = []
        for passage, score in self.index.search(question, k=k):
            hits.append(
                {
                    "id": passage.id,
                    "title": passage.title,
                    "text": passage.text,
                    "score": round(score, 3),
                    "overlap": round(overlap_ratio(question, passage.text), 3),
                }
            )
        return hits

    def should_refuse(self, question: str, hits: List[Dict[str, object]]) -> Optional[str]:
        if not content_tokens(question):
            return "The question has no searchable terms."
        if not hits:
            return "No passages were retrieved."
        top = hits[0]
        if float(top["score"]) < MIN_SCORE or float(top["overlap"]) < MIN_OVERLAP:
            return "Retrieval was too weak to answer from the help document."
        return None

    def contextualize(self, question: str, history: Optional[List[dict]] = None) -> str:
        history = history or []
        tokens = content_tokens(question)
        follow_up = question.lower().startswith(("what about", "how about", "and ", "what if"))
        if history and (follow_up or len(tokens) < 3):
            previous = [turn.get("content", "") for turn in history if turn.get("role") == "user"]
            if previous:
                return "{0} {1}".format(previous[-1], question)
        return question

    def ask(self, question: str, history: Optional[List[dict]] = None) -> Dict[str, object]:
        started = time.perf_counter()
        question = (question or "").strip()
        if not question:
            raise ValueError("question is empty")

        retrieval_query = self.contextualize(question, history)
        hits = self.retrieve(retrieval_query)
        refusal = self.should_refuse(retrieval_query, hits)
        if refusal:
            latency_ms = int((time.perf_counter() - started) * 1000)
            return {
                "question": question,
                "refused": True,
                "refusal_reason": refusal,
                "answer": REFUSAL,
                "answer_mode": "refuse",
                "passages": hits,
                "citations": [],
                "groundedness": None,
                "pipeline": [
                    {"stage": "retrieve", "detail": "weak or empty retrieval"},
                    {"stage": "refuse", "detail": refusal},
                ],
                "latency_ms": latency_ms,
            }

        top_score = float(hits[0]["score"]) or 1.0
        usable = [
            item
            for item in hits
            if float(item["overlap"]) >= MIN_OVERLAP and float(item["score"]) >= 0.55 * top_score
        ] or hits[:1]
        passages = [Passage(id=item["id"], title=item["title"], text=item["text"]) for item in usable]
        built = build_answer(retrieval_query, passages, history=history)
        answer = built["text"]
        refused = answer == REFUSAL
        groundedness = None if refused else check(self.document, claim_text(answer), include_omissions=False).to_dict()
        cited = [item for index, item in enumerate(usable, start=1) if "[{0}]".format(index) in answer]
        latency_ms = int((time.perf_counter() - started) * 1000)
        return {
            "question": question,
            "refused": refused,
            "refusal_reason": "The model or extractor found no usable answer in the retrieved passages." if refused else None,
            "answer": answer,
            "answer_mode": built["mode"],
            "passages": hits,
            "citations": cited or usable,
            "groundedness": groundedness,
            "pipeline": [
                {"stage": "retrieve", "detail": "{0} passages".format(len(hits))},
                {"stage": "generate", "detail": built["mode"]},
                {"stage": "cite", "detail": "{0} citations".format(len(cited or usable))},
                {
                    "stage": "check",
                    "detail": "refused" if refused else "groundedness checked",
                },
            ],
            "latency_ms": latency_ms,
        }
