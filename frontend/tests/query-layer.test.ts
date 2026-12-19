import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import { MutationObserver, QueryObserver } from "@tanstack/react-query";
import { ApiError } from "@/lib/api/errors";
import {
  calculateRetryDelay,
  createQueryClient,
  invalidateGitHubQueries,
  invalidateLeetCodeQueries,
  queryKeys,
  shouldRetryQuery,
} from "@/lib/query";
import {
  invalidateForCompletedSyncJob,
  isTerminalSyncStatus,
  resolveSyncPollInterval,
} from "@/hooks/queries/sync-queries";
import { getActivityCalendar } from "@/services/activity";
import { linkGitHubAccount } from "@/services/profiles";
import type { SyncJob } from "@/types/api/sync";

const originalFetch = globalThis.fetch;
const originalEnvBase = process.env.NEXT_PUBLIC_API_BASE_URL;

afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalEnvBase === undefined) delete process.env.NEXT_PUBLIC_API_BASE_URL;
  else process.env.NEXT_PUBLIC_API_BASE_URL = originalEnvBase;
});

describe("Query key stability and QueryClient retry configuration", () => {
  it("produces normalized deterministic keys regardless of case or param property order", () => {
    const k1 = queryKeys.activity.calendar("Amit", {
      start_date: "2026-01-01",
      end_date: "2026-12-31",
    });
    const k2 = queryKeys.activity.calendar(" amit ", {
      end_date: "2026-12-31",
      start_date: "2026-01-01",
    });
    assert.deepEqual(k1, k2);
    assert.deepEqual(
      queryKeys.leetcode.submissions("Neal_Wu", { limit: 20, status: "Accepted", difficulty: undefined }),
      ["leetcode", "submissions", "neal_wu", { limit: 20, status: "Accepted" }],
    );
  });

  it("never retries permanent 4xx errors and retries transient 5xx/429 up to bound", () => {
    const notFound = new ApiError({
      status: 404,
      category: "not_found",
      message: "Missing",
      url: "/api/v1/profiles/x",
    });
    const validation = new ApiError({
      status: 422,
      category: "validation",
      message: "Invalid",
      url: "/api/v1/activity/amit/calendar",
    });
    const rateLimit = new ApiError({
      status: 429,
      category: "rate_limit",
      message: "Slow down",
      url: "/api/v1/github/octocat/profile",
      retryAfterSeconds: 4,
    });

    assert.equal(shouldRetryQuery(0, notFound), false);
    assert.equal(shouldRetryQuery(0, validation), false);
    assert.equal(shouldRetryQuery(0, rateLimit), true);
    assert.equal(shouldRetryQuery(2, rateLimit), false);
    assert.equal(calculateRetryDelay(0, rateLimit), 4000);
  });
});

describe("TanStack QueryObserver, cancellation, and targeted invalidation", () => {
  it("supports enabled=false, AbortSignal forwarding, and targeted invalidation without clearing unrelated caches", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://mock.gitlee.local";
    let fetchCount = 0;
    let receivedSignalAborted = false;

    globalThis.fetch = async (_, init) => {
      fetchCount += 1;
      if (fetchCount === 1) {
        return new Promise<Response>((_, reject) => {
          init?.signal?.addEventListener("abort", () => {
            receivedSignalAborted = true;
            reject(new DOMException("Aborted", "AbortError"));
          });
        });
      }
      return new Response(JSON.stringify({ developer: { slug: "amit", display_name: "Amit", timezone: "UTC" }, range: { start_date: null, end_date: null }, summary: { github_total: 1, leetcode_total: 0, total_activity: 1, active_days: 1, github_only_days: 1, leetcode_only_days: 0, both_days: 0, average_per_active_day: 1, most_active_date: "2026-12-19", most_active_count: 1 }, days: [], coverage: { github: { connected: true, synced: true, last_synced_at: null, coverage_start: null, coverage_end: null, history_complete: true, limitation: null }, leetcode: { connected: false, synced: false, last_synced_at: null, coverage_start: null, coverage_end: null, history_complete: false, limitation: null } } }), {
        status: 200,
      });
    };

    const queryClient = createQueryClient();

    // Disabled query never executes
    const disabledObserver = new QueryObserver(queryClient, {
      queryKey: queryKeys.profiles.detail(""),
      queryFn: ({ signal }) => getActivityCalendar("", undefined, { signal }),
      enabled: false,
    });
    assert.equal(disabledObserver.getCurrentResult().fetchStatus, "idle");
    assert.equal(fetchCount, 0);

    // Enabled query cancels cleanly via AbortSignal when cancelled on queryClient
    const pendingFetch = queryClient.fetchQuery({
      queryKey: queryKeys.activity.calendar("amit"),
      queryFn: ({ signal }) => getActivityCalendar("amit", undefined, { signal }),
    });
    await new Promise((resolve) => setTimeout(resolve, 10));
    await queryClient.cancelQueries({ queryKey: queryKeys.activity.calendar("amit") });
    await assert.rejects(() => pendingFetch);
    assert.equal(receivedSignalAborted, true);

    // Populate GitHub, LeetCode, Activity, and unrelated Sync caches
    queryClient.setQueryData(queryKeys.github.profile("octocat"), { username: "octocat" });
    queryClient.setQueryData(queryKeys.leetcode.profile("neal_wu"), { username: "neal_wu" });
    queryClient.setQueryData(queryKeys.activity.calendar("amit"), { developer: { slug: "amit" } });
    queryClient.setQueryData(queryKeys.sync.job("job-999"), { id: "job-999", status: "succeeded" });

    await invalidateGitHubQueries(queryClient, "octocat", "amit");
    assert.equal(queryClient.getQueryState(queryKeys.github.profile("octocat"))?.isInvalidated, true);
    assert.equal(
      queryClient.getQueryState(queryKeys.activity.calendar("amit"))?.isInvalidated,
      true,
    );
    // Unrelated LeetCode and Sync caches remain valid
    assert.equal(
      queryClient.getQueryState(queryKeys.leetcode.profile("neal_wu"))?.isInvalidated,
      false,
    );
    assert.equal(queryClient.getQueryState(queryKeys.sync.job("job-999"))?.isInvalidated, false);

    queryClient.clear();
  });

  it("handles mutation success and invalidates affected caches", async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://mock.gitlee.local";
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          id: "dev-1",
          slug: "amit",
          display_name: "Amit",
          timezone: "UTC",
          avatar_url: null,
          bio: null,
          github_connected: true,
          leetcode_connected: false,
          github_profile: {
            id: "gh-1",
            username: "amit-gh",
            display_name: "Amit",
            avatar_url: null,
            bio: null,
            profile_url: "https://github.com/amit-gh",
            public_repos: 10,
            followers: 2,
            following: 1,
            last_synced_at: null,
          },
          leetcode_profile: null,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-19T00:00:00Z",
        }),
        { status: 200 },
      );

    const queryClient = createQueryClient();
    queryClient.setQueryData(queryKeys.activity.calendar("amit"), { developer: { slug: "amit" } });

    const observer = new MutationObserver(queryClient, {
      mutationFn: ({ slug, username }: { slug: string; username: string }) =>
        linkGitHubAccount(slug, username),
      onSuccess: async (updated) => {
        queryClient.setQueryData(queryKeys.profiles.detail(updated.slug), updated);
        await invalidateGitHubQueries(
          queryClient,
          updated.github_profile?.username ?? "",
          updated.slug,
        );
      },
    });

    const result = await observer.mutate({ slug: "amit", username: "amit-gh" });
    assert.equal(result.github_connected, true);
    assert.equal(
      queryClient.getQueryState(queryKeys.activity.calendar("amit"))?.isInvalidated,
      true,
    );
    queryClient.clear();
  });
});

