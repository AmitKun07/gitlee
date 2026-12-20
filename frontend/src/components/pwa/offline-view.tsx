"use client";

import { RefreshCw, WifiOff } from "lucide-react";
import Image from "next/image";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export function OfflineView() {
  const [online, setOnline] = useState(false);

  useEffect(() => {
    setOnline(navigator.onLine);
    const onOnline = () => setOnline(true);
    const onOffline = () => setOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: 20,
        background: "var(--bg)",
        color: "var(--text)",
      }}
    >
      <Card style={{ maxWidth: 480, width: "100%", padding: 26, display: "grid", gap: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Image src="/brand/gitlee-mark.svg" alt="Gitlee" width={26} height={26} unoptimized />
            <strong className="mono" style={{ fontSize: 15 }}>
              GITLEE
            </strong>
          </div>
          <Badge tone={online ? "green" : "red"}>
            {online ? "CONNECTION RESTORED" : "OFFLINE"}
          </Badge>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <WifiOff size={18} style={{ color: "var(--accent-secondary)", flexShrink: 0 }} />
          <h1 style={{ margin: 0, fontSize: 20 }}>Live Connection Unavailable</h1>
        </div>

        <p className="muted" style={{ margin: 0, fontSize: 13.5, lineHeight: 1.55 }}>
          Gitlee does not cache private anonymous-session profiles, GitHub/LeetCode telemetry, or
          analytics offline so another session&apos;s data can never appear stale or leak across
          workspaces. Reconnect to load your live workspace.
        </p>

        <div style={{ display: "flex", gap: 8 }}>
          <Button variant="primary" onClick={() => window.location.reload()}>
            <RefreshCw size={13} />
            Retry Connection
          </Button>
        </div>
      </Card>
    </div>
  );
}
