"use client";

import { useCallback, useEffect, useState } from "react";
import type { Source } from "../hooks/useMetrics";
import { api } from "../lib/api";

type Prediction = {
  metric: string;
  current_value: number;
  is_anomaly: boolean;
  predicted_values: {
    minutes_ahead: number;
    value: number;
    prophet_value: number;
  }[];
};
type Forecast = { timestamp: string; model: string; predictions: Prediction[] };
type View = { result: Forecast } | { message: string };

const metricInfo: Record<string, { label: string; unit: string }> = {
  cpu_utilization: { label: "CPU load", unit: "%" },
  memory_usage: { label: "Memory (RAM)", unit: "%" },
  request_rate: { label: "Traffic", unit: "req/s" },
};
const apiRoot = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const format = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

function valueFor(
  p: Prediction,
  v: Prediction["predicted_values"][number],
  method: string,
) {
  if (method === "persistence") return p.current_value;
  if (method === "prophet") return v.prophet_value;
  return v.value;
}

function rowStatus(p: Prediction, method: string) {
  const isPercent = p.metric !== "request_rate";
  const peak = Math.max(
    p.current_value,
    ...p.predicted_values.map((v) => valueFor(p, v, method)),
  );
  if (isPercent && peak >= 90) {
    return { tone: "danger", label: "Overload ≥90%" };
  }
  if (p.is_anomaly) {
    return { tone: "warn", label: "Unusual" };
  }
  if (isPercent && peak >= 75) {
    return { tone: "warn", label: "Busy ≥75%" };
  }
  return { tone: "ok", label: "Safe" };
}

export function ForecastPanel({ service, instance_id }: Source) {
  const [view, setView] = useState<View>({ message: "Loading forecast…" });
  const [method, setMethod] = useState("primary");
  const [refreshing, setRefreshing] = useState(false);

  const fetchForecast = useCallback(
    async (signal?: AbortSignal) => {
      const query = new URLSearchParams({ instance_id });
      const response = await fetch(
        apiRoot + "/predictions/" + encodeURIComponent(service) + "?" + query,
        { signal, cache: "no-store" },
      );
      const body = await response.json();
      return response.ok
        ? ({ result: body } as View)
        : ({
            message:
              typeof body.detail === "string"
                ? body.detail
                : "Forecast unavailable for this range.",
          } as View);
    },
    [service, instance_id],
  );

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const next = await fetchForecast(controller.signal);
        if (!controller.signal.aborted) setView(next);
      } catch {
        if (!controller.signal.aborted)
          setView({ message: "Forecast unavailable. Retrying…" });
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 60000);
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [fetchForecast]);

  async function refreshNow() {
    setRefreshing(true);
    try {
      const result = await api<Forecast>("/predictions/forecast", {
        service,
        instance_id,
      });
      setView({ result });
    } catch (e) {
      setView({ message: String(e) });
    } finally {
      setRefreshing(false);
    }
  }

  let outlook = {
    tone: "ok",
    label: "Safe for next 60m",
  };
  if ("result" in view) {
    const statuses = view.result.predictions.map((p) => rowStatus(p, method));
    if (statuses.some((s) => s.tone === "danger")) {
      outlook = { tone: "danger", label: "Overload risk ≥90%" };
    } else if (statuses.some((s) => s.tone === "warn")) {
      outlook = { tone: "warn", label: "Elevated outlook" };
    }
  }

  return (
    <section className="details" aria-label="60-minute forecast">
      <div className="details-title">
        <div>
          <h2>60-Minute Forecast</h2>
          <p className="card-explain">
            Predicts CPU, memory, and traffic ahead so you can scale before
            slowdowns.
          </p>
        </div>
        <div className="actions" style={{ margin: 0 }}>
          {"result" in view && (
            <span className={`pill ${outlook.tone}`}>{outlook.label}</span>
          )}
          <button
            type="button"
            className="secondary-btn"
            disabled={refreshing}
            onClick={refreshNow}
          >
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      {"message" in view ? (
        <p className="notice" style={{ marginTop: "1rem", marginBottom: 0 }}>
          {view.message}
        </p>
      ) : (
        <>
          <div className="controls" style={{ paddingBottom: 0, marginTop: "0.9rem" }}>
            <label>
              Model
              <select
                value={method}
                onChange={(event) => setMethod(event.target.value)}
              >
                <option value="primary">
                  {view.result.model === "lstm"
                    ? "LSTM (AI Pattern)"
                    : "Prophet (Warm-up)"}
                </option>
                {view.result.model === "lstm" && (
                  <option value="prophet">Prophet</option>
                )}
                <option value="persistence">Last reading</option>
              </select>
            </label>
            <span className="forecast-note">
              Minute ending {new Date(view.result.timestamp).toLocaleTimeString()}
            </span>
          </div>

          <div className="forecast-scroll">
            <table className="forecast-table">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  <th scope="col">Now</th>
                  {[15, 30, 60].map((h) => (
                    <th scope="col" key={h}>
                      +{h} min
                    </th>
                  ))}
                  <th scope="col">Outlook</th>
                </tr>
              </thead>
              <tbody>
                {view.result.predictions.map((p) => {
                  const info = metricInfo[p.metric] ?? {
                    label: p.metric,
                    unit: "",
                  };
                  const status = rowStatus(p, method);
                  return (
                    <tr key={p.metric}>
                      <th scope="row">{info.label}</th>
                      <td>
                        {format.format(p.current_value)} {info.unit}
                      </td>
                      {p.predicted_values.map((v) => (
                        <td key={v.minutes_ahead}>
                          {format.format(valueFor(p, v, method))} {info.unit}
                        </td>
                      ))}
                      <td>
                        <span className={`pill ${status.tone}`}>
                          {status.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
