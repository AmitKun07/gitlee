# Gitlee Database Schema

## Engine & Driver

- **Database**: PostgreSQL 17 (`postgres:17-alpine` in Docker Compose)
- **Driver**: `asyncpg` via SQLAlchemy 2.0 async (`postgresql+asyncpg://...`)
- **Migrations**: Alembic async migration runner (`backend/alembic/env.py`)

## Naming Conventions

Configured on `Base.metadata` in `backend/app/db/base.py`:
- Primary keys: `pk_<table_name>`
- Unique constraints: `uq_<table_name>_<column_name>`
- Foreign keys: `fk_<table_name>_<column_name>_<referred_table_name>`
- Indexes: `ix_<column_label>`
- Check constraints: `ck_<table_name>_<constraint_name>`

## Tables (Migrations `0001_initial_foundation` through `0005_unified_profile_linking`)

### `developer_profiles`

Unified developer identity aggregating connected platform accounts.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `UUID` | `PRIMARY KEY` | Profile UUID identifier |
| `slug` | `VARCHAR(100)` | `NOT NULL`, `UNIQUE`, indexed | URL-safe unique profile slug |
| `display_name` | `VARCHAR(150)` | `NOT NULL` | Display name for the profile |
| `timezone` | `VARCHAR(64)` | `NOT NULL`, `DEFAULT 'UTC'` | IANA timezone for local daily aggregation |
| `avatar_url` | `VARCHAR(512)` | `NULL` | Profile avatar URL |
| `bio` | `TEXT` | `NULL` | Developer biography |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL`, `DEFAULT now()` | UTC creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL`, `DEFAULT now()` | UTC last-update timestamp |

### `github_profiles`

- `id` (`UUID`, PK), `developer_profile_id` (`UUID`, FK -> `developer_profiles.id` `ON DELETE SET NULL`, `NULL`, `UNIQUE`)
- `username` (`VARCHAR(100)`, `UNIQUE`, case-insensitive unique index `uq_github_profiles_username_lower`), `provider_user_id`, `display_name`, `avatar_url`, `bio` (`TEXT`, migration `0003`), `profile_url`
- `public_repos`, `followers`, `following`, `last_synced_at` (`TIMESTAMPTZ`), `created_at`, `updated_at`
- Nullable `developer_profile_id` (migration `0005`) allows unlinking without deleting historical `github_activities` or `github_events`, while PostgreSQL `UNIQUE` enforces 1-to-1 ownership for all linked rows.

### `github_events` (Migration `0003_github_live_integration`)

- `id` (`UUID`, PK), `github_profile_id` (`UUID`, FK -> `github_profiles.id` `ON DELETE CASCADE`)
- `provider_event_id` (`VARCHAR(100)`), `event_type` (`VARCHAR(64)`), `repo_name` (`VARCHAR(255)`), `occurred_at` (`TIMESTAMPTZ`), `branch` (`VARCHAR(255)`, nullable), `commit_count` (`INTEGER`), `commits_json` (`JSON`, nullable)
- `UNIQUE (github_profile_id, provider_event_id)` for duplicate prevention across re-syncs
- `INDEX ix_github_events_profile_occurred_at (github_profile_id, occurred_at)`

### `leetcode_profiles`

- `id` (`UUID`, PK), `developer_profile_id` (`UUID`, FK -> `developer_profiles.id` `ON DELETE SET NULL`, `NULL`, `UNIQUE`)
- `username` (`VARCHAR(100)`, `UNIQUE`, case-insensitive unique index `uq_leetcode_profiles_username_lower`), `display_name`, `avatar_url`, `bio` (`TEXT`, migration `0004`), `country` (`VARCHAR(100)`, migration `0004`), `github_url` (`VARCHAR(512)`, migration `0004`), `profile_url`
- `ranking`, `total_solved`, `easy_solved`, `medium_solved`, `hard_solved`, `accepted_submissions` (migration `0004`), `total_submissions` (migration `0004`), `acceptance_rate` (`FLOAT`, migration `0004`), `last_synced_at` (`TIMESTAMPTZ`), `created_at`, `updated_at`
- Nullable `developer_profile_id` (migration `0005`) allows unlinking without deleting historical `leetcode_submissions`, while PostgreSQL `UNIQUE` enforces 1-to-1 ownership for all linked rows.

### `github_activities`

- `id` (`UUID`, PK), `github_profile_id` (`UUID`, FK -> `github_profiles.id` `ON DELETE CASCADE`)
- `activity_date` (`DATE`), `contribution_count` (`INTEGER`), `contribution_type` (`VARCHAR(50)`, default `'total'`)
- `UNIQUE (github_profile_id, activity_date, contribution_type)` for idempotent upserts
- `INDEX ix_github_activities_profile_date (github_profile_id, activity_date)`

### `leetcode_submissions`

- `id` (`UUID`, PK), `leetcode_profile_id` (`UUID`, FK -> `leetcode_profiles.id` `ON DELETE CASCADE`)
- `provider_submission_id` (`VARCHAR(100)`, nullable), `dedup_key` (`VARCHAR(255)`, not null)
- `problem_title`, `problem_slug`, `difficulty`, `status`, `language`, `submitted_at` (`TIMESTAMPTZ`)
- `UNIQUE (leetcode_profile_id, dedup_key)` to prevent duplicate historical records
- `INDEX ix_leetcode_submissions_profile_submitted_at (leetcode_profile_id, submitted_at)`

### `daily_activities`

- `id` (`UUID`, PK), `developer_profile_id` (`UUID`, FK -> `developer_profiles.id` `ON DELETE CASCADE`)
- `activity_date` (`DATE`), `timezone` (`VARCHAR(64)`), `github_count`, `leetcode_count`, `total_activity`, `activity_type` (`none | github | leetcode | both`)
- `UNIQUE (developer_profile_id, activity_date)`
- `INDEX ix_daily_activities_profile_date (developer_profile_id, activity_date)`
- **Phase 1C.2 Note**: No schema migration was needed beyond `0005_unified_profile_linking`; intensity (`0..4`) and provider coverage metadata are derived deterministically at service response time from `daily_activities`, `github_activities`, `leetcode_submissions`, and `last_synced_at` timestamps. Stale rows caused by provider unlinking or timezone changes are pruned idempotently within the recalculated date window.

### `sync_jobs`

- `id` (`UUID`, PK), `developer_profile_id` (`UUID`, FK -> `developer_profiles.id` `ON DELETE CASCADE`)
- `provider` (`VARCHAR(32)`), `status` (`VARCHAR(32)`), `idempotency_key` (`VARCHAR(128)`, `UNIQUE`, indexed), `celery_task_id` (indexed)
- `window_start`, `window_end`, `started_at`, `completed_at` (`TIMESTAMPTZ`), `attempts`, `records_processed`, `error_message`
- `INDEX ix_sync_jobs_profile_provider_status (developer_profile_id, provider, status)`

## Managing Migrations on Windows

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic downgrade -1
.\.venv\Scripts\python.exe -m alembic upgrade head
```
