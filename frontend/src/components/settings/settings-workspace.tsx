"use client";

import { AlertTriangle, Check, RefreshCw, RotateCcw, Shield } from "lucide-react";
import { useState } from "react";
import { PwaInstallCard } from "@/components/pwa/pwa-install-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTop } from "@/components/ui/card";
import { TechnicalTable } from "@/components/ui/table";
import { useSession } from "@/hooks/use-session";
import { formatApiError } from "@/lib/api/errors";
import type { SessionRangePreset } from "@/types/session";

function formatTimestamp(iso: string | null): string {
  if (!iso) return "Unavailable";
  const parsed = new Date(iso);
  return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleString();
}

export function SettingsWorkspace() {
  const { session, isReplacingSession, refreshSession, startNewSession, updatePreferences } =
    useSession();
  const [confirmReset, setConfirmReset] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [presetOverride, setPresetOverride] = useState<SessionRangePreset | null>(null);
  const [compactTablesOverride, setCompactTablesOverride] = useState<boolean | null>(null);

  const preset: SessionRangePreset =
    presetOverride ?? session?.preferences.default_range_preset ?? "90d";
  const compactTables: boolean =
    compactTablesOverride ?? session?.preferences.compact_tables ?? true;

  const handleRefresh = async () => {
    setRefreshing(true);
    setErrorMsg(null);
    setFeedback(null);
    try {
      await refreshSession();
      setFeedback("Session expiration extended within backend lifetime policy.");
    } catch (err) {
      setErrorMsg(formatApiError(err));
    } finally {
      setRefreshing(false);
    }
  };

  const handleStartNewSession = async () => {
    setErrorMsg(null);
    setFeedback(null);
    try {
      await startNewSession();
      setPresetOverride(null);
      setCompactTablesOverride(null);
      setConfirmReset(false);
    } catch (err) {
      setErrorMsg(formatApiError(err));
    }
  };

  const handleSavePreferences = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPrefs(true);
    setErrorMsg(null);
    setFeedback(null);
    try {
      await updatePreferences({
        default_range_preset: preset,
        compact_tables: compactTables,
      });
      setPresetOverride(null);
      setCompactTablesOverride(null);
      setFeedback("Workspace preferences saved to current anonymous session.");
    } catch (err) {
      setErrorMsg(formatApiError(err));
    } finally {
      setSavingPrefs(false);
    }
  };

  return (
    <div className="content" style={{ display: "grid", gap: 14 }}>
      <div className="title">
        <div>
          <p className="eyebrow">SYSTEM // SESSION &amp; WORKSPACE</p>
          <h1>Settings &amp; Browser Session</h1>
          <p>
            Manage your anonymous browser session, inspect enforced backend limits, and
            configure workspace defaults.
          </p>
        </div>
      </div>

      {feedback && (
        <div className="alert-banner" style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <Check size={14} style={{ color: "var(--status-ok)" }} />
          <span>{feedback}</span>
        </div>
      )}

      {errorMsg && (
        <div className="alert-banner alert-error" role="alert">
          {errorMsg}
        </div>
      )}

      {/* Anonymous Browser Session Card */}
      <div className="grid-two" style={{ marginTop: 0 }}>
        <Card style={{ display: "grid", gap: 14 }}>
          <CardTop>
            <span>Anonymous Browser Session</span>
            <Badge tone={session?.active ? "green" : "red"}>
              {session?.active ? "Active" : "Inactive"}
            </Badge>
          </CardTop>

          <div className="grid-two" style={{ marginTop: 0 }}>
            <div>
              <div className="metric-label muted" style={{ fontSize: 10 }}>
                MASKED SESSION ID
              </div>
              <div className="mono" style={{ fontSize: 13, marginTop: 3 }}>
                {session?.masked_id ?? "Unavailable"}
              </div>
            </div>
            <div>
              <div className="metric-label muted" style={{ fontSize: 10 }}>
                CREATED AT
              </div>
              <div className="mono" style={{ fontSize: 12, marginTop: 3 }}>
                {formatTimestamp(session?.created_at ?? null)}
              </div>
            </div>
            <div>
              <div className="metric-label muted" style={{ fontSize: 10 }}>
                LAST ACTIVITY
              </div>
              <div className="mono" style={{ fontSize: 12, marginTop: 3 }}>
                {formatTimestamp(session?.last_seen_at ?? null)}
              </div>
            </div>
            <div>
              <div className="metric-label muted" style={{ fontSize: 10 }}>
                EXPIRES AT
              </div>
              <div className="mono" style={{ fontSize: 12, marginTop: 3 }}>
                {formatTimestamp(session?.expires_at ?? null)}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", paddingTop: 6 }}>
            <Button
              variant="secondary"
              loading={refreshing}
              onClick={handleRefresh}
              disabled={isReplacingSession}
            >
              <RefreshCw size={13} />
              Extend Session
            </Button>

            {!confirmReset ? (
              <Button
                variant="destructive"
                onClick={() => setConfirmReset(true)}
                disabled={isReplacingSession}
              >
                <RotateCcw size={13} />
                Start New Session
              </Button>
            ) : (
              <div
                className="alert-banner alert-warn"
                style={{ width: "100%", display: "grid", gap: 8 }}
                role="alertdialog"
                aria-label="Confirm starting a new browser session"
              >
                <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
                  <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 2 }} />
                  <span>
                    Starting a new session revokes this browser session immediately and clears
                    cached workspace state. Profiles and data from the old session will NOT
                    automatically transfer.
                  </span>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <Button
                    variant="destructive"
                    loading={isReplacingSession}
                    onClick={handleStartNewSession}
                  >
                    Confirm Start New Session
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={isReplacingSession}
                    onClick={() => setConfirmReset(false)}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </div>
        </Card>

        {/* Session Data Notice + Workspace Preferences */}
        <div style={{ display: "grid", gap: 12 }}>
          <Card style={{ display: "grid", gap: 10 }}>
            <CardTop>
              <span>Session Data Notice</span>
              <Shield size={14} style={{ color: "var(--accent)" }} />
            </CardTop>
            <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.5 }}>
              {session?.data_notice ??
                "Your Gitlee profiles, linked provider information, analytics, comparisons, and conversations are scoped to this browser session. There is no login account."}
            </p>
            <p className="muted" style={{ margin: 0, fontSize: 12, lineHeight: 1.5 }}>
              Session tokens are stored exclusively in an HttpOnly server cookie and never in
              browser localStorage. Clearing browser cookies or switching browsers makes an
              existing session inaccessible.
            </p>
          </Card>

          <Card>
            <form onSubmit={handleSavePreferences} style={{ display: "grid", gap: 12 }}>
              <CardTop>
                <span>Workspace Preferences</span>
              </CardTop>

              <div className="grid-two" style={{ marginTop: 0 }}>
                <label>
                  <span>Default Analytics Window</span>
                  <select
                    value={preset}
                    onChange={(e) => setPresetOverride(e.target.value as SessionRangePreset)}
                  >
                    <option value="7d">Last 7 days</option>
                    <option value="30d">Last 30 days</option>
                    <option value="90d">Last 90 days</option>
                    <option value="6m">Last 6 months</option>
                    <option value="12m">Last 12 months</option>
                  </select>
                </label>

                <label>
                  <span>Technical Table Density</span>
                  <select
                    value={compactTables ? "compact" : "comfortable"}
                    onChange={(e) => setCompactTablesOverride(e.target.value === "compact")}
                  >
                    <option value="compact">Compact developer tables</option>
                    <option value="comfortable">Standard spacing</option>
                  </select>
                </label>
              </div>

              <div>
                <Button type="submit" loading={savingPrefs}>
                  Save Preferences
                </Button>
              </div>
            </form>
          </Card>
        </div>
      </div>

      {/* Enforced Backend Session Quotas & Limits */}
      <Card style={{ display: "grid", gap: 10 }}>
        <CardTop>
          <span>Session Quotas &amp; Limits</span>
          <small className="muted">Configured backend enforcement</small>
        </CardTop>

        {session?.limits ? (
          <TechnicalTable ariaLabel="Configured session limits">
            <thead>
              <tr>
                <th>Policy / Limit</th>
                <th>Configured Value</th>
                <th>Scope</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Maximum Developer Profiles</td>
                <td className="mono">{session.limits.max_profiles}</td>
                <td>Per anonymous session</td>
              </tr>
              <tr>
                <td>Maximum Linked Provider Accounts</td>
                <td className="mono">{session.limits.max_provider_links}</td>
                <td>Combined GitHub + LeetCode per session</td>
              </tr>
              <tr>
                <td>Session Idle Expiration (TTL)</td>
                <td className="mono">{session.limits.session_ttl_hours} hours</td>
                <td>Sliding window with refresh cap</td>
              </tr>
              <tr>
                <td>Maximum Session Lifetime</td>
                <td className="mono">{session.limits.session_max_lifetime_days} days</td>
                <td>From initial session creation</td>
              </tr>
              <tr>
                <td>AI Coach Rate Limit</td>
                <td className="mono">
                  {session.limits.ai_enabled
                    ? `${session.limits.ai_requests_per_minute} req/min`
                    : "AI disabled (GITLEE_AI_ENABLED=false)"}
                </td>
                <td>Per developer slug inside session</td>
              </tr>
              <tr>
                <td>AI Max Question Length</td>
                <td className="mono">{session.limits.ai_max_input_chars} chars</td>
                <td>Sanitized input cap</td>
              </tr>
            </tbody>
          </TechnicalTable>
        ) : (
          <div className="empty">Session limits unavailable.</div>
        )}
      </Card>

      <PwaInstallCard />
    </div>
  );
}
