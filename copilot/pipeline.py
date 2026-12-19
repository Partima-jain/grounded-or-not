"""End-to-end ask path: retrieve, refuse or answer, then check groundedness."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

from grounded_or_not.checker import check, content_tokens

from .answer import REFUSAL, build_answer
from .retrieve import BM25Index, Passage, PassageStore, load_document, overlap_ratio, split_passages

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOC = ROOT / "data" / "northline_help.md"
DEFAULT_DB = ROOT / "data" / "passages.sqlite"
MIN_SCORE = 1.15
MIN_OVERLAP = 0.34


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

    def ask(self, question: str) -> Dict[str, object]:
        started = time.perf_counter()
        question = (question or "").strip()
        if not question:
            raise ValueError("question is empty")

        hits = self.retrieve(question)
        refusal = self.should_refuse(question, hits)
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
                "latency_ms": latency_ms,
            }

        top_score = float(hits[0]["score"]) or 1.0
        usable = [
            item
            for item in hits
            if float(item["overlap"]) >= MIN_OVERLAP and float(item["score"]) >= 0.55 * top_score
        ] or hits[:1]
        passages = [Passage(id=item["id"], title=item["title"], text=item["text"]) for item in usable]
        built = build_answer(question, passages)
        answer = built["text"]
        refused = answer == REFUSAL
        groundedness = None if refused else check(self.document, answer, include_omissions=False).to_dict()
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
            "latency_ms": latency_ms,
        }
