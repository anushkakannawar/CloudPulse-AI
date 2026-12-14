"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useMetrics, useSources, type Source } from "../hooks/useMetrics";
import { ForecastPanel } from "../components/ForecastPanel";
import { api } from "../lib/api";

type ActiveAlert = {
  id: string;
  service: string;
  instance_id: string;
  metric: string;
  severity: string;
  status: string;
  title: string;
};

type AgentRunSummary = {
  id: string;
  status: string;
};

const charts = [
  {
    name: "cpu_utilization",
    title: "Processor load (CPU)",
    unit: "%",
    color: "#116955",
    hint: "Healthy < 75% · Alert at 90%",
  },
  {
    name: "memory_usage",
    title: "Working memory (RAM)",
    unit: "%",
    color: "#6f52ac",
    hint: "Healthy < 75% · Crash risk near 100%",
  },
  {
    name: "request_rate",
    title: "Customer traffic",
    unit: "req/s",
    color: "#256d9f",
    hint: "Live user & API requests per second",
  },
  {
    name: "network_in_bytes_per_second",
    title: "Inbound data flow",
    unit: "kB/s",
    color: "#a45420",
    hint: "Incoming network traffic",
  },
];

const signalCards = [
  {
    name: "response_latency_ms",
    title: "Response speed",
    unit: "ms",
    hint: "Fast < 150 ms",
    status: (v: number) =>
      v >= 300
        ? { tone: "danger", label: "Slow" }
        : v >= 150
          ? { tone: "warn", label: "Warm" }
          : { tone: "ok", label: "Fast" },
  },
  {
    name: "error_rate",
    title: "Failed requests",
    unit: "%",
    hint: "Target: ~0%",
    status: (v: number) =>
      v >= 5
        ? { tone: "danger", label: "Errors" }
        : v >= 1
          ? { tone: "warn", label: "Minor" }
          : { tone: "ok", label: "Clean" },
  },
  {
    name: "pod_restarts",
    title: "Restarts",
    unit: "count",
    hint: "Crash limit: 2",
    status: (v: number) =>
      v >= 2
        ? { tone: "danger", label: "Crashing" }
        : v >= 1
          ? { tone: "warn", label: "Restarted" }
          : { tone: "ok", label: "Stable" },
  },
  {
    name: "disk_iops",
    title: "Disk activity",
    unit: "IOPS",
    hint: "Storage ops/sec",
    status: () => ({ tone: "neutral", label: "Normal" }),
  },
  {
    name: "active_connections",
    title: "Live connections",
    unit: "sessions",
    hint: "Current open sessions",
    status: () => ({ tone: "neutral", label: "Open" }),
  },
];

const initialSource = { service: "api-gateway", instance_id: "sim-01" };
const fmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const clock = (ms: number) =>
  new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function percentStatus(value: number | undefined) {
  if (value === undefined) return { tone: "neutral", label: "Waiting" };
  if (value >= 90) return { tone: "danger", label: "Critical ≥90%" };
  if (value >= 75) return { tone: "warn", label: "Busy ≥75%" };
  return { tone: "ok", label: "Healthy" };
}

export default function Dashboard() {
  const [minutes, setMinutes] = useState(5);
  const [sourceKey, setSourceKey] = useState("");
  const sources = useSources();
  const choices = sources.length ? sources : [initialSource];
  const source =
    choices.find((s) => s.service + "/" + s.instance_id === sourceKey) ||
    choices[0];
  const controls = (
    <div className="controls">
      <label>
        Service
        <select
          value={source.service + "/" + source.instance_id}
          onChange={(e) => setSourceKey(e.target.value)}
        >
          {choices.map((s) => (
            <option
              key={s.service + "/" + s.instance_id}
              value={s.service + "/" + s.instance_id}
            >
              {s.service} / {s.instance_id}
            </option>
          ))}
        </select>
      </label>
      <div className="range" role="group" aria-label="History window">
        {[1, 5, 15].map((n) => (
          <button
            key={n}
            aria-pressed={n === minutes}
            onClick={() => setMinutes(n)}
          >
            {n}m
          </button>
        ))}
      </div>
    </div>
  );
  return (
    <MetricView
      key={[source.service, source.instance_id, minutes].join("/")}
      source={source}
      minutes={minutes}
      controls={controls}
    />
  );
}

