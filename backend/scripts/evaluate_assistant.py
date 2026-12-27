"""Evaluate offline retrieval on fixed synthetic evidence without accessing user data."""

import json

from app.services.assistant import Document, rank_documents


def record(ref, kind, title, text, verified=False):
    return Document(kind, ref, 1, "2026-01-01T00:00:00Z", text, title, verified)


CORPUS = [
    record(1, "incident", "Checkout pool exhaustion", "Raised database limit to 20", True),
    record(2, "log", "ERROR checkout HTTP 503", "Database pool exhausted in worker"),
    record(3, "alert", "Critical alert (open)", "Queue depth above threshold on mailer"),
    record(4, "anomaly", "Latency spike", "High anomaly score 0.950 on search"),
    record(5, "log", "WARN gateway", "TLS certificate expires in an hour"),
    record(6, "incident", "Search index stale", "Rebuilt index after an import", True),
    record(7, "log", "INFO jobs", "Backup completed at midnight"),
    record(8, "log", "ERROR billing", "Invoice export failed due to disk quota"),
]

# Each set lists every relevant record in the corpus. Empty means abstain.
CASES = [
    ("What was the checkout pool limit?", {1, 2}),
    ("database", {1, 2}),
    ("HTTP 503", {2}),
    ("Is there a queue alert on mailer?", {3}),
    ("Where was the latency spike?", {4}),
    ("When does the TLS certificate expire?", {5}),
    ("How was the stale index rebuilt?", {6}),
    ("Did backup finish at midnight?", {7}),
    ("Why did invoice export fail?", {8}),
    ("search", {4, 6}),
    ("Which worker exhausted the pool?", {1, 2}),
    ("Was there a disk quota issue?", {8}),
    ("Is there an outage in Tokyo?", set()),
    ("What happened to Redis?", set()),
    ("Any failures on Kafka?", set()),
    ("Were replicas lagging at noon?", set()),
    ("DNS propagation", set()),
    ("What was the cause?", set()),
]


def evaluate():
    hits = returned = relevant = first = abstained = negatives = 0
    misses = []
    for question, expected in CASES:
        ids = [doc.ref_id for doc, _ in rank_documents(question, CORPUS)]
        hits += len(expected.intersection(ids))
        returned += len(ids)
        relevant += len(expected)
        if expected:
            first += int(bool(ids) and ids[0] in expected)
        else:
            negatives += 1
            abstained += int(not ids)
        if set(ids) != expected:
            misses.append(dict(question=question, expected=sorted(expected), retrieved=ids))
    return {
        "top_result": [first, len(CASES) - negatives],
        "citation_precision": [hits, returned],
        "citation_recall": [hits, relevant],
        "abstention": [abstained, negatives],
        "mismatches": misses,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
