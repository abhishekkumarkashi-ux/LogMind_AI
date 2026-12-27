"""Data-only tree traversal shared by the trainer and API. No estimator deserialization."""

from math import isfinite
from struct import pack, unpack


def vector(values, medians):
    return [m if v is None else v for v, m in zip(values, medians, strict=True)]


def score(model, values):
    if model["format"] != 1 or not 1 <= len(model["trees"]) <= 64:
        raise ValueError("Unsupported forest")
    x = [unpack("f", pack("f", v))[0] for v in vector(values, model["medians"])]
    total = 0.0
    for tree in model["trees"]:
        node = 0
        for _ in range(12):
            if node < 0 or node >= len(tree):
                raise ValueError("Invalid branch")
            item = tree[node]
            if isinstance(item, (float, int)):
                total += item
                break
            feature, threshold, left, right = item
            node = left if x[feature] <= threshold else right
        else:
            raise ValueError("Invalid depth")
    result = 2 ** (-total / model["divisor"])
    if not isfinite(result) or not 0 <= result <= 1:
        raise ValueError("Invalid score")
    return result


def deviations(model, values):
    result = []
    for idx, (v, mean, scale) in enumerate(
        zip(values, model["means"], model["scales"], strict=True)
    ):
        if v is None or mean is None:
            continue
        delta = abs(v - mean)
        if delta < 1e-9:
            continue
        result.append(
            dict(
                feature=model["names"][idx],
                actual=v,
                baseline=mean,
                z=delta / scale if scale > 1e-9 else None,
            )
        )
    return sorted(
        result, key=lambda d: d["z"] if d["z"] is not None else float("inf"), reverse=True
    )


# Treat correlated counters as one signal for forest corroboration.
FAMILY = {
    "error_rate": "error_count",
    "unique_errors": "error_count",
    "critical_count": "error_count",
    "p95_ms": "average_ms",
    "request_rate": "log_count",
}


def decide(model, values, forest_score):
    """Use only training statistics. Old saved forests retain their original behavior."""
    above = forest_score > model["threshold"]
    changes = deviations(model, values)
    if "bounds" not in model:
        return ("isolation_forest" if above else None), changes[:4]

    families = set()
    for item in changes:
        feature, z = item["feature"], item["z"]
        lower, upper = model["bounds"][feature]
        outside = item["actual"] < lower or item["actual"] > upper
        if outside and (z is None or z > 3):
            # A single metric can move far beyond anything the trees saw in training.
            evidence = [item] + [d for d in changes if d is not item][:3]
            return "range_deviation", evidence
        if z is not None and z > 2:
            families.add(FAMILY.get(feature, feature))
    if above and len(families) >= 2:
        return "corroborated_forest", changes[:4]
    return None, []
