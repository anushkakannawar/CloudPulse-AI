import numpy as np
from sklearn.ensemble import IsolationForest

from ml.features.engineering import METRICS


def forest_input(frame, name):
    return frame[[name, f"{name}_avg_5m", f"{name}_change"]].fillna(0).to_numpy()


def train_detectors(engineered, normal):
    return {
        name: IsolationForest(
            n_estimators=96, contamination=0.01, random_state=41, n_jobs=1
        ).fit(forest_input(engineered[normal], name))
        for name in METRICS
    }


def detect(frame, engineered, detectors):
    result = {}
    for name in METRICS:
        observation = forest_input(engineered.tail(1), name)
        current = float(frame[name].iloc[-1])
        prior = frame[name].iloc[-31:-1].to_numpy()
        deviation = abs(current - prior.mean())
        sigma = prior.std()
        # A constant reference changing by any measurable amount is an outlier.
        z_score = deviation / sigma if sigma > 1e-9 else None
        z_flag = z_score > 3 if z_score is not None else deviation > 1e-9
        q1, q3 = np.quantile(prior, [0.25, 0.75])
        fence = 1.5 * max(q3 - q1, 1e-9)
        outside_iqr = current < q1 - fence or current > q3 + fence
        forest_score = -float(detectors[name].score_samples(observation)[0])
        forest_flag = forest_score > -detectors[name].offset_
        signals = []
        if forest_flag:
            signals.append("isolation_forest")
        if z_flag:
            signals.append("z_score")
        if outside_iqr:
            signals.append("iqr")
        result[name] = {
            "anomaly_score": round(forest_score, 4),
            "signals": signals,
            "is_anomaly": bool(forest_flag or (z_flag and outside_iqr)),
        }
    return result
