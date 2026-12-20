# LIFEOS API Contract (frozen for MVP — backend Task 1 & frontend Task 2 must both follow this)

Base URL: `http://localhost:8000` (frontend override `VITE_API_URL`). All JSON. Auth: `Authorization: Bearer <token>` except register/login/health.
Errors: `{ "detail": "..." }` with proper HTTP status. Dates: ISO-8601 UTC.

## Auth
- `POST /auth/register {email,password,name?}` → `201 {access_token, token_type:"bearer", user:{id,email,name}}`
- `POST /auth/login {email,password}` → same shape. Wrong creds → 401.
- `GET /auth/me` → `{id,email,name,total_xp,level}`

## Tasks
Task shape: `{id,title,description,priority:Low|Medium|High|Critical,status:backlog|todo|in_progress|review|completed|blocked|cancelled,deadline|null,start_date|null,estimated_minutes|null,actual_minutes,category|null,tags:[],recurrence|null,completed_at|null,created_at,subtasks:[{id,title,completed}]}`
- `GET /tasks?status=&q=` list (own only, newest deadline first-ish)
- `POST /tasks` create (accepts subtasks:[{title}])
- `PUT /tasks/{id}` full/partial update (incl. subtasks list replacement semantics: if `subtasks` present, upsert by id / create new)
- `DELETE /tasks/{id}` → 204
- `POST /tasks/{id}/complete` → awards XP **once** (idempotency key `task_complete:{id}`), sets status=completed, completed_at=now. Returns task + `{awarded_xp,total_xp,level}` merged as `xp_awarded`.
- `POST /tasks/{id}/uncomplete` → status back to `todo`, reverses XP once (key `task_uncomplete:{id}`), only if previously awarded.

## Focus sessions
`{id,task_id|null,mode:focus|short_break|long_focus|long_break|custom,duration_seconds,status:running|paused|completed|cancelled,started_at,ends_at,elapsed_seconds,paused_seconds,created_at}`
- `POST /focus-sessions {mode,duration_seconds,task_id?}` → creates running session, ends_at=now+duration.
- `POST /focus-sessions/{id}/pause` → status paused, freezes elapsed (store accumulated).
- `POST /focus-sessions/{id}/resume` → recompute ends_at = now + remaining.
- `POST /focus-sessions/{id}/complete` → completed, elapsed=duration (capped), adds actual_minutes to linked task, awards +10 XP once (key `focus:{id}`) when mode is focus-like and elapsed>=60s.
- `POST /focus-sessions/{id}/cancel`
- `GET /focus-sessions?active=true` → if active=true return latest running/paused (for refresh recovery); else list recent 50.
Elapsed MUST be computed from timestamps server-side.

## Accountability
Rule shape: `{id,task_id,rule_type:xp_deduction|reflection|recovery_task|focus_session|personal_challenge,xp_amount,grace_minutes,challenge_text|null,enabled}`
- `GET /accountability/rules`, `POST /accountability/rules`, `PUT /accountability/rules/{id}`, `DELETE /accountability/rules/{id}`
- `POST /accountability/evaluate` → evaluates ALL own overdue tasks now; returns `{triggered:[consequence...], checked_tasks:n}`. Idempotent per rule+task+deadline (unique key). Also auto-called inside `GET /dashboard` and `GET /analytics`.
Consequence shape: `{id,rule_id,task_id,rule_type,triggered_at,status:pending|acknowledged,message,xp_deducted}`
- `GET /accountability/consequences` recent first. For `recovery_task` type: also auto-create a recovery task titled `Recovery: <orig title>` due tomorrow, linked in message. For `reflection`: status pending until `POST /accountability/consequences/{id}/acknowledge {note?}`.
- `POST /accountability/consequences/{id}/acknowledge {note?}` → status acknowledged.

## Dashboard / Analytics
- `GET /dashboard` → `{date,total_xp,level,xp_to_next_level,level_progress,streak_days,productivity_score,today:{total,done},focus_minutes_today,active_focus_session|null,upcoming_deadlines:[task...max5],overdue:[task...],notifications_unread,weekly:[{date,completed,planned,focus_minutes} x7],achievements:[{key,name,description,unlocked,icon_name?}]}` (calls accountability evaluation first, best-effort).
- `GET /analytics` → `{weekly:[...x7],category:{done,total,by_category:{name:{done,total}}},focus_by_hour:{0..23:int},heatmap:[{date,count} x84],totals:{tasks_completed,focus_minutes,missed_deadlines,completion_rate}}`
- `GET /notifications?unread=true`, `POST /notifications/{id}/read`, `POST /notifications/read-all`
- `GET /export` → full own-data JSON dump.

## Goals & Habits
- Goals: `GET/POST/PUT/DELETE /goals {id,title,kind:daily|weekly|monthly|long_term,target,unit,progress}`; `POST /goals/{id}/progress {amount}` increments.
- Habits: `GET/POST/DELETE /habits {id,title,frequency}`; `POST /habits/{id}/log` (today log, idempotent per day); `GET /habits` includes `done_today,current_streak`.

## Achievements (derived, no table needed)
Keys: `first_task`(10XP total≥10 via ≥1 completion), `five_tasks`, `daily_goal`, `seven_streak`, `hundred_xp`, `focus_60`, `focus_600`, `no_miss_week`. Return in dashboard with unlocked flags. Awarding XP for achievements themselves: skip in MVP (badges are display-only) — note in code.

## Health
`GET /health` → `{status:"ok"}`. `GET /` → `{app:"LIFEOS",version:"0.1.0"}`.
CORS: allow `http://localhost:5173` and `http://127.0.0.1:5173`.