function MetricView({
  source,
  minutes,
  controls,
}: {
  source: Source;
  minutes: number;
  controls: React.ReactNode;
}) {
  const { samples, connection, historyError, now } = useMetrics(
    source,
    minutes,
  );
  const [openAlerts, setOpenAlerts] = useState<ActiveAlert[]>([]);
  const [pendingRuns, setPendingRuns] = useState<AgentRunSummary[]>([]);
  const [scanning, setScanning] = useState(false);
  const [scanMsg, setScanMsg] = useState("");

  const loadSummary = useCallback(
    () =>
      Promise.all([
        api<ActiveAlert[]>("/alerts"),
        api<AgentRunSummary[]>("/agents/runs"),
      ])
        .then(([alerts, runs]) => {
          setOpenAlerts(
            alerts.filter(
              (a) => a.status === "ACTIVE" || a.status === "ACKNOWLEDGED",
            ),
          );
          setPendingRuns(
            runs.filter((r) =>
              [
                "LOCAL_REVIEW",
                "PR_OPEN",
                "AWAITING_METRICS",
                "NEEDS_REVIEW",
              ].includes(r.status),
            ),
          );
        })
        .catch(() => {}),
    [],
  );

  useEffect(() => {
    void loadSummary();
    const timer = setInterval(loadSummary, 20000);
    return () => clearInterval(timer);
  }, [loadSummary]);

  async function scanNow() {
    setScanning(true);
    setScanMsg("");
    try {
      const res = await api<ActiveAlert[]>("/alerts/scan", source);
      const active = res.filter(
        (a) => a.status === "ACTIVE" || a.status === "ACKNOWLEDGED",
      );
      setScanMsg(
        active.length
          ? `Scan complete: ${active.length} open alert${active.length > 1 ? "s" : ""} on ${source.service}.`
          : `Scan complete: ${source.service} is healthy.`,
      );
      await loadSummary();
    } catch (e) {
      setScanMsg(String(e));
    } finally {
      setScanning(false);
    }
  }

  const latest = new Map(samples.map((sample) => [sample.metric_name, sample]));
  const last = samples[samples.length - 1];
  const cpu = latest.get("cpu_utilization")?.value;
  const mem = latest.get("memory_usage")?.value;
  const err = latest.get("error_rate")?.value;
  const lat = latest.get("response_latency_ms")?.value;
  const restarts = latest.get("pod_restarts")?.value;

  const sourceAlerts = openAlerts.filter(
    (a) => a.service === source.service && a.instance_id === source.instance_id,
  );
  const highAlerts = openAlerts.filter((a) => a.severity === "HIGH");
  const sourceHigh = sourceAlerts.some((a) => a.severity === "HIGH");
  const isDanger =
    sourceHigh ||
    (cpu !== undefined && cpu >= 90) ||
    (mem !== undefined && mem >= 90) ||
    (err !== undefined && err >= 5) ||
    (restarts !== undefined && restarts >= 2);
  const isWarn =
    !isDanger &&
    (sourceAlerts.length > 0 ||
      highAlerts.length > 0 ||
      (cpu !== undefined && cpu >= 75) ||
      (mem !== undefined && mem >= 75) ||
      (lat !== undefined && lat >= 250) ||
      (err !== undefined && err >= 1));

  const heroTone = isDanger ? "danger" : isWarn ? "warn" : "";
  const heroBadge = isDanger
    ? { cls: "danger", text: "Action Needed" }
    : isWarn
      ? { cls: "warn", text: "Watch Closely" }
      : { cls: "ok", text: "Healthy" };

  let heroTitle = `${source.service} is running normally`;
  if (isDanger) {
    heroTitle = sourceHigh
      ? `${source.service}: ${sourceAlerts[0].title}`
      : `${source.service} crossed a critical threshold`;
  } else if (isWarn) {
    heroTitle =
      highAlerts.length > 0 && !sourceHigh
        ? `${source.service} is normal, but ${highAlerts[0].service} has a high alert`
        : `${source.service} is running hotter than usual`;
  }

  const rawSource = last?.tags?.source;
  const dataOrigin =
    rawSource === "aws-cloudwatch" || rawSource === "aws-http-probe"
      ? { tone: "ok", label: "Real AWS" }
      : rawSource === "simulator"
        ? { tone: "neutral", label: "Demo Data" }
        : null;

  return (
    <main>
      <div className="page-head">
        <div>
          <h1>Live Health</h1>
          <p className="page-sub">
            Real-time server load, 60-minute crash predictions, and instant
            health scans.
          </p>
        </div>
        <div className="actions" style={{ margin: 0 }}>
          {dataOrigin && (
            <span className={`pill ${dataOrigin.tone}`}>{dataOrigin.label}</span>
          )}
          <span
            className={`pill ${connection === "Connected" ? "ok" : "warn"}`}
            role="status"
          >
            {connection === "Connected" ? "Live" : connection}
          </span>
        </div>
      </div>

      <section className={`hero-banner compact ${heroTone}`} aria-label="Health summary">
        <div className="hero-top">
          <div>
            <span className={`pill ${heroBadge.cls}`}>{heroBadge.text}</span>
            <h2 className="hero-title">{heroTitle}</h2>
            {scanMsg && <p className="card-explain">{scanMsg}</p>}
          </div>
          <div className="hero-actions">
            <button
              type="button"
              className="btn-secondary"
              disabled={scanning}
              onClick={scanNow}
            >
              {scanning ? "Scanning…" : "Scan Now"}
            </button>
            {openAlerts.length > 0 && (
              <Link
                href="/alerts"
                className={`btn-link ${isDanger ? "danger" : ""}`}
              >
                Alerts ({openAlerts.length})
              </Link>
            )}
            {pendingRuns.length > 0 && (
              <Link href="/runs" className="btn-link">
                Approve Fixes ({pendingRuns.length})
              </Link>
            )}
          </div>
        </div>
      </section>

      {controls}

      {historyError && (
        <p className="notice" role="alert">
          Metric history unavailable. Retrying…
        </p>
      )}

      <div className="chart-grid">
        {charts.map(({ name, title, unit, color, hint }) => {
          const data = samples
            .filter((s) => s.metric_name === name)
            .map((s) => ({
              time: Date.parse(s.time),
              value: unit === "kB/s" ? s.value / 1000 : s.value,
            }));
          const value = data[data.length - 1]?.value;
          const badge =
            unit === "%"
              ? percentStatus(value)
              : value === undefined
                ? { tone: "neutral", label: "Waiting" }
                : { tone: "neutral", label: "Live" };
          return (
            <section className="chart-card" key={name} aria-label={title}>
              <div className="card-head">
                <div>
                  <h2>
                    <i style={{ backgroundColor: color }} />
                    {title}
                  </h2>
                  <p className="card-explain">{hint}</p>
                </div>
                <span className={`pill ${badge.tone}`}>{badge.label}</span>
              </div>

              <div className="reading">
                {value === undefined ? "—" : fmt.format(value)}{" "}
                <small>{unit}</small>
              </div>

              {unit === "%" && (
                <div className="meter-bar" title="Red mark = 90% alert threshold">
                  <div
                    className="meter-fill"
                    style={{
                      width: `${Math.min(100, Math.max(0, value ?? 0))}%`,
                      background:
                        (value ?? 0) >= 90
                          ? "#b9332d"
                          : (value ?? 0) >= 75
                            ? "#c2821a"
                            : color,
                    }}
                  />
                  <span className="meter-limit" />
                </div>
              )}

              {data.length ? (
                <div className="plot">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={data}
                      margin={{ left: 0, right: 16, top: 8, bottom: 0 }}
                    >
                      <defs>
                        <linearGradient id={name} x1="0" y1="0" x2="0" y2="1">
                          <stop
                            offset="0%"
                            stopColor={color}
                            stopOpacity={0.2}
                          />
                          <stop
                            offset="100%"
                            stopColor={color}
                            stopOpacity={0.015}
                          />
                        </linearGradient>
                      </defs>
                      <CartesianGrid
                        stroke="#e6eae7"
                        vertical={false}
                        strokeDasharray="3 4"
                      />
                      <XAxis
                        dataKey="time"
                        type="number"
                        domain={[now - minutes * 60000, now]}
                        tickFormatter={clock}
                        tickCount={4}
                        tickLine={false}
                        axisLine={false}
                        minTickGap={36}
                      />
                      <YAxis
                        width={38}
                        domain={[0, unit === "%" ? 100 : "auto"]}
                        tickCount={3}
                        tickLine={false}
                        axisLine={false}
                      />
                      <Tooltip
                        labelFormatter={(time) =>
                          new Date(Number(time)).toLocaleTimeString()
                        }
                        formatter={(v) => [
                          fmt.format(Number(v)) + " " + unit,
                          title,
                        ]}
                      />
                      <Area
                        type="linear"
                        dataKey="value"
                        stroke={color}
                        fill={"url(#" + name + ")"}
                        strokeWidth={2}
                        dot={data.length === 1}
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="empty">Waiting for samples…</div>
              )}
            </section>
          );
        })}
      </div>

      <section className="details">
        <div className="details-title">
          <h2>System Signals</h2>
          <span>
            {last
              ? "Updated " + new Date(last.time).toLocaleTimeString()
              : "Awaiting sample"}
          </span>
        </div>
        <dl>
          {signalCards.map((item) => {
            const point = latest.get(item.name);
            const badge =
              point !== undefined
                ? item.status(point.value)
                : { tone: "neutral", label: "Waiting" };
            return (
              <div className="signal-item" key={item.name}>
                <div className="signal-head">
                  <dt>{item.title}</dt>
                  <span className={`pill ${badge.tone}`}>{badge.label}</span>
                </div>
                <dd>
                  {point ? fmt.format(point.value) : "—"}{" "}
                  <small>{item.unit}</small>
                </dd>
                <p className="signal-hint">{item.hint}</p>
              </div>
            );
          })}
        </dl>
      </section>

      <ForecastPanel {...source} />
    </main>
  );
}
