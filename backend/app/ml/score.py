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
