"""Exact grouped Shapley values for the deployed forecast and local LIME for its anomaly detector."""

from itertools import combinations
from math import factorial

import numpy as np
from lime.lime_tabular import LimeTabularExplainer

from ml.features.engineering import HORIZONS, LOOKBACK, METRICS, features
from ml.models.anomaly import forest_input
from ml.models.forecast import lstm_forecast, prophet_forecast, scaled


def explain(predictor, frame, metric, horizon):
    j, h = METRICS.index(metric), HORIZONS.index(horizon)
    ref = frame.iloc[:-1].tail(60).median()
    is_lstm = len(frame) >= LOOKBACK

    def predict(observed):
        candidate = frame.copy()
        for name in METRICS:
            if name not in observed:
                candidate[name] = ref[name]
        if not is_lstm:
            with predictor.fit_lock:
                return float(prophet_forecast(candidate)[h, j])
        bundle = predictor.bundle
        x = features(candidate)[bundle["columns"]].tail(LOOKBACK).to_numpy()
        x = scaled(x, bundle["mean"], bundle["spread"])
        return float(
            lstm_forecast(
                predictor.model,
                x,
                candidate.iloc[-1].to_numpy(),
                bundle["target_scale"],
            )[h, j]
        )

    # Prophet learns each metric independently, so the other groups are exact null players.
    groups = METRICS if is_lstm else (metric,)
    scores = {
        frozenset(s): predict(s)
        for n in range(len(groups) + 1)
        for s in combinations(groups, n)
    }
    contributions = {}
    n = len(groups)
    for name in groups:
        contributions[name] = sum(
            factorial(len(s))
            * factorial(n - len(s) - 1)
            / factorial(n)
            * (scores[s | {name}] - value)
            for s, value in scores.items()
            if name not in s
        )
    engineered = features(frame)
    x = forest_input(engineered, metric)
    labels = [metric, "5-minute mean", "1-minute change"]
    lime = LimeTabularExplainer(
        x[:-1][-1440:],
        feature_names=labels,
        mode="regression",
        discretize_continuous=False,
        random_state=41,
    )
    detector = predictor.bundle["detectors"][metric]
    local = lime.explain_instance(
        x[-1],
        lambda samples: -detector.score_samples(samples),
        num_features=3,
        num_samples=512,
    )
    return {
        "metric": metric,
        "minutes_ahead": horizon,
        "model": "lstm" if is_lstm else "prophet",
        "baseline": scores[frozenset()],
        "forecast": scores[frozenset(groups)],
        "shap": [
            {"feature": k, "contribution": v}
            for k, v in sorted(contributions.items(), key=lambda item: -abs(item[1]))
        ],
        "lime": [
            {"feature": labels[i], "weight": float(w)} for i, w in local.local_exp[1]
        ],
        "local_r2": float(local.score),
        "reference": "Each absent signal is held at its preceding 60-minute median.",
    }
