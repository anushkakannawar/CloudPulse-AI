"use client";
import { useCallback, useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from "recharts";
import { api } from "../../lib/api";

type Rec = {
  service: string;
  id: string;
  resource: string;
  action: string;
  reason: string;
  monthly_savings_usd: number;
  status: string;
};

type Summary = {
  days: { day: string; category: string; usd: number }[];
  total_usd: number;
  monthly_savings_usd: number;
  recommendations: Rec[];
  transfer_spikes: {
    service: string;
    hour: string;
    usd: number;
    baseline_usd: number;
  }[];
};

const money = (v: number) =>
  v.toLocaleString(undefined, { style: "currency", currency: "USD" });

const categoryLabels: Record<string, string> = {
  compute: "Compute",
  storage: "Storage",
  transfer: "Transfer",
};

export default function Costs() {
  const [data, setData] = useState<Summary>();
  const [error, setError] = useState("");
  const load = useCallback(
    () =>
      api<Summary>("/costs/summary")
        .then((value) => {
          setData(value);
          setError("");
        })
        .catch((e) => setError(String(e))),
    [],
  );
  useEffect(() => {
    void load();
    const timer = setInterval(load, 60000);
    return () => clearInterval(timer);
  }, [load]);

  const days = new Map<string, Record<string, number | string>>();
  for (const row of data?.days ?? []) {
    const day = row.day.slice(0, 10);
    const entry = days.get(day) ?? { day };
    entry[row.category] = row.usd;
    days.set(day, entry);
  }

  async function review(id: string) {
    try {
      await api("/costs/recommendations/" + id + "/apply", {});
      await load();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <main>
      <div className="page-head">
        <div>
          <h1>Costs &amp; Savings</h1>
          <p className="page-sub">
            Daily spend by category, unusual bandwidth spikes, and safe
            right-sizing savings.
          </p>
        </div>
      </div>

      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {!data ? (
        <p>Loading billing history…</p>
      ) : (
        <>
          <section className="kpi-grid" aria-label="Cost summary">
            <div className="kpi-card">
              <div className="kpi-label">30-Day Spend</div>
              <div className="reading">{money(data.total_usd)}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Monthly Savings Available</div>
              <div className="reading">{money(data.monthly_savings_usd)}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Transfer Spikes (24h)</div>
              <div className="reading">{data.transfer_spikes.length}</div>
            </div>
          </section>

          <section className="details">
            <h2>Daily Spend (Last 30 Days)</h2>
            <div style={{ height: 235, marginTop: "0.9rem" }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={[...days.values()]}>
                  <CartesianGrid vertical={false} stroke="#e6eae7" />
                  <XAxis dataKey="day" minTickGap={40} />
                  <YAxis width={52} tickFormatter={(v) => `$${v}`} />
                  <Tooltip
                    formatter={(v, key) => [
                      money(Number(v)),
                      categoryLabels[String(key)] ?? String(key),
                    ]}
                  />
                  <Legend
                    formatter={(value) =>
                      categoryLabels[String(value)] ?? String(value)
                    }
                  />
                  {["compute", "storage", "transfer"].map((key, i) => (
                    <Bar
                      stackId="cost"
                      key={key}
                      dataKey={key}
                      fill={["#286950", "#9675ab", "#4a89ad"][i]}
                    />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {data.transfer_spikes.length > 0 && (
            <section className="details">
              <div className="details-title">
                <h2>Transfer Spikes</h2>
                <span className="pill warn">
                  {data.transfer_spikes.length} detected
                </span>
              </div>
              {data.transfer_spikes.map((s) => (
                <div className="entry" key={s.service + s.hour}>
                  <strong>{s.service}</strong> ·{" "}
                  {new Date(s.hour).toLocaleString()} —{" "}
                  <strong>{money(s.usd)}</strong>/hr (normal{" "}
                  {money(s.baseline_usd)}/hr)
                </div>
              ))}
            </section>
          )}

          <section className="details">
            <div className="details-title">
              <h2>Savings Recommendations</h2>
              <span className="pill ok">
                Save {money(data.monthly_savings_usd)}/mo
              </span>
            </div>
            {data.recommendations.length === 0 && (
              <p style={{ marginTop: "0.9rem" }}>
                No idle or oversized resources detected.
              </p>
            )}
            {data.recommendations.map((r) => (
              <article className="entry" key={r.id}>
                <div className="details-title">
                  <h3>
                    {r.service} / {r.resource} ·{" "}
                    {money(r.monthly_savings_usd)}/mo
                  </h3>
                  <span
                    className={`pill ${r.status === "open" ? "warn" : "ok"}`}
                  >
                    {r.status === "open" ? "Open" : "Requested"}
                  </span>
                </div>
                <p style={{ margin: "0.3rem 0 0.65rem" }}>
                  <strong>{r.action}.</strong> {r.reason}
                </p>
                <button
                  disabled={r.status !== "open"}
                  onClick={() => review(r.id)}
                >
                  {r.status === "open" ? "Request Review" : "Review Requested"}
                </button>
              </article>
            ))}
          </section>
        </>
      )}
    </main>
  );
}
