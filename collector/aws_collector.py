"""Real AWS CloudWatch metrics, optional HTTP probes, and Cost Explorer billing collector."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [aws-collector] %(levelname)s: %(message)s",
)
log = logging.getLogger("aws_collector")

MAX_METRICS_PER_BATCH = 256
MAX_QUERIES_PER_CW_CALL = 500
VALID_ID_RE = re.compile(r"[^a-zA-Z0-9_.:-]+")


def sanitize_id(raw: str | None, fallback: str) -> str:
    cleaned = VALID_ID_RE.sub("-", (raw or "").strip())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return (cleaned or fallback)[:128]


def parse_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_mapping(value: str | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for pair in parse_csv(value):
        if "=" in pair:
            left, right = pair.split("=", 1)
            if left.strip() and right.strip():
                result[left.strip()] = right.strip()
    return result


def has_aws_credentials(session: boto3.Session) -> bool:
    try:
        creds = session.get_credentials()
        if creds is None:
            return False
        frozen = creds.get_frozen_credentials()
        return bool(frozen.access_key and frozen.secret_key)
    except Exception:
        return False


def post_json(url: str, payload: dict[str, Any], timeout: int = 30) -> int:
    data = json.dumps(payload, allow_nan=False).encode("utf-8")
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.status


def post_metrics(metrics_url: str, samples: list[dict[str, Any]]) -> int:
    sent = 0
    for idx in range(0, len(samples), MAX_METRICS_PER_BATCH):
        chunk = samples[idx : idx + MAX_METRICS_PER_BATCH]
        status = post_json(metrics_url, {"metrics": chunk})
        if status not in (200, 202):
            raise RuntimeError(f"Unexpected metrics ingestion HTTP status {status}")
        sent += len(chunk)
    return sent


def discover_ec2(ec2_client: Any, filter_ids: list[str], service_tag: str) -> list[dict[str, str]]:
    kwargs: dict[str, Any] = {
        "Filters": [{"Name": "instance-state-name", "Values": ["running"]}]
    }
    if filter_ids:
        kwargs["InstanceIds"] = filter_ids
    targets = []
    paginator = ec2_client.get_paginator("describe_instances")
    for page in paginator.paginate(**kwargs):
        for res in page.get("Reservations", []):
            for inst in res.get("Instances", []):
                iid = inst["InstanceId"]
                tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                service = sanitize_id(tags.get(service_tag) or tags.get("Service"), iid)
                targets.append({"service": service, "instance_id": iid})
    return targets


def discover_ecs(ecs_client: Any, cluster_filters: list[str], service_filters: list[str]) -> list[dict[str, str]]:
    clusters = cluster_filters or []
    if not clusters:
        clusters = ecs_client.list_clusters().get("clusterArns", [])
    targets = []
    for cluster_arn in clusters:
        cluster_name = cluster_arn.rsplit("/", 1)[-1]
        svc_arns: list[str] = []
        paginator = ecs_client.get_paginator("list_services")
        for page in paginator.paginate(cluster=cluster_arn):
            svc_arns.extend(page.get("serviceArns", []))
        if not svc_arns:
            continue
        for i in range(0, len(svc_arns), 10):
            described = ecs_client.describe_services(
                cluster=cluster_arn, services=svc_arns[i : i + 10]
            ).get("services", [])
            for svc in described:
                if svc.get("status") != "ACTIVE":
                    continue
                name = svc["serviceName"]
                if service_filters and name not in service_filters:
                    continue
                targets.append(
                    {
                        "service": sanitize_id(name, "ecs-service"),
                        "instance_id": sanitize_id(cluster_name, "ecs-cluster"),
                        "cluster_name": cluster_name,
                        "service_name": name,
                    }
                )
    return targets


def split_target(spec: str, default_instance: str) -> tuple[str, str]:
    if "/" in spec:
        svc, iid = spec.split("/", 1)
        return sanitize_id(svc, "aws-service"), sanitize_id(iid, default_instance)
    return sanitize_id(spec, "aws-service"), sanitize_id(default_instance, "aws")


def discover_albs(elbv2_client: Any, name_filters: list[str], alb_service_map: dict[str, str]) -> list[dict[str, str]]:
    kwargs: dict[str, Any] = {}
    if name_filters:
        kwargs["Names"] = name_filters
    targets = []
    paginator = elbv2_client.get_paginator("describe_load_balancers")
    for page in paginator.paginate(**kwargs):
        for lb in page.get("LoadBalancers", []):
            if lb.get("Type") != "application":
                continue
            arn = lb["LoadBalancerArn"]
            dimension = arn.split(":loadbalancer/", 1)[-1]
            name = lb["LoadBalancerName"]
            mapped = alb_service_map.get(name, name)
            svc, iid = split_target(mapped, name)
            targets.append(
                {
                    "service": svc,
                    "instance_id": iid,
                    "dimension": dimension,
                    "lb_name": name,
                }
            )
    return targets


def discover_rds(rds_client: Any, db_filters: list[str]) -> list[dict[str, str]]:
    targets = []
    paginator = rds_client.get_paginator("describe_db_instances")
    for page in paginator.paginate():
        for db in page.get("DBInstances", []):
            db_id = db["DBInstanceIdentifier"]
            if db_filters and db_id not in db_filters:
                continue
            if db.get("DBInstanceStatus") != "available":
                continue
            targets.append(
                {
                    "service": sanitize_id(db_id, "rds"),
                    "instance_id": "rds",
                    "db_id": db_id,
                }
            )
    return targets


def build_cw_queries(
    ec2_targets: list[dict[str, str]],
    ecs_targets: list[dict[str, str]],
    alb_targets: list[dict[str, str]],
    rds_targets: list[dict[str, str]],
    include_cw_agent: bool,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    queries: list[dict[str, Any]] = []
    meta: dict[str, dict[str, Any]] = {}

    def add(
        qid: str,
        namespace: str,
        cw_metric: str,
        dims: list[dict[str, str]],
        stat: str,
        target_metric: str,
        service: str,
        instance_id: str,
        scale: float = 1.0,
        kind: str = "ec2",
    ) -> None:
        queries.append(
            {
                "Id": qid,
                "MetricStat": {
                    "Metric": {
                        "Namespace": namespace,
                        "MetricName": cw_metric,
                        "Dimensions": dims,
                    },
                    "Period": 60,
                    "Stat": stat,
                },
                "ReturnData": True,
            }
        )
        meta[qid] = {
            "metric_name": target_metric,
            "service": service,
            "instance_id": instance_id,
            "scale": scale,
            "kind": kind,
        }

    for idx, t in enumerate(ec2_targets):
        dims = [{"Name": "InstanceId", "Value": t["instance_id"]}]
        svc, iid = t["service"], t["instance_id"]
        add(f"ec2_{idx}_cpu", "AWS/EC2", "CPUUtilization", dims, "Average", "cpu_utilization", svc, iid, 1.0, "ec2")
        add(f"ec2_{idx}_netin", "AWS/EC2", "NetworkIn", dims, "Sum", "network_in_bytes_per_second", svc, iid, 1.0 / 60.0, "ec2")
        add(f"ec2_{idx}_netout", "AWS/EC2", "NetworkOut", dims, "Sum", "network_out_bytes_per_second", svc, iid, 1.0 / 60.0, "ec2")
        add(f"ec2_{idx}_dr", "AWS/EC2", "DiskReadOps", dims, "Sum", "_disk_read_ops", svc, iid, 1.0 / 60.0, "ec2")
        add(f"ec2_{idx}_dw", "AWS/EC2", "DiskWriteOps", dims, "Sum", "_disk_write_ops", svc, iid, 1.0 / 60.0, "ec2")
        if include_cw_agent:
            add(f"ec2_{idx}_mem", "CWAgent", "mem_used_percent", dims, "Average", "memory_usage", svc, iid, 1.0, "cwagent")
            add(f"ec2_{idx}_disk", "CWAgent", "disk_used_percent", dims, "Average", "disk_usage", svc, iid, 1.0, "cwagent")

    for idx, t in enumerate(ecs_targets):
        dims = [
            {"Name": "ClusterName", "Value": t["cluster_name"]},
            {"Name": "ServiceName", "Value": t["service_name"]},
        ]
        svc, iid = t["service"], t["instance_id"]
        add(f"ecs_{idx}_cpu", "AWS/ECS", "CPUUtilization", dims, "Average", "cpu_utilization", svc, iid, 1.0, "ecs")
        add(f"ecs_{idx}_mem", "AWS/ECS", "MemoryUtilization", dims, "Average", "memory_usage", svc, iid, 1.0, "ecs")

    for idx, t in enumerate(alb_targets):
        dims = [{"Name": "LoadBalancer", "Value": t["dimension"]}]
        svc, iid = t["service"], t["instance_id"]
        add(f"alb_{idx}_req", "AWS/ApplicationELB", "RequestCount", dims, "Sum", "request_rate", svc, iid, 1.0 / 60.0, "alb")
        add(f"alb_{idx}_lat", "AWS/ApplicationELB", "TargetResponseTime", dims, "Average", "response_latency_ms", svc, iid, 1000.0, "alb")
        add(f"alb_{idx}_5xx", "AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", dims, "Sum", "_alb_5xx", svc, iid, 1.0, "alb")
        add(f"alb_{idx}_conn", "AWS/ApplicationELB", "ActiveConnectionCount", dims, "Sum", "active_connections", svc, iid, 1.0, "alb")

    for idx, t in enumerate(rds_targets):
        dims = [{"Name": "DBInstanceIdentifier", "Value": t["db_id"]}]
        svc, iid = t["service"], t["instance_id"]
        add(f"rds_{idx}_cpu", "AWS/RDS", "CPUUtilization", dims, "Average", "cpu_utilization", svc, iid, 1.0, "rds")
        add(f"rds_{idx}_conn", "AWS/RDS", "DatabaseConnections", dims, "Average", "active_connections", svc, iid, 1.0, "rds")
        add(f"rds_{idx}_riops", "AWS/RDS", "ReadIOPS", dims, "Average", "_rds_riops", svc, iid, 1.0, "rds")
        add(f"rds_{idx}_wiops", "AWS/RDS", "WriteIOPS", dims, "Average", "_rds_wiops", svc, iid, 1.0, "rds")

    return queries, meta


def collect_cloudwatch_metrics(
    cw_client: Any,
    queries: list[dict[str, Any]],
    meta: dict[str, dict[str, Any]],
    start_time: datetime,
    end_time: datetime,
    region: str,
) -> list[dict[str, Any]]:
    if not queries:
        return []

    raw_series: dict[tuple[str, str, str], dict[str, float]] = {}
    for offset in range(0, len(queries), MAX_QUERIES_PER_CW_CALL):
        batch = queries[offset : offset + MAX_QUERIES_PER_CW_CALL]
        paginator = cw_client.get_paginator("get_metric_data")
        for page in paginator.paginate(
            MetricDataQueries=batch,
            StartTime=start_time,
            EndTime=end_time,
            ScanBy="TimestampAscending",
        ):
            for res in page.get("MetricDataResults", []):
                info = meta.get(res["Id"])
                if not info:
                    continue
                key = (info["service"], info["instance_id"], res["Id"].rsplit("_", 1)[0])
                for ts, val in zip(res.get("Timestamps", []), res.get("Values", [])):
                    iso = ts.astimezone(timezone.utc).isoformat()
                    raw_series.setdefault(key, {})
                    bucket = raw_series[key].setdefault(iso, {})  # type: ignore[assignment]
                    bucket[info["metric_name"]] = float(val) * info["scale"]

    samples: list[dict[str, Any]] = []
    for (service, instance_id, prefix), by_time in raw_series.items():
        source_kind = "aws-cloudwatch"
        tags = {"source": source_kind, "region": region, "collector": prefix.split("_")[0]}
        for iso, values in sorted(by_time.items()):
            emitted = dict(values)
            if "_disk_read_ops" in emitted or "_disk_write_ops" in emitted:
                emitted["disk_iops"] = emitted.pop("_disk_read_ops", 0.0) + emitted.pop("_disk_write_ops", 0.0)
            if "_rds_riops" in emitted or "_rds_wiops" in emitted:
                emitted["disk_iops"] = emitted.pop("_rds_riops", 0.0) + emitted.pop("_rds_wiops", 0.0)
            if "_alb_5xx" in emitted:
                five_xx = emitted.pop("_alb_5xx", 0.0)
                req_count = emitted.get("request_rate", 0.0) * 60.0
                emitted["error_rate"] = (five_xx / req_count * 100.0) if req_count > 0 else 0.0

            for metric_name, val in emitted.items():
                if metric_name.startswith("_"):
                    continue
                samples.append(
                    {
                        "time": iso,
                        "service": service,
                        "instance_id": instance_id,
                        "metric_name": metric_name,
                        "value": round(float(val), 5),
                        "tags": tags,
                    }
                )
    return samples


def probe_http_targets(probes: dict[str, str], region: str) -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()
    for target_spec, url in probes.items():
        svc, iid = split_target(target_spec, "probe")
        t0 = time.monotonic()
        err = 0.0
        try:
            with urlopen(Request(url, method="GET"), timeout=8) as resp:
                if resp.status >= 500:
                    err = 100.0
        except HTTPError as exc:
            if exc.code >= 500:
                err = 100.0
        except (URLError, TimeoutError, OSError):
            err = 100.0
        latency_ms = (time.monotonic() - t0) * 1000.0
        tags = {"source": "aws-http-probe", "region": region}
        samples.extend(
            [
                {
                    "time": now,
                    "service": svc,
                    "instance_id": iid,
                    "metric_name": "response_latency_ms",
                    "value": round(latency_ms, 3),
                    "tags": tags,
                },
                {
                    "time": now,
                    "service": svc,
                    "instance_id": iid,
                    "metric_name": "error_rate",
                    "value": err,
                    "tags": tags,
                },
            ]
        )
    return samples


def collect_cost_explorer(
    ce_client: Any,
    account_label: str,
    days: int = 30,
) -> list[dict[str, Any]]:
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days)
    if start >= today:
        return []

    charges: list[dict[str, Any]] = []
    next_token: str | None = None
    while True:
        kwargs: dict[str, Any] = {
            "TimePeriod": {"Start": start.isoformat(), "End": today.isoformat()},
            "Granularity": "DAILY",
            "Metrics": ["UnblendedCost", "UsageQuantity"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        }
        if next_token:
            kwargs["NextPageToken"] = next_token
        resp = ce_client.get_cost_and_usage(**kwargs)
        for day_result in resp.get("ResultsByTime", []):
            day_str = day_result["TimePeriod"]["Start"]
            hour_iso = f"{day_str}T00:00:00+00:00"
            for group in day_result.get("Groups", []):
                aws_service = group["Keys"][0]
                metrics = group["Metrics"]
                amount = float(metrics["UnblendedCost"]["Amount"])
                qty = float(metrics.get("UsageQuantity", {}).get("Amount", 0.0) or 0.0)
                if amount <= 0 and qty <= 0:
                    continue
                resource = sanitize_id(aws_service, "aws-service")
                charges.append(
                    {
                        "hour": hour_iso,
                        "service": sanitize_id(account_label, "aws-account"),
                        "resource": resource,
                        "sku": resource,
                        "quantity": max(0.0, round(qty, 6)),
                        "cost": max(0.0, round(amount, 6)),
                    }
                )
        next_token = resp.get("NextPageToken")
        if not next_token:
            break
    return charges


def run_once(
    session: boto3.Session,
    metrics_url: str,
    billing_url: str,
    backfill_minutes: int,
    last_cost_sync: float,
    cost_interval: int,
    cost_days: int,
) -> float:
    region = session.region_name or os.getenv("AWS_REGION", "us-east-1")
    service_tag = os.getenv("AWS_SERVICE_TAG", "Name")
    include_cw_agent = os.getenv("AWS_CW_AGENT_ENABLED", "true").lower() == "true"
    alb_service_map = parse_mapping(os.getenv("AWS_ALB_SERVICE_MAP"))
    probes = parse_mapping(os.getenv("AWS_PROBE_URLS"))
    account_label = os.getenv("AWS_ACCOUNT_LABEL", "aws-account")

    ec2_targets = discover_ec2(
        session.client("ec2", region_name=region),
        parse_csv(os.getenv("AWS_EC2_INSTANCE_IDS")),
        service_tag,
    )
    ecs_targets = discover_ecs(
        session.client("ecs", region_name=region),
        parse_csv(os.getenv("AWS_ECS_CLUSTERS")),
        parse_csv(os.getenv("AWS_ECS_SERVICES")),
    )
    alb_targets = discover_albs(
        session.client("elbv2", region_name=region),
        parse_csv(os.getenv("AWS_ALB_NAMES")),
        alb_service_map,
    )
    rds_targets = discover_rds(
        session.client("rds", region_name=region),
        parse_csv(os.getenv("AWS_RDS_DB_IDS")),
    )

    queries, meta = build_cw_queries(
        ec2_targets, ecs_targets, alb_targets, rds_targets, include_cw_agent
    )
    end_time = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    start_time = end_time - timedelta(minutes=backfill_minutes)
    samples = collect_cloudwatch_metrics(
        session.client("cloudwatch", region_name=region),
        queries,
        meta,
        start_time,
        end_time,
        region,
    )
    if probes:
        samples.extend(probe_http_targets(probes, region))

    if samples:
        sent = post_metrics(metrics_url, samples)
        log.info(
            "Ingested %d real AWS metric points (EC2=%d, ECS=%d, ALB=%d, RDS=%d)",
            sent,
            len(ec2_targets),
            len(ecs_targets),
            len(alb_targets),
            len(rds_targets),
        )
    else:
        log.info(
            "No CloudWatch datapoints returned for window %s..%s (EC2=%d, ECS=%d, ALB=%d, RDS=%d)",
            start_time.isoformat(),
            end_time.isoformat(),
            len(ec2_targets),
            len(ecs_targets),
            len(alb_targets),
            len(rds_targets),
        )

    now_mono = time.monotonic()
    cost_enabled = os.getenv("AWS_COST_EXPLORER_ENABLED", "true").lower() == "true"
    if cost_enabled and (last_cost_sync == 0 or now_mono - last_cost_sync >= cost_interval):
        try:
            ce = session.client("ce", region_name="us-east-1")
            charges = collect_cost_explorer(ce, account_label, days=cost_days)
            for idx in range(0, len(charges), 4000):
                post_json(billing_url, {"charges": charges[idx : idx + 4000]}, timeout=60)
            log.info("Ingested %d real AWS Cost Explorer daily lines", len(charges))
            last_cost_sync = now_mono
        except (ClientError, BotoCoreError) as exc:
            log.warning("AWS Cost Explorer sync skipped/failed: %s", exc)

    return last_cost_sync


def main() -> None:
    metrics_url = os.getenv("METRICS_URL", "http://localhost:8000/api/v1/metrics")
    billing_url = os.getenv("BILLING_URL", "http://localhost:8000/api/v1/costs/billing")
    poll_interval = max(30, int(os.getenv("AWS_POLL_INTERVAL_SECONDS", "60")))
    backfill_minutes = max(5, int(os.getenv("AWS_BACKFILL_MINUTES", "65")))
    cost_interval = max(300, int(os.getenv("AWS_COST_POLL_INTERVAL_SECONDS", "21600")))
    cost_days = max(1, min(90, int(os.getenv("AWS_COST_DAYS", "30"))))

    waiting_logged = False
    first_run = True
    last_cost_sync = 0.0

    while True:
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"
        session = boto3.Session(region_name=region)
        if not has_aws_credentials(session):
            if not waiting_logged:
                log.info(
                    "Waiting for AWS credentials (set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in .env)..."
                )
                waiting_logged = True
            time.sleep(30)
            continue

        waiting_logged = False
        try:
            window = backfill_minutes if first_run else 5
            last_cost_sync = run_once(
                session,
                metrics_url,
                billing_url,
                window,
                last_cost_sync,
                cost_interval,
                cost_days,
            )
            first_run = False
        except (NoCredentialsError, ClientError, BotoCoreError) as exc:
            log.warning("AWS API error: %s", exc)
        except (URLError, HTTPError, TimeoutError, RuntimeError) as exc:
            log.warning("CloudPulse API unavailable (%s), retrying next interval", exc)
        except Exception:
            log.exception("Unexpected error in AWS collector")

        time.sleep(poll_interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
