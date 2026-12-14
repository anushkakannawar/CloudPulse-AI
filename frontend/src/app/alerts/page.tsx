"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, apiRoot } from "../../lib/api";

type Alert = {
  id: string;
  service: string;
  instance_id: string;
  metric: string;
  title: string;
  description: string;
  severity: string;
  status: string;
  observed_at: string;
};

type RunRef = {
  id: string;
  alert_id: string;
  target: string;
  status: string;
};

type Explanation = {
  metric: string;
  summary: string;
  plain_summary: string;
  generator: string;
} & (
  | { count: number }
  | {
      shap: { feature: string; contribution: number }[];
      lime: { feature: string; weight: number }[];
      local_r2: number;
    }
);

const featureNames: Record<string, string> = {
  cpu_utilization: "Processor use (CPU)",
  memory_usage: "Memory use",
  request_rate: "Traffic",
  pod_restarts: "Service restarts",
  "5-minute mean": "Average over 5 minutes",
  "1-minute change": "Change in the last minute",
};

const priorities: Record<string, { label: string; tone: string }> = {
  HIGH: { label: "High Priority", tone: "danger" },
  MEDIUM: { label: "Warning", tone: "warn" },
};

const statuses: Record<string, { label: string; tone: string }> = {
  ACTIVE: { label: "Open", tone: "danger" },
  ACKNOWLEDGED: { label: "Seen", tone: "warn" },
  RESOLVED: { label: "Cleared", tone: "ok" },
  ESCALATED: { label: "Escalated", tone: "neutral" },
};

const signedNumber = new Intl.NumberFormat(undefined, {
  maximumSignificantDigits: 3,
  signDisplay: "exceptZero",
});

function Weights({
  rows,
  unit,
}: {
  rows: { name: string; value: number }[];
  unit?: string;
}) {
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 0.000001);
  return (
    <ul className="weights">
      {rows.map((r) => (
        <li key={r.name}>
          <span>{featureNames[r.name] ?? r.name}</span>
          <meter aria-hidden="true" min={0} max={max} value={Math.abs(r.value)} />
          <strong>
            {signedNumber.format(r.value)} {unit}
          </strong>
        </li>
      ))}
    </ul>
  );
}

function ExplanationText({ data }: { data: Explanation }) {
  return (
    <>
      <div className="takeaway">{data.plain_summary ?? data.summary}</div>
      {"shap" in data && (
        <details>
          <summary>View AI driver weights (SHAP &amp; LIME)</summary>
          <h4>Forecast Drivers (SHAP)</h4>
          <Weights
            rows={data.shap.map((s) => ({
              name: s.feature,
              value: s.contribution,
            }))}
            unit={data.metric === "request_rate" ? "req/s" : "pts"}
          />
          <h4>Unusual Pattern Weights (LIME · R² {data.local_r2.toFixed(2)})</h4>
          <Weights
            rows={data.lime.map((s) => ({ name: s.feature, value: s.weight }))}
          />
        </details>
      )}
    </>
  );
}

