"""Standalone NEXUS-AI-style document retrieval with a local sample corpus."""

from time import perf_counter

from config import connect

documents = ["Monitor service health", "Inspect application logs", "Compare error rates"]
with connect() as client:
    start = perf_counter()
    terms = {"application", "logs"}
    hits = [doc for doc in documents if terms.intersection(doc.lower().split())]
    client.info(
        "Document retrieval completed",
        example="nexus-ai",
        matches=len(hits),
        response_time_ms=(perf_counter() - start) * 1000,
    )
    print(hits)
print(client.stats)
