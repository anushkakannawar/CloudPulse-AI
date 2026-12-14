from contextlib import contextmanager
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import yaml
from github import GithubException

from agents import github_pr
from agents.workflow import workflow
from backend.app.api.routes.costs import Charge, recommend


def test_real_cloud_charge_accepts_arbitrary_sku_with_explicit_cost():
    from datetime import datetime, timedelta, timezone

    past_hour = (datetime.now(timezone.utc) - timedelta(hours=2)).replace(
        minute=0, second=0, microsecond=0
    )
    charge = Charge(
        hour=past_hour,
        service="aws-account",
        resource="Amazon-Elastic-Compute-Cloud-Compute",
        sku="Amazon-Elastic-Compute-Cloud-Compute",
        quantity=24.0,
        cost=4.61,
    )
    assert charge.cost == 4.61
    with pytest.raises(ValueError):
        Charge(
            hour=past_hour,
            service="aws-account",
            resource="Amazon-EC2",
            sku="Amazon-EC2",
            quantity=1.0,
        )


def test_cost_rules_require_complete_windows_and_do_not_double_count():
    row = dict(
        service="demo",
        resource="idle",
        sku="m5.xlarge",
        n24=23,
        max24=4.9,
        n7=167,
        avg7=12,
        n30=719,
        io30=0,
        last_quantity=1,
    )
    assert recommend(row) is None
    assert recommend({**row, "n24": 24, "n7": 168})["monthly_savings_usd"] == 140.16
    assert (
        recommend({**row, "n24": 24, "max24": 5, "n7": 168})["action"]
        == "Resize to t3.medium"
    )
    assert recommend({**row, "sku": "gp3", "n30": 720, "io30": 1}) is None
    assert (
        recommend({**row, "sku": "gp3", "n30": 720, "last_quantity": 500})[
            "monthly_savings_usd"
        ]
        == 40.15
    )


def test_graph_routes_and_manifest():
    state = dict(
        service="api-gateway",
        metric="cpu_utilization",
        severity="HIGH",
        target="kubernetes",
        evidence={"summary": "High CPU"},
    )
    result = workflow.invoke(state)
    manifest = yaml.safe_load(result["code"])
    assert manifest["spec"]["scaleTargetRef"]["name"] == "api-gateway"
    assert (
        manifest["spec"]["metrics"][0]["resource"]["target"]["averageUtilization"] == 65
    )
    assert workflow.invoke({**state, "severity": "MEDIUM"})["action"] == "alert_only"
    assert not workflow.invoke({"before": 92, "after": 41, "anomalous": True})[
        "verified"
    ]


def test_memory_and_restart_proposals_are_target_specific():
    memory = dict(
        service="api-gateway",
        metric="memory_usage",
        severity="HIGH",
        target="kubernetes",
        evidence={"summary": "Memory pressure"},
        alert_id=str(uuid4()),
    )
    patch = yaml.safe_load(workflow.invoke(memory)["code"])
    container = patch["spec"]["template"]["spec"]["containers"][0]
    assert container == {
        "name": "api-gateway",
        "resources": {"requests": {"memory": "384Mi"}, "limits": {"memory": "768Mi"}},
    }
    migration = workflow.invoke({**memory, "target": "terraform"})
    assert migration["action"] == "migrate"
    assert migration["filename"] == "infra/api-gateway/instance_override.tf"
    assert 'resource "aws_instance" "gateway"' in migration["code"]
    assert 'instance_type = "r5.xlarge"' in migration["code"]
    assert (
        workflow.invoke({**memory, "service": "unknown", "target": "terraform"})[
            "action"
        ]
        == "alert_only"
    )
    restart = workflow.invoke({**memory, "metric": "pod_restarts"})
    annotations = yaml.safe_load(restart["code"])["spec"]["template"]["metadata"][
        "annotations"
    ]
    assert annotations["cloudpulse.ai/restart-review"] == memory["alert_id"]


def fake_repository(monkeypatch):
    repo = MagicMock()
    repo.default_branch = "main"
    repo.owner.login = "example"
    repo.get_branch.side_effect = lambda name: (
        MagicMock() if name == "main" else repo.get_git_branch(name)
    )
    missing = GithubException(404, {"message": "Not Found"}, {})
    repo.get_git_branch.side_effect = missing
    repo.get_contents.side_effect = missing
    pr = repo.create_pull.return_value
    pr.html_url = "https://example.invalid/pulls/42"
    pr.number = 42
    repo.get_pulls.side_effect = lambda **kwargs: (
        [pr] if repo.create_pull.called else []
    )

    @contextmanager
    def provider():
        yield repo

    monkeypatch.setattr(github_pr, "repository", provider)
    return repo


def test_github_draft_is_idempotent(monkeypatch):
    repo = fake_repository(monkeypatch)
    proposal = workflow.invoke(
        dict(
            service="api",
            metric="cpu_utilization",
            severity="HIGH",
            target="terraform",
            before=93.2,
            evidence={
                "summary": "High CPU",
                "model": "lstm",
                "minutes_ahead": 30,
                "baseline": 41.0,
                "forecast": 95.4,
                "shap": [{"feature": "request_rate", "contribution": 42.1}],
                "lime": [{"feature": "1-minute change", "weight": 0.18}],
            },
        )
    )
    key = uuid4()
    for _ in range(2):
        _, number = github_pr.publish(key, proposal)
        assert number == 42
    repo.create_pull.assert_called_once()
    assert repo.create_pull.call_args.kwargs["draft"]
    assert "SHAP" in repo.create_pull.call_args.kwargs["body"]
    assert "request_rate" in repo.create_pull.call_args.kwargs["body"]
    assert repo.create_file.call_args.kwargs["branch"] != "main"
