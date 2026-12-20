# Phase 6+7 Spec — Low-Time UX + Notifications Engine + Coach (FROZEN contract Task 6 backend / Task 7 frontend)

## GOVERNING PRINCIPLE (always remember — Mahesh, 20-12)
**User will NOT spend much time in this app.** Every feature must pass the time budget:
- App open → full status understood in **< 5 seconds** (score, streak, next task, claimable rewards — no clicking to discover).
- Add a task: **< 5 seconds, max 2 actions** (Quick Add anywhere: floating +, `Ctrl/Cmd+K`, or `N`).
- Complete a task: **1 click**, from anywhere (dashboard, tasks, next-task card).
- Claim a reward: **1 click**.
- No core-loop feature may need > 3 clicks. If a detail needs more, it is optional depth, never required path.
- Coach works FOR the user: suggestions are one-tap actions (Start Focus / Complete / Claim), not paragraphs to read.

## Backend (Task 6)

### Notification settings — new table `user_settings` (create_all-safe, no ALTER on users)
Defaults: quiet_start "23:00", quiet_end "07:00", notify_deadline_reminders=true, notify_challenge_ready=true, notify_streak_risk=true, notify_mission_ready=true, last_seen_level=1 (column, internal-ish but returned ok).
`GET /settings/notifications` → settings shape (creates defaults row on first call). `PUT /settings/notifications` partial update, accepts HH:MM validated (400 otherwise) → returns shape.
Quiet rule (UTC times): start<=end → quiet when start<=t<end; start>end → t>=start OR t<end; start==end → never quiet.

### Notifications.dedupe_key — startup migration
Add column `dedupe_key TEXT NULL` to notifications if missing (sqlite: PRAGMA table_info + ALTER TABLE; other DBs: try/except). All evaluate-generated notifications set unique dedupe_key per user scope (prefix user_id in key value itself, e.g. `user:{id}:challenge_ready:{date}:{key}`), insert skipped if exists. Return dedupe_key in notification JSON (extra field harmless).

### `POST /notifications/evaluate` (also best-effort inside GET /dashboard)
Generates (each respects its pref flag; ALL suppressed during quiet hours):
- challenge_ready: picked challenge completed && !claimed → kind `challenge_ready`, msg includes title+XP, dedupe `challenge_ready:{date}:{key}`, pref notify_challenge_ready.
- mission_ready: weekly mission completed && !claimed → kind `mission_ready`, dedupe `mission_ready:{week_start}:{key}`, pref notify_mission_ready.
- streak_risk: current_streak>=2 (existing streak helper) && completions today==0 && UTC hour>=17 → kind `streak_risk`, dedupe `streak_risk:{date}`, pref notify_streak_risk.
- deadline_soon: task not completed/cancelled, deadline within (now, now+2h] → kind `deadline_soon`, dedupe `deadline_soon:{task_id}:{deadline_iso}`, pref notify_deadline_reminders.
- level_up: if user.level > last_seen_level: if last_seen_level>=1 create kind `level_up` dedupe `level_up:{level}` (no pref flag; still quiet-suppressed), then set last_seen_level=user.level (baseline init: last_seen_level defaults 1 so first dashboard at L1 no notif; rising to L2 notifies).
Return `{created:int, notifications:[...created...]}`. Idempotent: second call same state creates 0.
Accountability consequence notifications unchanged (created by accountability engine regardless of quiet/prefs — documented exception).

### Dashboard additions (backward compatible +fields)
`claimable_count:int` (picked challenges ready-unclaimed + missions ready-unclaimed + achievements unlocked-unclaimed), `streak_at_risk:bool` (streak>=2 && today completions==0), `next_task:{task:<Task shape>|null, reason:string}`.
Next-task order: 1 in_progress (earliest deadline) 2 overdue earliest deadline 3 due today UTC High/Critical→earliest 4 any due today earliest 5 High/Critical backlog/todo earliest deadline 6 any backlog/todo earliest deadline. Statuses considered: backlog|todo|in_progress only. Reasons: "In progress", "Overdue", "Due today", "High priority", "Next up".

