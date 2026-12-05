"""
Scores and the test-run log for Phase 3.

Rules (pinned by tests/test_human_phase3.py, written by Archit first):
- auroc: how well wins are ranked above losses (1 = perfect, 0.5 = coin flip). Needs both wins and losses.
- within_group_auroc: AUROC inside each office, size-weighted; offices with one kind of answer are skipped.
- brier: mean squared gap between the predicted chance and what happened (0 = perfect).
- bootstrap_interval: 95% range of a score from resampling; the same seed gives the same range.
- log_test_run: each model's one final test run is written once; a second run of the same model is refused.
"""

import datetime as dt
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score


def auroc(y, p):
    y = np.asarray(y, dtype=int)
    if len(set(y.tolist())) < 2:
        raise ValueError("AUROC needs both wins and losses")
    return float(roc_auc_score(y, np.asarray(p, dtype=float)))


def within_group_auroc(y, p, groups):
    """AUROC worked out inside each group (office), averaged with bigger groups weighing more.

    Groups with only wins or only losses are skipped. Book selection that makes whole offices win or lose
    cannot inflate this score, because it only compares awards from the same office.
    """
    y, p, groups = np.asarray(y, dtype=int), np.asarray(p, dtype=float), np.asarray(groups)
    total, weight = 0.0, 0
    for g in np.unique(groups):
        inside = groups == g
        if len(set(y[inside].tolist())) == 2:
            total += auroc(y[inside], p[inside]) * inside.sum()
            weight += int(inside.sum())
    if weight == 0:
        raise ValueError("no group has both wins and losses")
    return total / weight


def brier(y, p):
    y, p = np.asarray(y, dtype=float), np.asarray(p, dtype=float)
    if len(y) != len(p) or len(y) == 0:
        raise ValueError("need predictions and answers of the same, non-zero length")
    return float(np.mean((p - y) ** 2))


def bootstrap_interval(y, p, metric, n=1000, seed=2026, level=0.95):
    y, p = np.asarray(y), np.asarray(p)
    rng, scores = np.random.default_rng(seed), []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        try:
            scores.append(metric(y[i], p[i]))
        except ValueError:  # a resample with only wins or only losses has no AUROC
            continue
    if not scores:
        raise ValueError("no usable resamples")
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(scores, [tail, 100 - tail])
    return float(low), float(high)


def _logged_models(text):
    names = set()
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and line.lstrip().startswith("|"):
            names.add(cells[1])
    return names


def log_test_run(path, model_name, metrics, note=""):
    path = Path(path)
    text = path.read_text() if path.exists() else ""
    if model_name in _logged_models(text):
        raise ValueError(f"{model_name} was already run on the test set; each model gets one final test run")
    if not text:
        text = ("# Final test runs\n\nEach model is scored on the locked test years once. Never rerun to get a better number.\n\n"
                "| date | model | scores | note |\n|---|---|---|---|\n")
    scores = ", ".join(f"{k} {v:.4f}" if isinstance(v, float) else f"{k} {v}" for k, v in metrics.items())
    text += f"| {dt.date.today().isoformat()} | {model_name} | {scores} | {note} |\n"
    path.write_text(text)