describe("Sync job polling termination and invalidation", () => {
  it("stops polling on terminal states or non-retryable errors and invalidates provider queries", async () => {
    const baseJob: SyncJob = {
      id: "job-1",
      developer_profile_id: "dev-1",
      provider: "leetcode",
      status: "pending",
      idempotency_key: null,
      celery_task_id: "task-1",
      window_start: null,
      window_end: null,
      started_at: null,
      completed_at: null,
      attempts: 0,
      records_processed: 0,
      error_message: null,
      created_at: "2026-12-19T00:00:00Z",
      updated_at: "2026-12-19T00:00:00Z",
    };

    assert.equal(isTerminalSyncStatus("pending"), false);
    assert.equal(isTerminalSyncStatus("running"), false);
    assert.equal(isTerminalSyncStatus("succeeded"), true);
    assert.equal(isTerminalSyncStatus("failed"), true);

    assert.equal(resolveSyncPollInterval(baseJob, null, 2000), 2000);
    assert.equal(resolveSyncPollInterval({ ...baseJob, status: "running" }, null, 2000), 2000);
    assert.equal(resolveSyncPollInterval({ ...baseJob, status: "succeeded" }, null, 2000), false);
    assert.equal(resolveSyncPollInterval({ ...baseJob, status: "failed" }, null, 2000), false);

    const missingErr = new ApiError({
      status: 404,
      category: "not_found",
      message: "Sync job not found",
      url: "/api/v1/sync/job-1",
    });
    assert.equal(resolveSyncPollInterval(undefined, missingErr, 2000), false);

    const transientErr = new ApiError({
      status: 503,
      category: "unavailable",
      message: "Temp error",
      url: "/api/v1/sync/job-1",
    });
    assert.equal(resolveSyncPollInterval(undefined, transientErr, 2000), 2000);

    const queryClient = createQueryClient();
    queryClient.setQueryData(queryKeys.leetcode.statistics("neal_wu"), { total_solved: 10 });
    queryClient.setQueryData(queryKeys.activity.streaks("amit"), { streaks: {} });
    queryClient.setQueryData(queryKeys.github.profile("octocat"), { username: "octocat" });

    await invalidateForCompletedSyncJob(
      queryClient,
      { ...baseJob, status: "succeeded" },
      { developerSlug: "amit", leetcodeUsername: "neal_wu" },
    );
    assert.equal(
      queryClient.getQueryState(queryKeys.leetcode.statistics("neal_wu"))?.isInvalidated,
      true,
    );
    assert.equal(queryClient.getQueryState(queryKeys.activity.streaks("amit"))?.isInvalidated, true);
    assert.equal(
      queryClient.getQueryState(queryKeys.github.profile("octocat"))?.isInvalidated,
      false,
    );

    // Direct helper sanity check
    await invalidateLeetCodeQueries(queryClient, "neal_wu", "amit");
    queryClient.clear();
  });
});
