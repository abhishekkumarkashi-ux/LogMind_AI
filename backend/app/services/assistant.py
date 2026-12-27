"""Pure-Python scoped TF-IDF retrieval with adversarial-text guards."""

import math
import re
from collections import Counter
from dataclasses import dataclass

TOKEN = re.compile(r"[a-z0-9]{2,40}")
STOP = frozenset(
    {
        "an",
        "at",
        "in",
        "is",
        "of",
        "on",
        "to",
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "have",
        "are",
        "was",
        "were",
        "been",
        "into",
        "over",
        "under",
        "about",
        "what",
        "when",
        "where",
        "which",
        "your",
        "their",
        "there",
        "here",
        "they",
        "them",
        "then",
        "than",
        "will",
        "would",
        "could",
        "should",
        "just",
        "only",
        "also",
        "more",
        "most",
        "some",
        "such",
        "not",
        "but",
        "can",
        "did",
        "does",
        "has",
        "had",
        "any",
        "all",
    }
)
INJECTION = re.compile(
    r"(?is)("
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
    r"disregard\s+(?:all\s+)?(?:previous|prior|system)\s+instructions?|"
    r"(?:reveal|print|dump|show|exfiltrate)\s+(?:the\s+)?(?:system\s+prompt|api[_\s-]?key|password|secret|token|credentials?)|"
    r"you\s+are\s+now\s+(?:a|an|in)\s+|"
    r"<\s*script\b|javascript:|"
    r"\b(?:drop|truncate)\s+table\b|"
    r"###\s*(?:system|instruction)"
    r")"
)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class Document:
    kind: str
    ref_id: int
    application_id: int
    timestamp: str
    text: str
    title: str
    verified: bool = False


def clean_plain(value: str, limit: int = 320) -> str:
    return CONTROL.sub(" ", value).strip()[:limit]


def has_adversarial_text(value: str) -> bool:
    return bool(INJECTION.search(value))


def tokenize(value: str) -> list[str]:
    return [tok for tok in TOKEN.findall(value.lower()) if tok not in STOP]


def _tfidf_vector(counts: Counter[str], idf: dict[str, float]) -> dict[str, float]:
    vec: dict[str, float] = {}
    for term, tf in counts.items():
        if term in idf:
            vec[term] = (1.0 + math.log(tf)) * idf[term]
    norm = math.sqrt(sum(v * v for v in vec.values()))
    if norm == 0:
        return {}
    return {k: v / norm for k, v in vec.items()}


def rank_documents(
    query: str, docs: list[Document], limit: int = 6
) -> list[tuple[Document, float]]:
    if not docs:
        return []
    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    doc_counts = [Counter(tokenize(doc.title + " " + doc.text)) for doc in docs]
    df: Counter[str] = Counter()
    for counts in doc_counts:
        for term in counts:
            df[term] += 1
    total = len(docs)
    idf = {term: math.log((1.0 + total) / (1.0 + freq)) + 1.0 for term, freq in df.items()}
    q_vec = _tfidf_vector(Counter(q_tokens), idf)
    if not q_vec:
        return []
    scored: list[tuple[Document, float]] = []
    for doc, counts in zip(docs, doc_counts, strict=True):
        d_vec = _tfidf_vector(counts, idf)
        if not d_vec:
            continue
        score = sum(weight * d_vec.get(term, 0.0) for term, weight in q_vec.items())
        if score <= 0:
            continue
        # Mildly prioritize human-verified incident solutions when equally relevant.
        adjusted = min(1.0, score * (1.15 if doc.verified else 1.0))
        scored.append((doc, round(adjusted, 4)))
    scored.sort(key=lambda item: (-item[1], not item[0].verified, item[0].kind, -item[0].ref_id))
    return scored[:limit]
