"use client";

import { useEffect, useState } from "react";

export type Source = { service: string; instance_id: string };
export type Sample = Source & {
  time: string;
  metric_name: string;
  value: number;
  tags: Record<string, string>;
};
const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const ws = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

export function useSources(): Source[] {
  const [sources, setSources] = useState<Source[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      try {
        const response = await fetch(api + "/metrics", {
          signal: controller.signal,
        });
        if (response.ok) setSources(await response.json());
      } catch {
        // Keep the last source selection while the backend reconnects.
      }
    }
    void refresh();
    const timer = setInterval(refresh, 10000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  return sources;
}

export function useMetrics({ service, instance_id }: Source, minutes: number) {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [connection, setConnection] = useState("Connecting");
  const [historyError, setHistoryError] = useState(false);
  const [now, setNow] = useState(Date.now);

  useEffect(() => {
    const controller = new AbortController();
    let socket: WebSocket;
    let retry: ReturnType<typeof setTimeout>;
    let retryDelay = 1000;
    let stopped = false;
    const points = new Map<string, Sample>();

    function merge(batch: Sample[]) {
      if (stopped) return;
      const clock = Date.now();
      const cutoff = clock - minutes * 60000;
      for (const sample of batch) {
        if (sample.service === service && sample.instance_id === instance_id) {
          const time = Date.parse(sample.time);
          if (time >= cutoff && time <= clock + 1000) {
            points.set(time + "/" + sample.metric_name, sample);
          }
        }
      }
      for (const [key, sample] of points) {
        if (Date.parse(sample.time) < cutoff) points.delete(key);
      }
      setSamples(
        Array.from(points.values()).sort(
          (a, b) => Date.parse(a.time) - Date.parse(b.time),
        ),
      );
      setNow(clock);
    }

    async function loadHistory() {
      const params = new URLSearchParams({
        bucket: "raw",
        instance_id,
        limit: "20000",
        start: new Date(Date.now() - minutes * 60000).toISOString(),
      });
      try {
        const response = await fetch(
          api +
            "/metrics/" +
            encodeURIComponent(service) +
            "/history?" +
            params,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error(String(response.status));
        merge(await response.json());
        if (!stopped) setHistoryError(false);
      } catch {
        if (!stopped) setHistoryError(true);
      }
    }

    function connect() {
      socket = new WebSocket(ws + "/metrics");
      socket.onopen = () => {
        if (stopped) return;
        setConnection("Connected");
        retryDelay = 1000;
        // Fill any disconnect gap after the new subscription is active.
        void loadHistory();
      };
      socket.onmessage = (event) => merge(JSON.parse(event.data).metrics);
      socket.onclose = () => {
        if (stopped) return;
        setConnection("Reconnecting");
        retry = setTimeout(connect, retryDelay);
        retryDelay = Math.min(15000, retryDelay * 2);
      };
    }
    connect();
    void loadHistory();
    const clock = setInterval(() => merge([]), 5000);
    const refresh = setInterval(loadHistory, 60000);
    return () => {
      stopped = true;
      controller.abort();
      clearTimeout(retry);
      clearInterval(clock);
      clearInterval(refresh);
      socket.close();
    };
  }, [service, instance_id, minutes]);
  return { samples, connection, historyError, now };
}
