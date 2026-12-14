from pathlib import Path
import json
import re
from typing import TypedDict

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from langgraph.graph import END, START, StateGraph


class Run(TypedDict, total=False):
    service: str
    target: str
    metric: str
    severity: str
    evidence: dict
    action: str
    reason: str
    filename: str
    code: str
    rollback: str
    before: float
    after: float
    anomalous: bool
    verified: bool
    utilization: int
    alert_id: str


targets = json.loads(Path(__file__).with_name("targets.json").read_text())


def plan(state):
    action = "alert_only"
    name = state["service"]
    k8s = state["target"] == "kubernetes"
    if state["severity"] == "HIGH" and re.fullmatch(
        r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", name
    ):
        if state["metric"] == "cpu_utilization":
            action = "scale"
        elif state["metric"] == "pod_restarts" and k8s and state.get("alert_id"):
            action = "restart"
        elif state["metric"] == "memory_usage":
            if name in targets:
                action = "resize" if k8s else "migrate"
            elif k8s:
                action = "scale"
    return {
        "action": action,
        "reason": (
            state["evidence"]["summary"]
            if action != "alert_only"
            else "Operator investigation required for this signal or target."
        ),
    }


templates = Environment(
    loader=FileSystemLoader(Path(__file__).with_name("templates")),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


def execute(state):
    name = state["service"]
    terraform = state["target"] == "terraform"
    filename = {
        "resize": "resources.patch.yaml",
        "restart": "restart.patch.yaml",
        "migrate": "instance_override.tf",
    }.get(state["action"], "scaling.tf" if terraform else "hpa.yaml")
    inventory = targets.get(name, {})
    directory = (
        inventory["terraform_module"]
        if state["action"] == "migrate"
        else f"cloudpulse/{name}"
    )
    code = templates.get_template(filename + ".j2").render(
        name=name,
        inventory=inventory,
        alert_id=state.get("alert_id", ""),
        variable="cloudpulse_" + name.replace("-", "_"),
        utilization=state.get("utilization", 65),
        resource="memory" if state["metric"] == "memory_usage" else "cpu",
    )
    return {
        "filename": f"{directory}/{filename}",
        "code": code,
        "rollback": "Revert the reviewed commit and redeploy the previously approved configuration.",
    }


def verify(state):
    return {"verified": state["after"] < state["before"] and not state["anomalous"]}


graph = StateGraph(Run)
for name, node in (("planner", plan), ("executor", execute), ("verifier", verify)):
    graph.add_node(name, node)
graph.add_conditional_edges(START, lambda s: "verifier" if "after" in s else "planner")
graph.add_conditional_edges(
    "planner", lambda s: END if s["action"] == "alert_only" else "executor"
)
graph.add_edge("executor", END)
graph.add_edge("verifier", END)
workflow = graph.compile()
