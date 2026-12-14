import os
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch
from fastapi import HTTPException

from ml.features.engineering import HORIZONS, METRICS, contiguous_tail, features
from ml.inference.engine import History, Predictor, prepare


def minutes(count):
    index = pd.date_range("2026-01-01", periods=count, freq="min", tz="UTC")
    cycle = np.sin(np.arange(count))
    return pd.DataFrame(
        dict(
            cpu_utilization=40 + cycle,
            memory_usage=51 + cycle,
            request_rate=160 + 4 * cycle,
        ),
        index=index,
    )


class TestFeatures(unittest.TestCase):
    def test_no_future_samples_in_features(self):
        frame = minutes(10100)
        result = features(frame)
        prefix = features(frame.iloc[:85])
        pd.testing.assert_frame_equal(result.iloc[:85], prefix)
        for lag in (60, 1440, 10080):
            self.assertEqual(
                result["request_rate_lag_%dm" % lag].iloc[lag],
                frame.request_rate.iloc[0],
            )
        self.assertAlmostEqual(
            result["memory_usage_avg_15m"].iloc[-1], frame["memory_usage"].iloc[-15:].mean()
        )

    def test_gap_and_duplicate_handling(self):
        frame = minutes(72).drop(minutes(72).index[67])
        self.assertEqual(len(contiguous_tail(frame)), 4)
        rows = frame.rename_axis("time").reset_index().to_dict("records")
        with self.assertRaises(HTTPException) as gap:
            prepare(History(history=rows))
        self.assertEqual(gap.exception.status_code, 409)
        with self.assertRaises(HTTPException) as unordered:
            prepare(History(history=[rows[-1], *rows]))
        self.assertEqual(unordered.exception.status_code, 422)


class TestTrainedModels(unittest.TestCase):
    def test_shap_additivity_and_lime_fit(self):
        from ml.inference.explain import explain
        result=explain(self.engine,minutes(65),"cpu_utilization",30)
        self.assertAlmostEqual(result["baseline"]+sum(p["contribution"] for p in result["shap"]),result["forecast"])
        self.assertEqual(len(result["lime"]),3)
        self.assertTrue(np.isfinite(result["local_r2"]))
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        root = Path(os.getenv("MODEL_DIR", "ml/artifacts"))
        cls.engine = Predictor(joblib.load(root / "forecast.joblib"))

    def test_forecast_horizons_and_warmup(self):
        for size, expected in ((10, "prophet"), (60, "lstm")):
            frame = minutes(size)
            response = self.engine.score(frame, features(frame), forecast=True)
            self.assertEqual(response["model"], expected)
            for metric in response["predictions"]:
                points = metric["predicted_values"]
                self.assertEqual([p["minutes_ahead"] for p in points], list(HORIZONS))
                for p in points:
                    self.assertTrue(
                        np.isfinite(p["value"]) and np.isfinite(p["prophet_value"])
                    )
                    self.assertGreaterEqual(p["value"], 0)
                    if metric["metric"] != "request_rate":
                        self.assertLessEqual(p["value"], 100)

    def test_spike_is_compared_with_prior_normal_readings(self):
        frame = minutes(31)
        frame.loc[frame.index[-1], "request_rate"] = 900
        response = self.engine.score(frame, features(frame), forecast=False)
        spike = next(
            item for item in response["anomalies"] if item["metric"] == "request_rate"
        )
        self.assertTrue(spike["is_anomaly"])
        self.assertIn("z_score", spike["signals"])
        self.assertIn("iqr", spike["signals"])

    def test_evaluation_covers_all_forecasters_and_units(self):
        report = self.engine.bundle["evaluation"]
        for model in ("prophet", "lstm", "persistence"):
            for metric in METRICS:
                for horizon in HORIZONS:
                    self.assertGreaterEqual(
                        report["mean_absolute_error"][model][metric][str(horizon)], 0
                    )
