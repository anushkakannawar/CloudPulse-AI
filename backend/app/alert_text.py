"""Plain-language descriptions of the evidence saved when an alert opened."""

HIGH_USAGE_PERCENT = 90
RESTART_LIMIT = 2
NAMES = {
    "cpu_utilization": "processor use",
    "memory_usage": "memory use",
    "request_rate": "traffic",
    "pod_restarts": "service restarts",
}


def number(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def reading(metric, value):
    if metric in ("cpu_utilization", "memory_usage"):
        return f"{number(value)}%"
    if metric == "request_rate":
        unit = "request" if round(value, 2) == 1 else "requests"
        return f"{number(value)} {unit} per second"
    return number(value)


def describe_alert(metric, snapshot, previous=None):
    name = NAMES.get(metric, metric.replace("_", " "))
    value = snapshot.get("current_value")
    if value is None:
        return f"Check {name}", "CloudPulse flagged this reading for review."
    if metric == "pod_restarts":
        return "The service kept restarting", (
            f"CloudPulse counted {number(value)} restarts in 5 minutes. "
            f"It raises this alert at {RESTART_LIMIT} restarts in that time."
        )

    measured = reading(metric, value)
    if metric == "cpu_utilization":
        observation = f"The service used {measured} of its processing power (CPU)."
    elif metric == "memory_usage":
        observation = f"The service used {measured} of its available memory."
    elif metric == "request_rate":
        observation = f"The service received {measured}."
    else:
        observation = f"The recorded value for {name} was {measured}."

    if metric in ("cpu_utilization", "memory_usage"):
        limit = f"The alert level is {HIGH_USAGE_PERCENT}%. At that level there is little room for extra work."
        if value >= HIGH_USAGE_PERCENT:
            return f"High {name}", f"{observation} {limit}"
        forecasts = sorted(snapshot.get("predicted_values", []), key=lambda p: p["minutes_ahead"])
        for point in forecasts:
            if point["value"] >= HIGH_USAGE_PERCENT:
                return f"High {name} was expected", (
                    f"{observation} CloudPulse expected {reading(metric, point['value'])} "
                    f"{point['minutes_ahead']} minutes later. {limit}"
                )

    if previous is not None:
        observation += f" The previous reading was {reading(metric, previous)}."
    if "isolation_forest" in snapshot.get("signals", []):
        observation += " Together, the latest reading, its 5-minute average and its recent change looked unusual to the model."
    elif snapshot.get("is_anomaly"):
        observation += " This reading was outside the range CloudPulse expected from recent activity."
    return f"Unusual {name}", observation


def describe_explanation(evidence):
    metric = evidence["metric"]
    if metric == "pod_restarts":
        return (
            f"The program started again {number(evidence['count'])} times in 5 minutes. "
            "While it starts, people may have to wait or try again. "
            "The service’s error log can help explain why it stopped."
        )

    name = NAMES.get(metric, metric.replace("_", " "))
    summary = (
        f"At the time of the alert, CloudPulse expected {name} of {reading(metric, evidence['forecast'])} "
        f"{evidence['minutes_ahead']} minutes later. With typical recent readings, its estimate would "
        f"have been {reading(metric, evidence['baseline'])}."
    )
    if metric == "request_rate":
        summary += " A request asks the service to do something, such as load a page."
    strongest = max(
        evidence.get("shap", []), key=lambda item: abs(item["contribution"]), default=None
    )
    if strongest and round(strongest["contribution"], 2) != 0:
        change = strongest["contribution"]
        direction = "raised" if change > 0 else "lowered"
        size = abs(change)
        if metric in ("cpu_utilization", "memory_usage"):
            unit = "percentage point" if round(size, 2) == 1 else "percentage points"
            amount = f"{number(size)} {unit}"
        else:
            amount = reading(metric, size)
        feature = NAMES.get(strongest["feature"], strongest["feature"].replace("_", " "))
        summary += f" Recent readings for {feature} {direction} the estimate by {amount}."
    return summary
