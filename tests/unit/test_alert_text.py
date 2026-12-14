import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.app.alert_text import describe_alert, describe_explanation
from backend.app.api.routes.alerts import alert_card, explanation


def test_first_forecast_over_the_limit_is_distinct_from_an_observed_high():
    points = [
        {"minutes_ahead": 60, "value": 98},
        {"minutes_ahead": 15, "value": 88},
        {"minutes_ahead": 30, "value": 91},
    ]
    title, text = describe_alert("memory_usage", {"current_value": 84, "predicted_values": points})
    assert title == "High memory use was expected"
    assert "84%" in text and "91% 30 minutes later" in text and "90%" in text
    title, text = describe_alert("cpu_utilization", {"current_value": 90, "predicted_values": points})
    assert title == "High processor use" and "used 90%" in text


def test_historical_alert_uses_its_saved_readings_and_the_correct_units():
    record = {
        "metric": "request_rate", "status": "RESOLVED", "previous_reading": "0",
        "snapshot": json.dumps({"current_value": 157.25, "is_anomaly": True}),
    }
    alert = alert_card(record)
    assert alert["title"] == "Unusual traffic" and alert["status"] == "RESOLVED"
    assert "157.25 requests per second" in alert["description"]
    assert "0 requests per second" in alert["description"]
    assert "%" not in alert["description"]
    assert "previous_reading" not in alert and "snapshot" not in alert
    title, text = describe_alert("pod_restarts", {"current_value": 4})
    assert title == "The service kept restarting" and "4 restarts in 5 minutes" in text
    assert "2 restarts" in text


@pytest.mark.asyncio
async def test_cached_forecast_keeps_model_evidence_and_gets_a_plain_explanation():
    saved = {
        "metric": "cpu_utilization", "minutes_ahead": 30, "baseline": 39.22, "forecast": 40.42,
        "shap": [{"feature": "cpu_utilization", "contribution": 1.09}],
        "summary": "Original model wording", "generator": "template",
    }
    state = SimpleNamespace(db=AsyncMock())
    state.db.fetchrow.return_value = {"explanation": json.dumps(saved)}
    result = await explanation(uuid4(), SimpleNamespace(app=SimpleNamespace(state=state)))
    assert result["summary"] == saved["summary"] and result["shap"] == saved["shap"]
    text = result["plain_summary"]
    assert "39.22%" in text and "40.42% 30 minutes later" in text
    assert "raised the estimate by 1.09 percentage points" in text


def test_traffic_forecast_explains_a_decrease_in_requests_per_second():
    text = describe_explanation({
        "metric": "request_rate", "minutes_ahead": 30, "baseline": 150, "forecast": 146,
        "shap": [{"feature": "request_rate", "contribution": -4}],
    })
    assert "lowered the estimate by 4 requests per second" in text and "%" not in text
