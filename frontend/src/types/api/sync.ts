export type SyncJobStatus = "pending" | "running" | "succeeded" | "failed";

export const TERMINAL_SYNC_STATUSES: ReadonlySet<string> = new Set(["succeeded", "failed"]);

export interface SyncJob {
  id: string;
  developer_profile_id: string;
  provider: string;
  status: SyncJobStatus | string;
  idempotency_key: string | null;
  celery_task_id: string | null;
  window_start: string | null;
  window_end: string | null;
  started_at: string | null;
  completed_at: string | null;
  attempts: number;
  records_processed: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface SyncGitHubOptions {
  developer_slug?: string;
  start_date?: string;
  end_date?: string;
  include_contributions?: boolean;
  include_activity?: boolean;
  force?: boolean;
}

export interface SyncLeetCodeOptions {
  developer_slug?: string;
  limit?: number;
  include_profile?: boolean;
  include_submissions?: boolean;
  include_statistics?: boolean;
  force?: boolean;
}
