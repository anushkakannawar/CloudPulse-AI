from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

pytest.importorskip("boto3")
aws_collector = pytest.importorskip("collector.aws_collector")


def test_sanitize_id_and_split_target():
    assert aws_collector.sanitize_id("My Prod API / v1!", "fallback") == "My-Prod-API-v1"
    assert aws_collector.sanitize_id("   ", "fallback") == "fallback"
    assert aws_collector.split_target("api-gateway/i-1234", "alb") == (
        "api-gateway",
        "i-1234",
    )
    assert aws_collector.split_target("web-alb", "web-alb") == ("web-alb", "web-alb")


def test_cloudwatch_metric_collection_and_unit_conversions():
    ec2_targets = [{"service": "checkout", "instance_id": "i-0abc"}]
    ecs_targets = [
        {
            "service": "orders",
            "instance_id": "prod-cluster",
            "cluster_name": "prod-cluster",
            "service_name": "orders",
        }
    ]
    alb_targets = [
        {
            "service": "checkout",
            "instance_id": "i-0abc",
            "dimension": "app/checkout-alb/1234",
            "lb_name": "checkout-alb",
        }
    ]
    queries, meta = aws_collector.build_cw_queries(
        ec2_targets, ecs_targets, alb_targets, [], include_cw_agent=True
    )
    assert len(queries) == 13

    stamp = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
    cw = MagicMock()
    paginator = MagicMock()
    cw.get_paginator.return_value = paginator
    paginator.paginate.return_value = [
        {
            "MetricDataResults": [
                {"Id": "ec2_0_cpu", "Timestamps": [stamp], "Values": [62.5]},
                {"Id": "ec2_0_netin", "Timestamps": [stamp], "Values": [120000.0]},
                {"Id": "ec2_0_dr", "Timestamps": [stamp], "Values": [300.0]},
                {"Id": "ec2_0_dw", "Timestamps": [stamp], "Values": [600.0]},
                {"Id": "ec2_0_mem", "Timestamps": [stamp], "Values": [71.2]},
                {"Id": "ecs_0_cpu", "Timestamps": [stamp], "Values": [44.0]},
                {"Id": "ecs_0_mem", "Timestamps": [stamp], "Values": [58.0]},
                {"Id": "alb_0_req", "Timestamps": [stamp], "Values": [3000.0]},
                {"Id": "alb_0_lat", "Timestamps": [stamp], "Values": [0.045]},
                {"Id": "alb_0_5xx", "Timestamps": [stamp], "Values": [15.0]},
            ]
        }
    ]

    samples = aws_collector.collect_cloudwatch_metrics(
        cw,
        queries,
        meta,
        stamp - timedelta(minutes=5),
        stamp,
        "us-east-1",
    )
    by_key = {(s["service"], s["metric_name"]): s["value"] for s in samples}
    assert by_key[("checkout", "cpu_utilization")] == 62.5
    assert by_key[("checkout", "memory_usage")] == 71.2
    assert by_key[("checkout", "network_in_bytes_per_second")] == 2000.0
    assert by_key[("checkout", "disk_iops")] == 15.0
    assert by_key[("checkout", "request_rate")] == 50.0
    assert by_key[("checkout", "response_latency_ms")] == 45.0
    assert by_key[("checkout", "error_rate")] == 0.5
    assert by_key[("orders", "cpu_utilization")] == 44.0
    assert by_key[("orders", "memory_usage")] == 58.0
    assert all(s["tags"]["source"] == "aws-cloudwatch" for s in samples)


def test_cost_explorer_maps_daily_aws_services():
    ce = MagicMock()
    ce.get_cost_and_usage.return_value = {
        "ResultsByTime": [
            {
                "TimePeriod": {"Start": "2026-12-12"},
                "Groups": [
                    {
                        "Keys": ["Amazon Elastic Compute Cloud - Compute"],
                        "Metrics": {
                            "UnblendedCost": {"Amount": "12.34"},
                            "UsageQuantity": {"Amount": "48"},
                        },
                    },
                    {
                        "Keys": ["AWS CloudTrail"],
                        "Metrics": {
                            "UnblendedCost": {"Amount": "0"},
                            "UsageQuantity": {"Amount": "0"},
                        },
                    },
                ],
            }
        ]
    }
    charges = aws_collector.collect_cost_explorer(ce, "aws-prod", days=1)
    assert len(charges) == 1
    assert charges[0] == {
        "hour": "2026-12-12T00:00:00+00:00",
        "service": "aws-prod",
        "resource": "Amazon-Elastic-Compute-Cloud-Compute",
        "sku": "Amazon-Elastic-Compute-Cloud-Compute",
        "quantity": 48.0,
        "cost": 12.34,
    }

