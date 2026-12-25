"""Fit a tiny nearest-centroid model to example measurements, then time inference."""

from math import dist
from statistics import mean
from time import perf_counter

from config import connect

training = {"short": [(2, 1), (3, 2)], "long": [(12, 8), (15, 11)]}
centers = {label: tuple(map(mean, zip(*rows, strict=True))) for label, rows in training.items()}
with connect() as client:
    sample = (4, 2)
    start = perf_counter()
    predicted = min(centers, key=lambda label: dist(centers[label], sample))
    elapsed = (perf_counter() - start) * 1000
    client.info(
        "Inference completed",
        response_time_ms=elapsed,
        model="nearest-centroid",
        prediction=predicted,
        example="inference",
    )
    print(predicted)
print(client.stats)
