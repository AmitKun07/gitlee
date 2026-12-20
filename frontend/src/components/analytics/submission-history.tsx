"use client";

import { useState } from "react";
import { useLeetCodeSubmissions } from "@/hooks/queries/leetcode-queries";
import { formatApiError } from "@/lib/api/errors";

interface SubmissionHistoryProps {
  username: string;
  startDate?: string;
  endDate?: string;
}

const PAGE_SIZE = 10;

export function SubmissionHistory({
  username,
  startDate,
  endDate,
}: SubmissionHistoryProps) {
  const [difficulty, setDifficulty] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [offset, setOffset] = useState<number>(0);

  const query = useLeetCodeSubmissions(username, {
    limit: PAGE_SIZE,
    offset,
    difficulty: difficulty || undefined,
    status: statusFilter || undefined,
    start_date: startDate,
    end_date: endDate,
  });

  const data = query.data;
  const total = data?.total_submissions ?? 0;
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < total;

  return (
    <article className="card" style={{ marginTop: 16 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-end",
          flexWrap: "wrap",
          gap: 12,
          marginBottom: 14,
        }}
      >
        <div>
          <h3>Submission history</h3>
          <p className="muted" style={{ fontSize: 12, margin: "4px 0 0" }}>
            Bounded recent submissions from LeetCode GraphQL (`recentSubmissionList`). Unknown
            difficulty values are preserved as reported by the backend.
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select
            aria-label="Filter submissions by difficulty"
            value={difficulty}
            onChange={(e) => {
              setDifficulty(e.target.value);
              setOffset(0);
            }}
            style={{ padding: "7px 10px" }}
          >
            <option value="">All difficulties</option>
            <option value="Easy">Easy</option>
            <option value="Medium">Medium</option>
            <option value="Hard">Hard</option>
            <option value="unknown">Unknown</option>
          </select>

          <select
            aria-label="Filter submissions by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            style={{ padding: "7px 10px" }}
          >
            <option value="">All statuses</option>
            <option value="Accepted">Accepted</option>
            <option value="Wrong Answer">Wrong Answer</option>
            <option value="Time Limit Exceeded">Time Limit Exceeded</option>
            <option value="Runtime Error">Runtime Error</option>
          </select>
        </div>
      </div>

      {query.error && (
        <div className="alert-banner alert-error" role="alert">
          Failed to load submissions: {formatApiError(query.error)}
        </div>
      )}

      {query.isLoading && !data ? (
        <div className="skeleton-block" style={{ height: 140 }} />
      ) : data && data.items.length > 0 ? (
        <>
          <div style={{ overflowX: "auto" }}>
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                fontSize: 13,
                textAlign: "left",
              }}
            >
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border)", color: "var(--text-muted)" }}>
                  <th style={{ padding: "8px 10px" }}>Problem</th>
                  <th style={{ padding: "8px 10px" }}>Status</th>
                  <th style={{ padding: "8px 10px" }}>Difficulty</th>
                  <th style={{ padding: "8px 10px" }}>Language</th>
                  <th style={{ padding: "8px 10px" }}>Submitted (UTC)</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((sub, idx) => (
                  <tr
                    key={sub.submission_id ?? `${sub.problem_title}-${sub.submitted_at}-${idx}`}
                    style={{ borderBottom: "1px solid var(--border)" }}
                  >
                    <td style={{ padding: "9px 10px", fontWeight: 500 }}>{sub.problem_title}</td>
                    <td style={{ padding: "9px 10px" }}>{sub.status}</td>
                    <td style={{ padding: "9px 10px" }}>{sub.difficulty}</td>
                    <td style={{ padding: "9px 10px", color: "var(--text-muted)" }}>
                      {sub.language ?? "—"}
                    </td>
                    <td style={{ padding: "9px 10px", color: "var(--text-muted)" }}>
                      {new Date(sub.submitted_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginTop: 12,
              fontSize: 12,
              color: "var(--text-muted)",
            }}
          >
            <span>
              Showing {offset + 1}–{Math.min(offset + data.items.length, total)} of {total}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="btn-secondary"
                disabled={!hasPrev}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn-secondary"
                disabled={!hasNext}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next
              </button>
            </div>
          </div>
        </>
      ) : (
        <div className="empty">No persisted submissions match the selected filters.</div>
      )}
    </article>
  );
}