### Coach — `GET /coach/insights`
Response: `{insights:[{id,kind,title,detail,severity:warning|good|info,action:{label,kind,task_id,challenge_key,mission_key,achievement_key}}], summary:string|null, generated_by:"rules"|"llm", next_task:{task,reason}}`
Rules (max 5, priority order): streak_risk (warning, action complete_task on next_task) · overdue (warning; action create_recovery_task on oldest overdue if >=3 else start_focus next_task) · claimable (good, action claim_challenge first ready else open_achievements) · focus_suggestion (info; focus_today<25 && pending High/Critical>=1, action start_focus on that task/next_task) · trend (this 7d completions vs prior 7d by completed_at; good if delta>=0 & both>0, warning if delta<0, action none→kind "none") · best_hour (info; total focus last30d>=120min, peak hour from analytics buckets, action open_tasks) · estimate_accuracy (n>=3 completed tasks w/ estimated>=10 & actual>0; avg actual/estimated >1.5 warning "under-estimate", 0.8–1.2 good, action open_tasks).
LLM (optional): if env `LIFEOS_AI_API_KEY` set → POST `{LIFEOS_AI_BASE_URL|https://api.openai.com/v1}/chat/completions` model `LIFEOS_AI_MODEL|gpt-4o-mini`, prompt = compact stats JSON + rule insight titles, ask ONE short Hinglish-friendly English sentence summary; timeout 5s, ANY failure → rules only (generated_by "rules", summary null). Success → summary=text, generated_by "llm". Tests run without key (never call network in tests).

### Analytics additions (Phase 6 polish, old fields kept)
`week_over_week:{this_completed,last_completed,delta_pct}` (7d windows by completed_at; delta_pct null if last==0), `best_hour:{hour,minutes}|null` (last30d focus by started_at hour; null if total<60), `estimate_accuracy_pct:int|null` (avg over completed tasks estimated>=10&actual>0; null if n<3), `completed_today:int`.

## Frontend (Task 7)
- **Settings**: notifications section wired to backend (toggles for 4 prefs + quiet start/end time inputs, Save → PUT, toast). Remove/replace local-only quiet-hours inputs (keep theme/accent/default-focus local section untouched).
- **Dashboard low-time**: 
  - Next Best Task card (from dashboard.next_task): title, reason chip, priority/deadline; buttons: `▶ Focus` (POST focus-session 25m linked → switch to Focus view), `✓ Complete` (1-click complete, toast XP). Null → "Sab clear hai" state.
  - Streak-at-risk banner (dashboard.streak_at_risk): flame, one-line text, button "Complete next task" same handler. Shows only then.
  - Claimable chip/card when claimable_count>0: "N rewards ready" → opens Game Hub (1 click). Also badge count on sidebar Challenges nav item.
  - Coach card: fetch GET /coach/insights (best-effort), show top 2 insights (icon by severity, title+detail 1 line) each with its action button wired: start_focus (create session+goto focus), complete_task, claim_challenge (goto hub), claim_mission/claim_achievement/open_achievements (goto hub), create_recovery_task (POST /tasks {title:`Recovery: <src title>`, deadline tomorrow, status todo} toast), open_tasks/open_accountability (switch view), none (no button). If summary present show it as coach quote line.
- **Global Quick Add**: floating + button (all authed pages), modal with autofocus title input (Enter=create Medium/todo/due today-EOD, Esc close, optional "More options" → opens full TaskFormModal prefilled title). Shortcuts: `Ctrl/Cmd+K` toggle quick add; `n` (not typing) opens quick add (extend existing Dashboard-only N globally in App); `?` opens shortcuts help modal (lists N, Ctrl+K, Esc). Must not fire while typing in input/textarea/select (existing guard pattern).
- **Tasks page low-click**: each card gets quick action row: ✓ Complete (when not completed), ▶ Focus (start 25m linked session, toast+goto focus), Edit (existing modal), Delete (existing confirm). Keep drag/kaban/search as-is.
- **Analytics page**: insight strip on top (3 cards: week-over-week delta with arrow, best hour, estimate accuracy) from new fields (hide card if null → show "—" muted, don't break), below: coach insights list (top 3, same action wiring, reuse a shared CoachCard component in components/).
- Shared `src/components/CoachCard.tsx` used by Dashboard + Analytics. No new deps.

## Tests (backend, new test_phase67.py; existing 28 must stay green)
Settings defaults+PUT persist+invalid time 400; quiet-hours suppresses evaluate creations (set quiet covering now-UTC) and non-quiet creates challenge_ready once (complete a picked challenge first — discover picked via GET, complete its metric minimally: choose tasks_3 by completing 3 tasks IF picked else focus_25 path... simpler: iterate picked, complete tasks x3 + focus session → claimable exists; assert notification created with dedupe, second evaluate created==0 for that key); pref off (notify_challenge_ready=false) suppresses; streak_risk created when seeded streak>=2 & hour>=17 — hour is real UTC now... to avoid time-of-day flakiness, test streak_risk via direct helper? Accept: only assert NOT created before 17:00 UTC OR created-with-dedupe semantics if >=17 (branch by current hour in test). level_up notif: dashboard baseline → seed XP crossing to L2 via direct tx insert → dashboard again → level_up notification exists once. Coach: seeded overdue>=3 → warning insight kind overdue + next_task is overdue one w/ reason Overdue; claimable insight when challenge ready; insights <=5, generated_by rules without env key. Analytics new fields present/types.
