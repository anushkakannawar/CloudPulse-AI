import logging

import numpy as np
import pandas as pd
import torch
from prophet import Prophet
from torch import nn

from ml.features.engineering import HORIZONS, METRICS


class Forecaster(nn.Module):
    """Predict changes from the current level at all three horizons."""

    def __init__(self, n_features: int):
        super().__init__()
        self.lstm = nn.LSTM(
            n_features, 128, num_layers=2, dropout=0.2, batch_first=True
        )
        self.head = nn.Linear(128, len(HORIZONS) * len(METRICS))
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def forward(self, windows):
        state, _ = self.lstm(windows)
        return self.head(state[:, -1]).reshape(-1, len(HORIZONS), len(METRICS))


def scaled(values, mean, scale):
    # Missing lags use the training mean (zero after standardization).
    return (
        np.nan_to_num((values - mean) / scale, nan=0.0).clip(-12, 12).astype("float32")
    )


def bound(values):
    result = np.maximum(values, 0)
    result[..., :2] = np.minimum(result[..., :2], 100)
    return result


@torch.inference_mode()
def lstm_forecast(model, window, current, target_scale):
    delta = model(torch.from_numpy(window[None]))[0].numpy()
    return bound(current + delta * target_scale)


def prophet_forecast(frame: pd.DataFrame) -> np.ndarray:
    """Fit at the forecast origin. Keep recent minutes and thin older history."""
    logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
    logging.getLogger("prophet").setLevel(logging.WARNING)
    history = pd.concat([frame.iloc[:-180:30], frame.iloc[-180:]])
    times = history.index.tz_convert(None)
    future = pd.DataFrame(
        {"ds": [times[-1] + pd.Timedelta(minutes=h) for h in HORIZONS]}
    )
    result = []
    for name in METRICS:
        model = Prophet(
            uncertainty_samples=0,
            n_changepoints=12,
            weekly_seasonality=False,
            yearly_seasonality=False,
        )
        model.fit(pd.DataFrame({"ds": times, "y": history[name].to_numpy()}), seed=41)
        result.append(model.predict(future)["yhat"].to_numpy())
    return bound(np.column_stack(result))
