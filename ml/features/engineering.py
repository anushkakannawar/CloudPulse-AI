"""Features for one service/instance, indexed by UTC minute ending time."""

import numpy as np
import pandas as pd

METRICS = ("cpu_utilization", "memory_usage", "request_rate")
HORIZONS = (15, 30, 60)
LOOKBACK = 60
MIN_HISTORY = 10


def contiguous_tail(frame: pd.DataFrame) -> pd.DataFrame:
    gaps = np.flatnonzero(frame.index.to_series().diff().gt(pd.Timedelta(minutes=1)))
    return frame.iloc[gaps[-1] :] if len(gaps) else frame


def features(frame: pd.DataFrame) -> pd.DataFrame:
    """Use only observed minutes up to each row. Preserve unavailable lags as NaN."""
    columns = {}
    for name in METRICS:
        values = frame[name]
        columns[name] = values
        for minutes in (5, 15, 60):
            columns[f"{name}_avg_{minutes}m"] = values.rolling(
                minutes, min_periods=1
            ).mean()
        change = values.diff()
        columns[f"{name}_change"] = change
        columns[f"{name}_acceleration"] = change.diff()
        for minutes in (60, 1440, 10080):
            columns[f"{name}_lag_{minutes}m"] = values.shift(minutes)
        prior = values.shift(1).rolling(30, min_periods=5)
        columns[f"{name}_z"] = (values - prior.mean()) / prior.std(ddof=0).replace(
            0, np.nan
        )
    day_phase = 2 * np.pi * (frame.index.hour * 60 + frame.index.minute) / 1440
    week_phase = 2 * np.pi * frame.index.dayofweek / 7
    columns.update(
        hour_sin=np.sin(day_phase),
        hour_cos=np.cos(day_phase),
        weekday_sin=np.sin(week_phase),
        weekday_cos=np.cos(week_phase),
        is_weekend=(frame.index.dayofweek >= 5).astype(float),
    )
    return pd.DataFrame(columns, index=frame.index)
