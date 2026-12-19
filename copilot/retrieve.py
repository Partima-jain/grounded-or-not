"""BM25 retrieval over help-doc passages stored in SQLite."""

from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

from grounded_or_not.checker import content_tokens

HEADING_RE = re.compile(r"^##\s+(.+)$", re.M)
QUERY_EXPANSIONS = {
    "card": ["payment"],
    "open": ["available", "hour"],
    "saturday": ["weekend"],
    "sunday": ["weekend"],
    "hours": ["hour"],
}


@dataclass
class Passage:
    id: str
    title: str
    text: str


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "section"


def split_passages(document: str) -> List[Passage]:
    matches = list(HEADING_RE.finditer(document))
    passages: List[Passage] = []
    if not matches:
        text = document.strip()
        if text:
            passages.append(Passage(id="document", title="Document", text=text))
        return passages

    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(document)
        title = match.group(1).strip()
        body = document[start:end].strip()
        text = "{0}\n{1}".format(title, body).strip()
        passages.append(Passage(id=slugify(title), title=title, text=text))
    return passages


class PassageStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS passages (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    text TEXT NOT NULL
                )
                """
            )

    def replace_all(self, passages: Sequence[Passage]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM passages")
            conn.executemany(
                "INSERT INTO passages (id, title, text) VALUES (?, ?, ?)",
                [(item.id, item.title, item.text) for item in passages],
            )

    def all(self) -> List[Passage]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, title, text FROM passages").fetchall()
        return [Passage(id=row["id"], title=row["title"], text=row["text"]) for row in rows]


class BM25Index:
    def __init__(self, passages: Sequence[Passage], k1: float = 1.5, b: float = 0.75) -> None:
        self.passages = list(passages)
        self.k1 = k1
        self.b = b
        self.doc_tokens = [content_tokens(item.text) for item in self.passages]
        self.doc_len = [len(tokens) or 1 for tokens in self.doc_tokens]
        self.avgdl = sum(self.doc_len) / float(len(self.doc_len) or 1)
        self.df: Dict[str, int] = {}
        for tokens in self.doc_tokens:
            for token in set(tokens):
                self.df[token] = self.df.get(token, 0) + 1
        self.n_docs = len(self.passages)

    def idf(self, token: str) -> float:
        df = self.df.get(token, 0)
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score(self, query_tokens: Sequence[str], doc_index: int) -> float:
        tokens = self.doc_tokens[doc_index]
        if not tokens or not query_tokens:
            return 0.0
        tf: Dict[str, int] = {}
        for token in tokens:
            tf[token] = tf.get(token, 0) + 1
        score = 0.0
        length = self.doc_len[doc_index]
        for token in query_tokens:
            freq = tf.get(token, 0)
            if not freq:
                continue
            denom = freq + self.k1 * (1.0 - self.b + self.b * length / self.avgdl)
            score += self.idf(token) * (freq * (self.k1 + 1.0) / denom)
        return score

    def expand(self, query: str) -> List[str]:
        tokens = content_tokens(query)
        expanded = list(tokens)
        for token in tokens:
            for extra in QUERY_EXPANSIONS.get(token, []):
                if extra not in expanded:
                    expanded.append(extra)
        return expanded

    def search(self, query: str, k: int = 3) -> List[Tuple[Passage, float]]:
        query_tokens = self.expand(query)
        ranked = []
        for index, passage in enumerate(self.passages):
            ranked.append((passage, self.score(query_tokens, index)))
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[:k]


def overlap_ratio(query: str, passage_text: str) -> float:
    query_tokens = set(content_tokens(query))
    if not query_tokens:
        return 0.0
    passage_tokens = set(content_tokens(passage_text))
    matched = 0
    for token in query_tokens:
        options = {token, *QUERY_EXPANSIONS.get(token, [])}
        if options & passage_tokens:
            matched += 1
    return matched / float(len(query_tokens))


def load_document(path: Path) -> str:
    return path.read_text(encoding="utf-8")
