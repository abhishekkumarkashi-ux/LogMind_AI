"""Run only as the single-use CPU training process."""

import json
import math
import statistics
import sys
from datetime import datetime

from .score import decide, deviations, score, vector


def expected(n):
    if n < 3:
        return float(max(n - 1, 0))
    return 2 * (math.log(n - 1) + 0.5772156649015329) - 2 * (n - 1) / n


def export_tree(tree):
    depths = tree.compute_node_depths()
    return [
        float(depths[i] - 1 + expected(tree.n_node_samples[i]))
        if tree.children_left[i] == -1
        else [
            int(tree.feature[i]),
            float(tree.threshold[i]),
            int(tree.children_left[i]),
            int(tree.children_right[i]),
        ]
        for i in range(tree.node_count)
    ]


def metrics(rows, flags):
    labels = [r["label"] for r in rows]
    result = {"flagged": sum(flags)}
    if any(y is None for y in labels):
        return result

    def ratio(x, n):
        return x / n if n else None

    tp = sum(y and p for y, p in zip(labels, flags, strict=True))
    fp = sum(flags) - tp
    positives = sum(labels)
    delays = []
    onset = None
    detected = False
    previous = None
    episodes = 0
    for row, flag in zip(rows, flags, strict=True):
        at = datetime.fromisoformat(row["at"])
        if not row["label"]:
            onset = None
        elif onset is None or (at - previous).total_seconds() > 60:
            onset = at
            episodes += 1
            detected = False
        if onset is not None and flag and not detected:
            delays.append((at - onset).total_seconds() + 60)
            detected = True
        previous = at
    return dict(
        **result,
        positives=positives,
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, positives),
        f1=ratio(2 * tp, positives + tp + fp),
        false_positive_rate=ratio(fp, len(labels) - positives),
        episodes=episodes,
        detected_episodes=len(delays),
        mean_delay_seconds=statistics.mean(delays) if delays else None,
    )


def train(rows, names):
    from sklearn import __version__
    from sklearn.ensemble import IsolationForest
    from threadpoolctl import threadpool_limits

    split = len(rows) * 4 // 5
    training, holdout = rows[:split], rows[split:]
    columns = [
        [r["values"][i] for r in training if r["values"][i] is not None] for i in range(len(names))
    ]
    medians = [statistics.median(c) if c else 0 for c in columns]
    means = [statistics.fmean(c) if c else None for c in columns]
    scales = [statistics.pstdev(c) if c else 0 for c in columns]
    if not any(s > 1e-9 for s in scales):
        return {"error": "Training windows have no feature variation."}
    x = [vector(r["values"], medians) for r in rows]
    with threadpool_limits(limits=1):
        estimator = IsolationForest(
            n_estimators=48,
            max_samples=min(128, split),
            contamination=0.05,
            random_state=42,
            n_jobs=1,
        ).fit(x[:split])
        reference = -estimator.score_samples(x)
    model = dict(
        format=1,
        names=names,
        medians=medians,
        means=means,
        scales=scales,
        bounds={n: [min(c), max(c)] for n, c in zip(names, columns, strict=True) if c},
        threshold=float(-estimator.offset_),
        divisor=48 * expected(estimator.max_samples_),
        trees=[export_tree(t.tree_) for t in estimator.estimators_],
    )
    scores = [score(model, r["values"]) for r in rows]
    error = max(abs(a - b) for a, b in zip(reference, scores, strict=True))
    if error > 1e-10:
        raise RuntimeError("Persisted scoring mismatch")
    flags = [s > model["threshold"] for s in scores[split:]]
    baseline = [
        any(d["z"] is None or d["z"] > 3 for d in deviations(model, r["values"])) for r in holdout
    ]
    evaluation = dict(
        training=split,
        holdout=len(holdout),
        last_training=training[-1]["at"],
        first_test=holdout[0]["at"],
        last_test=holdout[-1]["at"],
        sklearn=__version__,
        threshold=model["threshold"],
        max_export_error=float(error),
        forest=metrics(holdout, flags),
        hybrid=metrics(
            holdout,
            [
                decide(model, r["values"], s)[0] is not None
                for r, s in zip(holdout, scores[split:], strict=True)
            ],
        ),
        baseline=metrics(holdout, baseline),
        dataset=rows[0]["dataset"],
        features_used=[n for n, c in zip(names, columns, strict=True) if c],
    )
    return {"model": model, "evaluation": evaluation}


if __name__ == "__main__":
    print(json.dumps(train(**json.load(sys.stdin)), allow_nan=False))