export default function Alerts() {
  const router = useRouter();
  const [rows, setRows] = useState<Alert[] | null>(null),
    [runs, setRuns] = useState<RunRef[]>([]),
    [filter, setFilter] = useState<"open" | "all" | "resolved">("open"),
    [error, setError] = useState(""),
    [details, setDetails] = useState<Record<string, Explanation>>({}),
    [shown, setShown] = useState<Record<string, boolean>>({}),
    [busy, setBusy] = useState("");

  const load = useCallback(
    () =>
      Promise.all([api<Alert[]>("/alerts"), api<RunRef[]>("/agents/runs")])
        .then(([alertRows, runRows]) => {
          setRows(alertRows);
          setRuns(runRows);
          setError("");
        })
        .catch((e) => setError(String(e))),
    [],
  );

  useEffect(() => {
    void load();
    const timer = setInterval(load, 30000);
    const socket = new WebSocket(
      (process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws") + "/alerts",
    );
    socket.onmessage = () => void load();
    return () => {
      clearInterval(timer);
      socket.close();
    };
  }, [load]);

  async function explain(id: string) {
    if (details[id]) {
      setShown((prev) => ({ ...prev, [id]: !prev[id] }));
      return;
    }
    setBusy(id);
    setError("");
    try {
      const result = await api<Explanation>("/alerts/" + id + "/explanation");
      setDetails((prev) => ({ ...prev, [id]: result }));
      setShown((prev) => ({ ...prev, [id]: true }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy("");
    }
  }

  async function ack(id: string) {
    try {
      const r = await fetch(apiRoot + "/alerts/" + id + "/acknowledge", {
        method: "PUT",
      });
      if (!r.ok) throw Error("Acknowledgement failed");
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  async function propose(id: string, target: string) {
    setBusy(id);
    setError("");
    try {
      await api("/agents/trigger", { alert_id: id, target });
      router.push("/runs");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy("");
    }
  }

  const openRows =
    rows?.filter((r) => r.status === "ACTIVE" || r.status === "ACKNOWLEDGED") ??
    [];
  const highOpenCount = openRows.filter((r) => r.severity === "HIGH").length;
  const medOpenCount = openRows.filter((r) => r.severity === "MEDIUM").length;
  const clearedCount =
    rows?.filter((r) => r.status === "RESOLVED" || r.status === "ESCALATED")
      .length ?? 0;

  const visible =
    rows?.filter((r) => {
      if (filter === "open")
        return r.status === "ACTIVE" || r.status === "ACKNOWLEDGED";
      if (filter === "resolved")
        return r.status === "RESOLVED" || r.status === "ESCALATED";
      return true;
    }) ?? [];

  return (
    <main>
      <div className="page-head">
        <div>
          <h1>Alerts</h1>
          <p className="page-sub">
            Active crashes, overload warnings, and plain-English AI
            explanations.
          </p>
        </div>
      </div>

      {rows && (
        <section className="kpi-grid" aria-label="Alert summary">
          <div className="kpi-card">
            <div className="kpi-label">High Priority</div>
            <div className="reading">{highOpenCount}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Warnings</div>
            <div className="reading">{medOpenCount}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Cleared</div>
            <div className="reading">{clearedCount}</div>
          </div>
        </section>
      )}

      <div className="filter-row" role="group" aria-label="Filter alerts">
        <button
          aria-pressed={filter === "open"}
          onClick={() => setFilter("open")}
        >
          Open ({openRows.length})
        </button>
        <button
          aria-pressed={filter === "resolved"}
          onClick={() => setFilter("resolved")}
        >
          Cleared ({clearedCount})
        </button>
        <button
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
        >
          All ({rows?.length ?? 0})
        </button>
      </div>

      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {!rows && !error && <p>Loading alerts…</p>}
      {rows && visible.length === 0 && (
        <section className="details">
          <h2>
            {filter === "open" ? "No open alerts" : "No alerts in this view"}
          </h2>
        </section>
      )}

      {visible.map((r) => {
        const prio = priorities[r.severity] ?? {
          label: r.severity,
          tone: "neutral",
        };
        const st = statuses[r.status] ?? { label: r.status, tone: "neutral" };
        const existingRuns = runs.filter((run) => run.alert_id === r.id);
        return (
          <section className="details alert-card" key={r.id}>
            <div className="details-title">
              <h2>
                {r.title ?? featureNames[r.metric] ?? r.metric} ·{" "}
                <small>{r.service}</small>
              </h2>
              <div className="actions" style={{ margin: 0 }}>
                <span className={`pill ${prio.tone}`}>{prio.label}</span>
                <span className={`pill ${st.tone}`}>{st.label}</span>
              </div>
            </div>
            <p>{r.description}</p>
            <p className="alert-meta">
              Instance {r.instance_id} ·{" "}
              <time dateTime={r.observed_at}>
                {new Date(r.observed_at).toLocaleString()}
              </time>
            </p>
            <div className="actions">
              <button
                disabled={busy === r.id}
                onClick={() => explain(r.id)}
                aria-expanded={!!shown[r.id]}
                aria-controls={`explanation-${r.id}`}
              >
                {busy === r.id
                  ? "Analyzing…"
                  : shown[r.id]
                    ? "Hide Explanation"
                    : "Explain Why"}
              </button>
              {r.status === "ACTIVE" && (
                <button className="secondary-btn" onClick={() => ack(r.id)}>
                  Mark Seen
                </button>
              )}
              {existingRuns.length > 0 && (
                <Link href="/runs" className="btn-link">
                  Open Fix ({existingRuns[0].target}) →
                </Link>
              )}
              {["ACTIVE", "ACKNOWLEDGED"].includes(r.status) &&
                ["kubernetes", "terraform"]
                  .filter((t) => !existingRuns.some((run) => run.target === t))
                  .map((t) => (
                    <button
                      className="secondary-btn"
                      disabled={busy === r.id}
                      key={t}
                      onClick={() => propose(r.id, t)}
                    >
                      Create {t === "kubernetes" ? "Kubernetes" : "Terraform"}{" "}
                      Fix
                    </button>
                  ))}
            </div>
            <article
              id={`explanation-${r.id}`}
              className="alert-explanation"
              hidden={!shown[r.id]}
            >
              {shown[r.id] && <ExplanationText data={details[r.id]} />}
            </article>
          </section>
        );
      })}
    </main>
  );
}
