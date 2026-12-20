"use client";

import { Check, Download, Smartphone } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTop } from "@/components/ui/card";
import { GITLEE_APP_VERSION, GITLEE_TAGLINE } from "@/lib/version";
import { usePwaInstall } from "@/providers/pwa-provider";

export function PwaInstallCard() {
  const { canInstall, isInstalled, promptInstall } = usePwaInstall();
  const [installOutcome, setInstallOutcome] = useState<string | null>(null);

  const handleInstall = async () => {
    const result = await promptInstall();
    if (result === "accepted") {
      setInstallOutcome("App installation started.");
    } else if (result === "dismissed") {
      setInstallOutcome("Installation dismissed — you can install anytime from browser controls.");
    }
  };

  return (
    <Card style={{ display: "grid", gap: 10 }}>
      <CardTop>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <Smartphone size={14} style={{ color: "var(--accent)" }} />
          Application &amp; Progressive Web App
        </span>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <Badge tone="violet">Gitlee {GITLEE_APP_VERSION}</Badge>
          {isInstalled && (
            <Badge tone="green">
              <Check size={11} />
              INSTALLED
            </Badge>
          )}
        </div>
      </CardTop>

      <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.5 }}>
        {GITLEE_TAGLINE} Install Gitlee as a desktop or mobile Progressive Web App. Offline mode
        serves static assets only — private session API responses are never cached persistently.
      </p>

      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        {canInstall && !isInstalled ? (
          <Button variant="primary" onClick={() => void handleInstall()}>
            <Download size={13} />
            Install Gitlee App
          </Button>
        ) : !isInstalled ? (
          <span className="muted mono" style={{ fontSize: 11.5 }}>
            Manual install: open your browser menu and select &ldquo;Install Gitlee&rdquo; or
            &ldquo;Add to Home Screen&rdquo;.
          </span>
        ) : null}
      </div>

      {installOutcome && (
        <div className="muted" style={{ fontSize: 12 }}>
          {installOutcome}
        </div>
      )}
    </Card>
  );
}
