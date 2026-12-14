"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";

type NavAlert = { status: string; severity: string };
type NavRun = { status: string };

const wsBase = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

export function TopNav() {
  const pathname = usePathname();
  const [openAlerts, setOpenAlerts] = useState(0);
  const [pendingFixes, setPendingFixes] = useState(0);

  const refresh = useCallback(
    () =>
      Promise.all([api<NavAlert[]>("/alerts"), api<NavRun[]>("/agents/runs")])
        .then(([alerts, runs]) => {
          setOpenAlerts(
            alerts.filter(
              (a) => a.status === "ACTIVE" || a.status === "ACKNOWLEDGED",
            ).length,
          );
          setPendingFixes(
            runs.filter((r) =>
              [
                "LOCAL_REVIEW",
                "PR_OPEN",
                "AWAITING_METRICS",
                "NEEDS_REVIEW",
              ].includes(r.status),
            ).length,
          );
        })
        .catch(() => {
          // Keep previous counts if backend is temporarily unreachable.
        }),
    [],
  );

  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, 30000);
    let socket: WebSocket | undefined;
    try {
      socket = new WebSocket(wsBase + "/alerts");
      socket.onmessage = () => void refresh();
    } catch {
      // Ignore socket errors; polling remains active.
    }
    return () => {
      clearInterval(timer);
      socket?.close();
    };
  }, [refresh]);

  const links = [
    { href: "/", label: "Live Health", badge: 0 },
    { href: "/alerts", label: "Alerts", badge: openAlerts },
    { href: "/runs", label: "Auto-Fixes", badge: pendingFixes },
    { href: "/costs", label: "Costs", badge: 0 },
    { href: "/assistant", label: "Assistant", badge: 0 },
  ];

  return (
    <nav aria-label="Main">
      {links.map(({ href, label, badge }) => {
        const active =
          href === "/" ? pathname === "/" : pathname.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            className={active ? "nav-active" : undefined}
            aria-current={active ? "page" : undefined}
          >
            {label}
            {badge > 0 && (
              <span className="nav-badge" aria-label={`${badge} pending`}>
                {badge}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

