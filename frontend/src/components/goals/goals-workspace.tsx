"use client";

import { Award, Bell, CheckCircle2, Plus, Target, Trash2 } from "lucide-react";
import { useState } from "react";
import { DashboardEmptyState } from "@/components/dashboard/dashboard-empty-state";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTop } from "@/components/ui/card";
import {
  useCreateGoalMutation,
  useDeleteGoalMutation,
  useGoalsProgress,
} from "@/hooks/queries/goal-queries";
import { useDeveloperProfile } from "@/hooks/queries/profile-queries";
import { useActiveSlug } from "@/hooks/use-active-slug";
import { formatApiError } from "@/lib/api/errors";
import type { GoalProgressResponse, GoalStatus, GoalType } from "@/types/api/goals";

const GOAL_TYPE_LABELS: Record<GoalType, string> = {
  leetcode_problems_solved: "LeetCode problems solved",
  leetcode_accepted_submissions: "LeetCode accepted submissions (window)",
  active_days: "Active coding days",
  weekly_activity: "Peak weekly contributions",
  github_contributions: "GitHub GraphQL contributions",
  consistent_weeks: "Consecutive active weeks",
};

function statusTone(status: GoalStatus): BadgeTone {
  if (status === "completed") return "green";
  if (status === "in_progress") return "violet";
  if (status === "insufficient_coverage") return "cyan";
  return "red";
}

function GoalCard({
  goal,
  onDelete,
  deleting,
}: {
  goal: GoalProgressResponse;
  onDelete: (id: string) => void;
  deleting: boolean;
}) {
  return (
    <Card style={{ display: "grid", gap: 10 }}>
      <CardTop>
        <div>
          <strong style={{ fontSize: 13.5 }}>{goal.title}</strong>
          <div className="muted mono" style={{ fontSize: 11, marginTop: 2 }}>
            {GOAL_TYPE_LABELS[goal.goal_type]}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <Badge tone={statusTone(goal.status)}>{goal.status.replace("_", " ")}</Badge>
          <Button
            variant="ghost"
            onClick={() => onDelete(goal.id)}
            disabled={deleting}
            aria-label={`Delete goal ${goal.title}`}
            title="Delete goal"
          >
            <Trash2 size={13} />
          </Button>
        </div>
      </CardTop>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5 }}>
        <span className="mono">
          {goal.coverage_sufficient ? `${goal.current_value} / ${goal.target_value}` : `Coverage required`}
        </span>
        <span className="mono" style={{ color: "var(--accent-secondary)" }}>
          {goal.progress_pct.toFixed(1)}%
        </span>
      </div>

      <div
        style={{
          height: 6,
          width: "100%",
          borderRadius: 999,
          background: "var(--surface-elevated)",
          overflow: "hidden",
        }}
        role="progressbar"
        aria-valuenow={Math.round(goal.progress_pct)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          style={{
            height: "100%",
            width: `${Math.min(100, Math.max(0, goal.progress_pct))}%`,
            background: goal.status === "completed" ? "var(--status-ok)" : "var(--accent)",
          }}
        />
      </div>

      <div className="muted mono" style={{ fontSize: 11, display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 6 }}>
        <span>
          {goal.start_date} → {goal.end_date}
        </span>
        <span>Quality: {goal.data_quality}</span>
      </div>

      {goal.limitation && (
        <div className="muted" style={{ fontSize: 11.5, borderTop: "1px solid var(--border)", paddingTop: 6 }}>
          {goal.limitation}
        </div>
      )}
    </Card>
  );
}

