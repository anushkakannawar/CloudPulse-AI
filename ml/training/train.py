"""Train and evaluate the demo models on a chronological simulator replay."""

import argparse
import hashlib
import json
import os
import random
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch

from ml.features.engineering import HORIZONS, LOOKBACK, METRICS, features
from ml.models.anomaly import train_detectors
from ml.models.forecast import Forecaster, lstm_forecast, prophet_forecast, scaled
from simulator.generator import generate_batch

SEED = 41
TRAIN_MINUTES = 9 * 1440


def replay():
    schedule, noise = random.Random(SEED), random.Random(SEED + 1)
    times = pd.date_range("2026-01-01T00:01Z", periods=TRAIN_MINUTES + 1440, freq="min")
    samples, normal = [], []
    length = 0
    for timestamp in times:
        if length == 0:
            scenario = schedule.choice(
                (
                    "normal",
                    "normal",
                    "traffic_spike",
                    "resource_exhaustion",
                    "pod_crash_loop",
                )
            )
            length = schedule.randint(45, 180)
            age = 0
        readings = []
        for second in range(0, 60, 10):
            batch = generate_batch(scenario, age * 60 + second, timestamp, noise)
            reading = {m["metric_name"]: m["value"] for m in batch["metrics"]}
            readings.append([reading[name] for name in METRICS])
        samples.append(np.mean(readings, axis=0))
        normal.append(scenario == "normal" and age >= 5)
        length -= 1
        age += 1
    return pd.DataFrame(samples, index=times, columns=METRICS), np.array(normal)


def train_network(inputs, levels, scale):
    origins = np.arange(LOOKBACK - 1, TRAIN_MINUTES - max(HORIZONS), 12)
    windows = torch.from_numpy(
        np.stack([inputs[i - LOOKBACK + 1 : i + 1] for i in origins])
    )
    changes = levels[origins[:, None] + np.array(HORIZONS)] - levels[origins, None]
    targets = torch.from_numpy((changes / scale).astype("float32"))
    model = Forecaster(inputs.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    for _ in range(8):
        for indices in torch.randperm(len(origins)).split(32):
            optimizer.zero_grad()
            loss = torch.nn.functional.mse_loss(
                model(windows[indices]), targets[indices]
            )
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step()
    return model.eval()


def evaluate(frame, inputs, model, scale):
    errors = {name: [] for name in ("lstm", "prophet", "persistence")}
    levels = frame.to_numpy()
    origins = range(TRAIN_MINUTES, len(frame) - max(HORIZONS), 120)
    for i in origins:
        truth = levels[i + np.array(HORIZONS)]
        # Each baseline sees exactly the history available at this forecast origin.
        history = frame.iloc[max(0, i + 1 - 8 * 1440) : i + 1]
        forecasts = {
            "lstm": lstm_forecast(
                model, inputs[i - LOOKBACK + 1 : i + 1], levels[i], scale
            ),
            "prophet": prophet_forecast(history),
            "persistence": levels[i],
        }
        for name, predicted in forecasts.items():
            errors[name].append(np.abs(predicted - truth))
    mae = {}
    for name, residuals in errors.items():
        average = np.mean(residuals, axis=0)
        mae[name] = {
            metric: dict(zip(map(str, HORIZONS), np.round(average[:, j], 4)))
            for j, metric in enumerate(METRICS)
        }
    return {
        "dataset": "seeded CloudPulse simulator, 10-second samples averaged per minute",
        "seed": SEED,
        "training_minutes": TRAIN_MINUTES,
        "holdout_minutes": len(frame) - TRAIN_MINUTES,
        "forecast_origins": len(origins),
        "first_test_origin": frame.index[origins[0]].isoformat(),
        "last_test_origin": frame.index[origins[-1]].isoformat(),
        "horizons_minutes": list(HORIZONS),
        "mean_absolute_error": mae,
    }


def train(output: Path):
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    frame, normal = replay()
    engineered = features(frame)
    training = engineered.iloc[:TRAIN_MINUTES]
    mean = training.mean().fillna(0).to_numpy()
    spread = training.std(ddof=0).replace(0, 1).fillna(1).to_numpy()
    inputs = scaled(engineered.to_numpy(), mean, spread)
    target_scale = frame.iloc[:TRAIN_MINUTES].std(ddof=0).to_numpy()
    print("Fitting LSTM and normal-operation detectors", flush=True)
    model = train_network(inputs, frame.to_numpy(), target_scale)
    detectors = train_detectors(training, normal[:TRAIN_MINUTES])
    print("Evaluating three forecasters on the held-out day", flush=True)
    report = evaluate(frame, inputs, model, target_scale)
    state = {key: value.numpy() for key, value in model.state_dict().items()}
    digest = hashlib.sha256(
        b"".join(value.tobytes() for value in state.values())
    ).hexdigest()[:12]
    report["model_version"] = "sim-v1-" + digest
    bundle = dict(
        state=state,
        columns=list(engineered.columns),
        mean=mean,
        spread=spread,
        target_scale=target_scale,
        detectors=detectors,
        evaluation=report,
    )
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        path = Path(temporary) / "forecast.joblib"
        joblib.dump(bundle, path, compress=3)
        os.replace(path, output / path.name)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("ml/artifacts"))
    train(parser.parse_args().output)
