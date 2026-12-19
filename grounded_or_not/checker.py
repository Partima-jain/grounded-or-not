"""Deterministic claim checker.

Each sentence in the answer is treated as a claim. A claim is compared with
the reference using stemmed content words, numbers, and nearby polarity
(negation). No model or paid API is involved.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

STOPWORDS = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "but",
    "if",
    "then",
    "else",
    "when",
    "while",
    "of",
    "to",
    "in",
    "on",
    "at",
    "by",
    "for",
    "from",
    "with",
    "as",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "being",
    "am",
    "do",
    "does",
    "did",
    "done",
    "can",
    "could",
    "may",
    "might",
    "must",
    "shall",
    "should",
    "will",
    "would",
    "have",
    "has",
    "had",
    "it",
    "its",
    "this",
    "that",
    "these",
    "those",
    "you",
    "your",
    "we",
    "our",
    "they",
    "their",
    "them",
    "he",
    "she",
    "his",
    "her",
    "i",
    "me",
    "my",
    "us",
    "who",
    "whom",
    "which",
    "what",
    "where",
    "how",
    "why",
    "also",
    "just",
    "only",
    "very",
    "more",
    "most",
    "some",
    "any",
    "all",
    "each",
    "every",
    "both",
    "into",
    "over",
    "after",
    "before",
    "than",
    "so",
    "too",
    "there",
    "here",
    "about",
    "up",
    "out",
    "please",
    "thanks",
    "thank",
    "hi",
    "hello",
    "yes",
    "ok",
    "okay",
    "get",
    "got",
    "go",
    "goes",
    "went",
    "back",
    "including",
    "include",
    "via",
    "per",
}

NEGATIONS = {
    "not",
    "no",
    "never",
    "none",
    "nobody",
    "nothing",
    "neither",
    "nor",
    "cannot",
    "cant",
    "without",
    "non",
    "unable",
    "except",
}

NUMBER_WORDS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
    "hundred": "100",
}

TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
CONTRACTIONS = (
    ("can't", "cannot"),
    ("won't", "will not"),
    ("n't", " not"),
    ("'re", " are"),
    ("'ve", " have"),
    ("'ll", " will"),
    ("'d", " would"),
)


@dataclass
class ClaimVerdict:
    claim: str
    verdict: str
    reason: str
    evidence: Optional[str]
    coverage: float
    missing_terms: List[str] = field(default_factory=list)
    missing_numbers: List[str] = field(default_factory=list)


@dataclass
class Report:
    claims: List[ClaimVerdict]
    omissions: List[str]
    summary: Dict[str, int]

    def to_dict(self) -> Dict[str, object]:
        return {
            "summary": self.summary,
            "claims": [asdict(claim) for claim in self.claims],
            "omissions": self.omissions,
        }


def normalize(text: str) -> str:
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("/", " ")
    text = text.lower()
    for source, target in CONTRACTIONS:
        text = text.replace(source, target)
    return text


def stem(word: str) -> str:
    if word.isdigit() or len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("able") and len(word) > 6:
        return word[:-4]
    if word.endswith("ible") and len(word) > 6:
        return word[:-4]
    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        if len(base) >= 2 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if word.endswith("ed") and len(word) > 4:
        base = word[:-2]
        if len(base) >= 2 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if word == "always":
        return word
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        return word[:-1]
    return word


def raw_tokens(text: str) -> List[str]:
    tokens: List[str] = []
    for match in TOKEN_RE.findall(normalize(text)):
        parts = match.split("-") if "-" in match else [match]
        for part in parts:
            if part in NUMBER_WORDS:
                tokens.append(NUMBER_WORDS[part])
            else:
                tokens.append(part)
    return tokens


def content_tokens(text: str) -> List[str]:
    tokens = []
    for token in raw_tokens(text):
        if token in STOPWORDS or token in NEGATIONS:
            continue
        tokens.append(stem(token))
    return tokens


def split_claims(text: str) -> List[str]:
    chunks = [chunk.strip(" \t-*•") for chunk in SENTENCE_RE.split(text.strip())]
    return [chunk for chunk in chunks if chunk]


def unique(items: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def numbers_in(text: str) -> List[str]:
    return [token for token in raw_tokens(text) if token.isdigit()]


def has_negation(text: str) -> bool:
    return any(token in NEGATIONS or token.endswith("n't") for token in raw_tokens(text))


def coverage_score(claim_tokens: Sequence[str], reference_tokens: Set[str]) -> Tuple[float, List[str]]:
    if not claim_tokens:
        return 0.0, []
    missing = [token for token in unique(claim_tokens) if token not in reference_tokens]
    present = len(unique(claim_tokens)) - len(missing)
    return present / float(len(unique(claim_tokens))), missing


def best_evidence(claim_tokens: Sequence[str], reference_sentences: Sequence[str]) -> Tuple[Optional[str], float]:
    claim_set = set(claim_tokens)
    best_sentence = None
    best_overlap = 0
    best_score = 0.0
    for sentence in reference_sentences:
        sentence_set = set(content_tokens(sentence))
        if not sentence_set or not claim_set:
            continue
        overlap = len(claim_set & sentence_set)
        recall = overlap / float(len(claim_set))
        if overlap > best_overlap or (overlap == best_overlap and recall > best_score):
            best_overlap = overlap
            best_score = recall
            best_sentence = sentence
    if best_overlap < 2 and best_score < 0.34:
        return None, 0.0
    return best_sentence, best_score


def number_windows(text: str, radius: int = 4) -> List[Tuple[str, Set[str]]]:
    tokens = raw_tokens(text)
    windows: List[Tuple[str, Set[str]]] = []
    for index, token in enumerate(tokens):
        if not token.isdigit():
            continue
        start = max(0, index - radius)
        end = min(len(tokens), index + radius + 1)
        neighbors = {
            stem(item)
            for item in tokens[start:end]
            if item != token and item not in STOPWORDS and item not in NEGATIONS and not item.isdigit()
        }
        windows.append((token, neighbors))
    return windows


def number_conflict(claim: str, reference: str, reference_sentences: Sequence[str]) -> Tuple[Optional[str], Optional[str]]:
    reference_windows = number_windows(reference)
    reference_numbers = set(numbers_in(reference))
    for number, neighbors in number_windows(claim):
        if number in reference_numbers:
            continue
        for ref_number, ref_neighbors in reference_windows:
            shared = neighbors & ref_neighbors
            if shared and ref_number != number:
                topic = ", ".join(sorted(shared)[:3])
                reason = "the answer uses {0} near [{1}], but the reference uses {2}".format(
                    number, topic, ref_number
                )
                evidence = next(
                    (sentence for sentence in reference_sentences if ref_number in numbers_in(sentence)),
                    None,
                )
                return reason, evidence
    return None, None


def polarity_conflict(claim: str, evidence: Optional[str], evidence_score: float) -> Optional[str]:
    if not evidence or evidence_score < 0.2:
        return None
    claim_neg = has_negation(claim)
    evidence_neg = has_negation(evidence)
    if claim_neg != evidence_neg:
        return "the claim and the closest reference sentence disagree on yes/no or allowed/not allowed"
    return None


def verdict_for_claim(claim: str, reference: str, reference_sentences: Sequence[str], reference_tokens: Set[str]) -> ClaimVerdict:
    claim_tokens = content_tokens(claim)
    coverage, missing_terms = coverage_score(claim_tokens, reference_tokens)
    evidence, evidence_score = best_evidence(claim_tokens, reference_sentences)
    claim_numbers = unique(numbers_in(claim))
    reference_numbers = set(numbers_in(reference))
    missing_numbers = [number for number in claim_numbers if number not in reference_numbers]

    conflict, conflict_evidence = number_conflict(claim, reference, reference_sentences)
    if conflict:
        return ClaimVerdict(
            claim=claim,
            verdict="contradicted",
            reason=conflict,
            evidence=conflict_evidence or evidence,
            coverage=round(coverage, 3),
            missing_terms=missing_terms,
            missing_numbers=missing_numbers,
        )

    polarity = polarity_conflict(claim, evidence, evidence_score)
    if polarity and coverage >= 0.4:
        return ClaimVerdict(
            claim=claim,
            verdict="contradicted",
            reason=polarity,
            evidence=evidence,
            coverage=round(coverage, 3),
            missing_terms=missing_terms,
            missing_numbers=missing_numbers,
        )

    if missing_numbers and coverage >= 0.4:
        return ClaimVerdict(
            claim=claim,
            verdict="unsupported",
            reason="the claim uses numbers that do not appear in the reference: {0}".format(
                ", ".join(missing_numbers)
            ),
            evidence=evidence,
            coverage=round(coverage, 3),
            missing_terms=missing_terms,
            missing_numbers=missing_numbers,
        )

    if coverage >= 0.75 and not missing_numbers:
        return ClaimVerdict(
            claim=claim,
            verdict="supported",
            reason="most of the claim's terms appear in the reference",
            evidence=evidence,
            coverage=round(coverage, 3),
            missing_terms=missing_terms,
            missing_numbers=missing_numbers,
        )

    if coverage >= 0.4:
        return ClaimVerdict(
            claim=claim,
            verdict="partial",
            reason="some terms match the reference, but others do not",
            evidence=evidence,
            coverage=round(coverage, 3),
            missing_terms=missing_terms,
            missing_numbers=missing_numbers,
        )

    reason = "few of the claim's terms appear in the reference"
    if missing_terms:
        reason = "these terms are not in the reference: {0}".format(", ".join(missing_terms[:8]))
    return ClaimVerdict(
        claim=claim,
        verdict="unsupported",
        reason=reason,
        evidence=evidence,
        coverage=round(coverage, 3),
        missing_terms=missing_terms,
        missing_numbers=missing_numbers,
    )


def find_omissions(reference_sentences: Sequence[str], answer: str) -> List[str]:
    answer_tokens = set(content_tokens(answer))
    omissions: List[str] = []
    for sentence in reference_sentences:
        tokens = unique(content_tokens(sentence))
        if len(tokens) < 3 or not sentence.endswith((".", "!", "?")):
            continue
        present = sum(1 for token in tokens if token in answer_tokens)
        if present / float(len(tokens)) < 0.5:
            omissions.append(sentence)
    return omissions


def summarize(claims: Sequence[ClaimVerdict]) -> Dict[str, int]:
    summary = {
        "supported": 0,
        "partial": 0,
        "unsupported": 0,
        "contradicted": 0,
        "total": len(claims),
    }
    for claim in claims:
        summary[claim.verdict] = summary.get(claim.verdict, 0) + 1
    return summary


def check(reference: str, answer: str, include_omissions: bool = True) -> Report:
    if not reference.strip():
        raise ValueError("reference text is empty")
    if not answer.strip():
        raise ValueError("answer text is empty")

    reference_sentences = [
        sentence for sentence in split_claims(reference) if sentence.endswith((".", "!", "?"))
    ] or split_claims(reference)
    reference_tokens = set(content_tokens(reference))
    claims = [
        verdict_for_claim(claim, reference, reference_sentences, reference_tokens)
        for claim in split_claims(answer)
    ]
    omissions = find_omissions(reference_sentences, answer) if include_omissions else []
    return Report(claims=claims, omissions=omissions, summary=summarize(claims))
