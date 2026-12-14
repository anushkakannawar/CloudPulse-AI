import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import joblib
import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, HTTPException
from pydantic import AwareDatetime, BaseModel, Field, FiniteFloat, field_validator

from ml.features.engineering import (
    HORIZONS,
    LOOKBACK,
    METRICS,
    MIN_HISTORY,
    contiguous_tail,
    features,
)
from ml.models.anomaly import detect
from ml.models.forecast import Forecaster, lstm_forecast, prophet_forecast, scaled

Percent = Annotated[FiniteFloat, Field(ge=0, le=100)]


class Minute(BaseModel):
    time: AwareDatetime
    cpu_utilization: Percent
    memory_usage: Percent
    request_rate: Annotated[
        FiniteFloat, Field(ge=0, le=float(np.finfo(np.float32).max))
    ]

    @field_validator("time")
    @classmethod
    def minute_ending(cls, value: datetime):
        value = value.astimezone(timezone.utc)
        if value.second or value.microsecond:
            raise ValueError("Expected a whole UTC minute")
        try:
            pd.Timestamp(value).as_unit("ns")
        except OverflowError as exc:
            raise ValueError("Time outside the supported nanosecond range") from exc
        return value


class History(BaseModel):
    history: list[Minute] = Field(min_length=1, max_length=8 * 1440)


def prepare(request: History):
    frame = pd.DataFrame([m.model_dump() for m in request.history]).set_index("time")
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise HTTPException(422, "Minutes must be unique and in chronological order")
    frame = contiguous_tail(frame)
    if len(frame) < MIN_HISTORY:
        raise HTTPException(
            409,
            f"Collecting history: {len(frame)} of {MIN_HISTORY} consecutive complete minutes",
        )
    return frame, features(frame)


class Predictor:
    def __init__(self, bundle):
        self.bundle = bundle
        self.model = Forecaster(len(bundle["columns"]))
        self.model.load_state_dict(
            {k: torch.from_numpy(v) for k, v in bundle["state"].items()}
        )
        self.model.eval()
        self.fit_lock = Lock()

    def score(self, frame, engineered, forecast):
        bundle = self.bundle
        anomaly = detect(frame, engineered, bundle["detectors"])
        result = {
            "timestamp": frame.index[-1].isoformat(),
            "history_minutes": len(frame),
            "model_version": bundle["evaluation"]["model_version"],
        }
        if forecast:
            # Bound simultaneous Prophet subprocesses on a local CPU.
            with self.fit_lock:
                baseline = prophet_forecast(frame)
            prediction = baseline
            result["model"] = "prophet"
            if len(frame) >= LOOKBACK:
                window = engineered.loc[:, bundle["columns"]].tail(LOOKBACK).to_numpy()
                inputs = scaled(window, bundle["mean"], bundle["spread"])
                prediction = lstm_forecast(
                    self.model,
                    inputs,
                    frame.iloc[-1].to_numpy(),
                    bundle["target_scale"],
                )
                result["model"] = "lstm"
        items = []
        for j, name in enumerate(METRICS):
            item = {
                "metric": name,
                "current_value": float(frame[name].iloc[-1]),
                **anomaly[name],
            }
            if forecast:
                item["predicted_values"] = [
                    {
                        "minutes_ahead": h,
                        "value": round(float(prediction[i, j]), 4),
                        "prophet_value": round(float(baseline[i, j]), 4),
                    }
                    for i, h in enumerate(HORIZONS)
                ]
            items.append(item)
        result["predictions" if forecast else "anomalies"] = items
        return result


@asynccontextmanager
async def lifespan(app):
    torch.set_num_threads(1)
    path = Path(os.getenv("MODEL_DIR", "ml/artifacts")) / "forecast.joblib"
    app.state.predictor = Predictor(joblib.load(path))
    yield


app = FastAPI(title="CloudPulse prediction engine", lifespan=lifespan)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_version": app.state.predictor.bundle["evaluation"]["model_version"],
    }


@app.get("/api/evaluation")
def evaluation():
    return app.state.predictor.bundle["evaluation"]


@app.post("/api/predict")
def predict(history: History):
    return app.state.predictor.score(*prepare(history), forecast=True)


@app.post("/api/anomaly")
def anomaly(history: History):
    return app.state.predictor.score(*prepare(history), forecast=False)


class ExplanationRequest(History):
    metric: Literal["cpu_utilization", "memory_usage", "request_rate"]
    minutes_ahead: Literal[15, 30, 60] = 30


@app.post("/api/explain")
def explanation(body: ExplanationRequest):
    from .explain import explain

    frame, _ = prepare(body)
    return explain(app.state.predictor, frame, body.metric, body.minutes_ahead)