export function GoalsWorkspace() {
  const { activeSlug, selectSlug } = useActiveSlug();
  const [slugInput, setSlugInput] = useState("");
  const [prevSlug, setPrevSlug] = useState("");

  if (activeSlug !== prevSlug) {
    setPrevSlug(activeSlug);
    setSlugInput(activeSlug);
  }

  const profileQuery = useDeveloperProfile(activeSlug);
  const resolvedSlug = profileQuery.data?.slug ?? null;
  const progressQuery = useGoalsProgress(resolvedSlug);

  const createMutation = useCreateGoalMutation(resolvedSlug ?? "");
  const deleteMutation = useDeleteGoalMutation(resolvedSlug ?? "");

  const todayStr = new Date().toISOString().slice(0, 10);
  const thirtyDaysLater = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);

  const [goalType, setGoalType] = useState<GoalType>("active_days");
  const [title, setTitle] = useState("");
  const [targetValue, setTargetValue] = useState("15");
  const [startDate, setStartDate] = useState(todayStr);
  const [endDate, setEndDate] = useState(thirtyDaysLater);
  const [formError, setFormError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const parsedTarget = Number.parseInt(targetValue, 10);
    if (!title.trim()) {
      setFormError("Goal title is required.");
      return;
    }
    if (!Number.isFinite(parsedTarget) || parsedTarget < 1) {
      setFormError("Target value must be at least 1.");
      return;
    }
    if (startDate > endDate) {
      setFormError("Start date must be on or before end date.");
      return;
    }
    try {
      await createMutation.mutateAsync({
        goal_type: goalType,
        title: title.trim(),
        target_value: parsedTarget,
        start_date: startDate,
        end_date: endDate,
      });
      setTitle("");
    } catch (err) {
      setFormError(formatApiError(err));
    }
  };

  const data = progressQuery.data;
  const goals = data?.goals ?? [];
  const achievements = data?.achievements ?? [];
  const notifications = data?.notifications ?? [];
  const activeCount = goals.filter((g) => g.status === "in_progress").length;
  const completedCount = goals.filter((g) => g.status === "completed").length;

  return (
    <div className="content" style={{ display: "grid", gap: 14 }}>
      <div className="title">
        <div>
          <p className="eyebrow">DEVELOPER // PROGRESS &amp; MILESTONES</p>
          <h1>Goals &amp; Achievements</h1>
          <p>
            Measurable development goals and evidence-backed achievements calculated strictly from
            persisted GitHub, LeetCode, and unified activity records.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (slugInput.trim()) selectSlug(slugInput);
          }}
          style={{ display: "flex", gap: 6, alignItems: "center" }}
        >
          <input
            value={slugInput}
            onChange={(e) => setSlugInput(e.target.value)}
            placeholder="Developer slug"
            aria-label="Developer slug"
            style={{ width: 160 }}
          />
          <Button type="submit" variant="secondary">
            Load
          </Button>
        </form>
      </div>

      {(!activeSlug || profileQuery.error) && !profileQuery.isLoading && (
        <DashboardEmptyState
          onSelectSlug={selectSlug}
          initialSlugError={activeSlug && profileQuery.error ? formatApiError(profileQuery.error) : null}
        />
      )}

      {resolvedSlug && (
        <>
          <section className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
            <Card>
              <CardTop>
                <span>Active Goals</span>
                <Target size={15} style={{ color: "var(--accent)" }} />
              </CardTop>
              <strong className="kpi-value">{activeCount}</strong>
              <small>Currently tracked windows</small>
            </Card>
            <Card>
              <CardTop>
                <span>Completed</span>
                <CheckCircle2 size={15} style={{ color: "var(--status-ok)" }} />
              </CardTop>
              <strong className="kpi-value">{completedCount}</strong>
              <small>Verified with sufficient coverage</small>
            </Card>
            <Card>
              <CardTop>
                <span>Achievements</span>
                <Award size={15} style={{ color: "var(--accent-secondary)" }} />
              </CardTop>
              <strong className="kpi-value">{achievements.length}</strong>
              <small>Deterministic evidence milestones</small>
            </Card>
          </section>

          {notifications.length > 0 && (
            <Card style={{ display: "grid", gap: 8 }}>
              <CardTop>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Bell size={14} style={{ color: "var(--accent-secondary)" }} />
                  Recent Progress Notifications
                </span>
              </CardTop>
              {notifications.map((note) => (
                <div
                  key={`${note.kind}-${note.related_id}`}
                  className="alert-banner"
                  style={{ fontSize: 12, display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}
                >
                  <strong>{note.title}</strong>
                  <span className="muted">{note.detail}</span>
                </div>
              ))}
            </Card>
          )}

          <Card>
            <form onSubmit={handleCreate} style={{ display: "grid", gap: 12 }}>
              <CardTop>
                <span>Create Developer Goal</span>
                <small className="muted">Calculated dynamically from persisted analytics</small>
              </CardTop>

              <div className="grid-two" style={{ marginTop: 0 }}>
                <label>
                  <span>Goal Metric</span>
                  <select
                    value={goalType}
                    onChange={(e) => setGoalType(e.target.value as GoalType)}
                  >
                    {Object.entries(GOAL_TYPE_LABELS).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>

                <label>
                  <span>Goal Title</span>
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g. Maintain 20 active days this month"
                    maxLength={140}
                  />
                </label>

                <label>
                  <span>Target Value</span>
                  <input
                    type="number"
                    min={1}
                    max={100000}
                    value={targetValue}
                    onChange={(e) => setTargetValue(e.target.value)}
                  />
                </label>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <label>
                    <span>Start Date</span>
                    <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
                  </label>
                  <label>
                    <span>End Date</span>
                    <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
                  </label>
                </div>
              </div>

              {formError && (
                <div className="alert-banner alert-error" role="alert">
                  {formError}
                </div>
              )}

              <div>
                <Button type="submit" loading={createMutation.isPending}>
                  <Plus size={13} />
                  Create Goal
                </Button>
              </div>
            </form>
          </Card>

          <section style={{ display: "grid", gap: 10 }}>
            <h2 style={{ fontSize: 15, margin: 0 }}>Tracked Goals ({goals.length})</h2>
            {goals.length === 0 ? (
              <Card>
                <div className="empty">No goals configured for @{resolvedSlug} yet.</div>
              </Card>
            ) : (
              <div className="grid-two" style={{ marginTop: 0 }}>
                {goals.map((goal) => (
                  <GoalCard
                    key={goal.id}
                    goal={goal}
                    deleting={deleteMutation.isPending}
                    onDelete={(id) => deleteMutation.mutate(id)}
                  />
                ))}
              </div>
            )}
          </section>

          <section style={{ display: "grid", gap: 10 }}>
            <h2 style={{ fontSize: 15, margin: 0 }}>
              Deterministic Achievements ({achievements.length})
            </h2>
            {achievements.length === 0 ? (
              <Card>
                <div className="empty">
                  No deterministic milestones unlocked yet. Link and sync your GitHub or LeetCode
                  accounts to evaluate progress.
                </div>
              </Card>
            ) : (
              <div className="grid-two" style={{ marginTop: 0 }}>
                {achievements.map((ach) => (
                  <Card key={ach.id} style={{ display: "grid", gap: 8 }}>
                    <CardTop>
                      <strong style={{ fontSize: 13 }}>{ach.title}</strong>
                      <div style={{ display: "flex", gap: 6 }}>
                        <Badge tone="cyan">{ach.category}</Badge>
                        {ach.newly_earned && <Badge tone="green">NEW</Badge>}
                      </div>
                    </CardTop>
                    <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                      {ach.description}
                    </p>
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                      Observed {ach.metric_name}: {ach.metric_value} (threshold {ach.threshold_value}) ·{" "}
                      Earned {ach.earned_date}
                    </div>
                    <small className="muted" style={{ fontSize: 11 }}>
                      Quality: {ach.data_quality} — {ach.coverage_note}
                    </small>
                  </Card>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
