"use client";
import { useEffect, useCallback, useState } from "react";
import { api } from "../../lib/api";

type Run = {
  id: string;
  status: string;
  pr_url: string | null;
  deployed_at: string | null;
  target: string;
  proposal: {
    service: string;
    instance_id: string;
    metric?: string;
    action?: string;
    reason: string;
    filename?: string;
    code?: string;
    rollback?: string;
  };
  verification: {
    before: number;
    after: number;
    observed_at: string;
    mode: string;
    verified?: boolean;
  } | null;
};

type AgentConfig = {
  github_configured: boolean;
  github_auto_draft: boolean;
  llm_provider: string;
};

const statusMeta: Record<string, { label: string; tone: string }> = {
  LOCAL_REVIEW: { label: "Ready to Apply", tone: "warn" },
  PR_OPEN: { label: "PR Open", tone: "warn" },
  AWAITING_METRICS: { label: "Checking Recovery…", tone: "warn" },
  VERIFIED: { label: "Fixed & Verified", tone: "ok" },
  NEEDS_REVIEW: { label: "Still Elevated", tone: "danger" },
  ALERT_ONLY: { label: "Manual Check", tone: "neutral" },
};

const metricUnits: Record<string, string> = {
  cpu_utilization: "% CPU",
  memory_usage: "% RAM",
  pod_restarts: "restarts",
  request_rate: "req/s",
};

