import os
from contextlib import contextmanager
from github import Auth, Github, GithubException


@contextmanager
def repository():
    token, owner, name = (
        os.getenv(key)
        for key in ("GITHUB_TOKEN", "GITHUB_REPO_OWNER", "GITHUB_REPO_NAME")
    )
    if not all((token, owner, name)):
        raise ValueError(
            "Configure the GitHub token, repository owner and name to publish."
        )
    with Github(auth=Auth.Token(token), timeout=15, retry=0) as client:
        yield client.get_repo(f"{owner}/{name}")


def format_pr_body(path, proposal):
    lines = [
        proposal["reason"],
        "",
        f"**Proposed change:** `{path}` ({proposal.get('action', 'remediate')} on `{proposal.get('target', 'infra')}`)",
    ]
    evidence = proposal.get("evidence") or {}
    if "forecast" in evidence and "baseline" in evidence:
        lines.append(
            f"**Forecast evidence ({evidence.get('model', 'ml').upper()}):** "
            f"Current `{proposal.get('before')}`, {evidence.get('minutes_ahead', 30)}-min forecast "
            f"`{evidence['forecast']:.2f}` vs typical baseline `{evidence['baseline']:.2f}`."
        )
    shap_rows = evidence.get("shap") or []
    if shap_rows:
        lines.append("")
        lines.append("### Explainable AI — Forecast Drivers (SHAP)")
        for item in shap_rows:
            lines.append(f"- `{item['feature']}`: `{item['contribution']:+.2f}`")
    lime_rows = evidence.get("lime") or []
    if lime_rows:
        lines.append("")
        lines.append("### Anomaly Weights (LIME)")
        for item in lime_rows:
            lines.append(f"- `{item['feature']}`: `{item['weight']:+.4f}`")
    lines.extend(
        [
            "",
            "Review the target and expected impact in staging. Integrate Deployment patches with the existing Deployment overlay, and confirm Terraform resource addresses with a plan.",
            "",
            f"**Rollback:** {proposal['rollback']}",
        ]
    )
    return "\n".join(lines)


def publish(key, proposal):
    with repository() as repo:
        branch = "cloudpulse/" + str(key)
        base = repo.default_branch
        for pr in repo.get_pulls(
            state="all", head=f"{repo.owner.login}:{branch}", base=base
        ):
            return pr.html_url, pr.number
        try:
            repo.get_branch(branch)
        except GithubException as exc:
            if exc.status != 404:
                raise
            repo.create_git_ref(
                "refs/heads/" + branch, repo.get_branch(base).commit.sha
            )
        path, content = proposal["filename"], proposal["code"]
        title = f"Review {proposal['action']} proposal for {proposal['service']}"
        try:
            file = repo.get_contents(path, ref=branch)
        except GithubException as exc:
            if exc.status != 404:
                raise
            repo.create_file(path, title, content, branch=branch)
        else:
            if file.decoded_content != content.encode():
                repo.update_file(path, title, content, file.sha, branch=branch)
        body = format_pr_body(path, proposal)
        pr = repo.create_pull(
            title=title, body=body, head=branch, base=base, draft=True
        )
        return pr.html_url, pr.number


def merged(number):
    with repository() as repo:
        return repo.get_pull(number).is_merged()
