"""
Scores and the test-run log for Phase 3.

Rules (pinned by tests/test_human_phase3.py, written by Archit first):
- auroc: how well wins are ranked above losses (1 = perfect, 0.5 = coin flip). Needs both wins and losses.
- within_group_auroc: AUROC inside each office, size-weighted; offices with one kind of answer are skipped.
- varies_within_groups: whether a model gives different chances inside at least one office (if not, it cannot rank
  cases within an office, and its within-office AUROC is 0.5 by definition).
- brier: mean squared gap between the predicted chance and what happened (0 = perfect).
- fit_calibrator: learns how to adjust a model's chances on cases with known results (Platt scaling), keeping the
  order of cases; the adjusted average matches the real win rate on those cases.
- bootstrap_interval: 95% range of a score from resampling; the same seed gives the same range.
- log_test_run: each model's one final test run is written once; a second run of the same model is refused.
"""

import datetime as dt
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

EPS = 1e-6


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


def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


def fit_calibrator(p, y):
    """Learn an adjustment for a model's chances from cases whose results are known.

    Fits chance = sigmoid(a * logit(p) + b). The slope a is kept positive so the order of cases never changes;
    if the fitted slope is not positive, only the level b is adjusted (a = 1). Either way, the average adjusted
    chance on the fitting cases equals their real win rate. Returns a function: new chances -> adjusted chances.
    """
    x, y = _logit(p), np.asarray(y, dtype=int)
    if len(x) != len(y) or len(set(y.tolist())) < 2:
        raise ValueError("need chances and results of the same length, with both wins and losses")
    fit = LogisticRegression(C=1.0).fit(x.reshape(-1, 1), y)
    a, b = float(fit.coef_[0, 0]), float(fit.intercept_[0])
    if a <= 0:  # shift the level only: find b so the average adjusted chance equals the real win rate
        a, lo, hi = 1.0, -20.0, 20.0
        for _ in range(100):
            b = (lo + hi) / 2
            lo, hi = (b, hi) if _sigmoid(x + b).mean() < y.mean() else (lo, b)
    return lambda new_p: _sigmoid(a * _logit(new_p) + b)


def varies_within_groups(p, groups):
    """True if, in at least one group (office), the model gives different chances to different cases."""
    p, groups = np.asarray(p, dtype=float), np.asarray(groups)
    return bool(any(np.ptp(p[groups == g]) > 1e-12 for g in np.unique(groups)))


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