export default function Runs() {
  const [runs, setRuns] = useState<Run[]>([]),
    [cfg, setCfg] = useState<AgentConfig | null>(null),
    [filter, setFilter] = useState<"pending" | "verifying" | "verified" | "all">(
      "pending",
    ),
    [loaded, setLoaded] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");

  const load = useCallback(
    () =>
      Promise.all([
        api<Run[]>("/agents/runs"),
        api<AgentConfig>("/agents/config").catch(() => null),
      ])
        .then(([value, config]) => {
          setRuns(value);
          if (config) setCfg(config);
          setLoaded(true);
          setError("");
        })
        .catch((e) => {
          setLoaded(true);
          setError(String(e));
        }),
    [],
  );

  useEffect(() => {
    void load();
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [load]);

  async function act(id: string, operation: string) {
    setError("");
    setBusy(id);
    try {
      await api("/agents/runs/" + id + "/" + operation, {});
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy("");
    }
  }

  const pendingRuns = runs.filter((r) =>
    ["LOCAL_REVIEW", "PR_OPEN"].includes(r.status),
  );
  const verifyingRuns = runs.filter(
    (r) => r.status === "AWAITING_METRICS" || r.status === "NEEDS_REVIEW",
  );
  const verifiedRuns = runs.filter((r) => r.status === "VERIFIED");

  const visible = runs.filter((r) => {
    if (filter === "pending")
      return ["LOCAL_REVIEW", "PR_OPEN"].includes(r.status);
    if (filter === "verifying")
      return r.status === "AWAITING_METRICS" || r.status === "NEEDS_REVIEW";
    if (filter === "verified") return r.status === "VERIFIED";
    return true;
  });

  return (
    <main>
      <div className="page-head">
        <div>
          <h1>Auto-Fixes</h1>
          <p className="page-sub">
            Approve AI-prepared Kubernetes or Terraform fixes and verify
            post-rollout recovery.
          </p>
        </div>
      </div>

      <section className="kpi-grid" aria-label="Remediation summary">
        <div className="kpi-card">
          <div className="kpi-label">Ready to Apply</div>
          <div className="reading">{pendingRuns.length}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Checking Recovery</div>
          <div className="reading">{verifyingRuns.length}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Verified Fixed</div>
          <div className="reading">{verifiedRuns.length}</div>
        </div>
      </section>

      <div className="filter-row" role="group" aria-label="Filter fixes">
        <button
          aria-pressed={filter === "pending"}
          onClick={() => setFilter("pending")}
        >
          Ready to Apply ({pendingRuns.length})
        </button>
        <button
          aria-pressed={filter === "verifying"}
          onClick={() => setFilter("verifying")}
        >
          Checking ({verifyingRuns.length})
        </button>
        <button
          aria-pressed={filter === "verified"}
          onClick={() => setFilter("verified")}
        >
          Verified ({verifiedRuns.length})
        </button>
        <button
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
        >
          All ({runs.length})
        </button>
      </div>

      {cfg && !cfg.github_configured && (
        <p className="card-explain" style={{ marginBottom: "1rem" }}>
          Local approval mode is active. (Optional: add{" "}
          <code>GITHUB_TOKEN</code>, <code>GITHUB_REPO_OWNER</code>, and{" "}
          <code>GITHUB_REPO_NAME</code> in <code>.env</code> to enable GitHub
          PRs.)
        </p>
      )}

      {error && (
        <p role="alert" className="notice">
          {error}
        </p>
      )}
      {!loaded && !error && <p>Loading fixes…</p>}
      {loaded && visible.length === 0 && (
        <section className="details">
          <h2>No fixes in this view</h2>
        </section>
      )}

      {visible.map((r) => {
        const meta = statusMeta[r.status] ?? {
          label: r.status,
          tone: "neutral",
        };
        const unit = r.proposal.metric
          ? metricUnits[r.proposal.metric] ?? ""
          : "";
        return (
          <section className="details" key={r.id}>
            <div className="details-title">
              <div>
                <h2>
                  {r.proposal.service} ·{" "}
                  {r.target === "kubernetes" ? "Kubernetes" : "Terraform"} (
                  {r.proposal.action ?? "review"})
                </h2>
                <p className="card-explain">{r.proposal.reason}</p>
              </div>
              <span className={`pill ${meta.tone}`}>{meta.label}</span>
            </div>

            {r.proposal.code && (
              <details style={{ marginTop: "0.75rem" }}>
                <summary>View Generated Code ({r.proposal.filename})</summary>
                <pre>{r.proposal.code}</pre>
                <p className="card-explain">Rollback: {r.proposal.rollback}</p>
              </details>
            )}

            <div className="actions" style={{ marginTop: "0.85rem" }}>
              {r.pr_url && (
                <a
                  href={r.pr_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn-secondary"
                >
                  Open GitHub PR ↗
                </a>
              )}
              {r.status === "LOCAL_REVIEW" && cfg?.github_configured && (
                <button
                  className="secondary-btn"
                  disabled={!!busy}
                  onClick={() => act(r.id, "publish")}
                >
                  Publish GitHub PR
                </button>
              )}
              {!r.deployed_at && r.proposal.code && (
                <button
                  disabled={!!busy}
                  onClick={() => act(r.id, "deployment")}
                >
                  {r.pr_url
                    ? "Confirm Deployed Merge"
                    : "Apply Fix Locally (Simulate Rollout)"}
                </button>
              )}
              {r.deployed_at && r.status !== "VERIFIED" && (
                <button disabled={!!busy} onClick={() => act(r.id, "verify")}>
                  Verify Recovery Now
                </button>
              )}
            </div>

            {r.verification && (
              <div
                className={`recovery-box ${r.status === "NEEDS_REVIEW" ? "warn" : ""}`}
              >
                <div>
                  <span>Before</span>
                  <strong>
                    {r.verification.before.toFixed(1)} {unit}
                  </strong>
                </div>
                <div>
                  <span>After</span>
                  <strong>
                    {r.verification.after.toFixed(1)} {unit}
                  </strong>
                </div>
                <div>
                  <span>Change</span>
                  <strong>
                    {(r.verification.after - r.verification.before).toFixed(1)}{" "}
                    {unit}
                  </strong>
                </div>
                <div>
                  <span>Checked</span>
                  <strong>
                    {new Date(r.verification.observed_at).toLocaleTimeString()}
                  </strong>
                </div>
              </div>
            )}
          </section>
        );
      })}
    </main>
  );
}
