# LIFEOS Database (SQLAlchemy, SQLite default `sqlite:///./lifeos.db`, Postgres via DATABASE_URL)

- users: id, email unique, name, password_hash, created_at
- tasks: id, user_id FK, title, description, priority, status, start_date, deadline, estimated_minutes, actual_minutes, category_id FK nullable, tags(JSON), recurrence, completed_at, created_at, updated_at
- categories: id, user_id, name, color
- subtasks: id, task_id FK cascade, title, completed, position
- focus_sessions: id, user_id, task_id nullable, mode, duration_seconds, status, started_at, ends_at, accumulated_seconds (pause handling), paused_at, ended_at
- goals: id, user_id, title, kind, target, unit, progress, deadline
- habits: id, user_id, title, frequency
- habit_logs: id, habit_id FK, completed_at — unique(habit_id, date(completed_at)) enforced in code
- accountability_rules: id, user_id, task_id FK, rule_type, xp_amount, grace_minutes, challenge_text, enabled
- consequence_logs: id, rule_id FK, task_id, user_id, rule_type, triggered_at, status, message, xp_deducted, idempotency_key UNIQUE
- xp_transactions: id, user_id, amount, reason, idempotency_key UNIQUE, created_at
- notifications: id, user_id, message, kind, read_at, created_at

Rule: user_id present on every user-owned table; every query filters by it.
