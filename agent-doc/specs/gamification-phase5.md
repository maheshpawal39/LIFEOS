# Phase 5 Spec — Gamification Engine v2 (FROZEN contract for Task 3 backend + Task 4 frontend)

Goal: real "game" feel on top of existing XP/level/streak (already live). Daily challenges, weekly missions, claimable achievements (XP rewards + streak freeze), cosmetic reward unlocks, personal records, level-up celebration. All awards idempotent via `xp_transactions.idempotency_key`. No new XP source may double-award.

## Backend endpoints (new, all auth-required, own-user only)

### Daily challenges — deterministic per (user, date), 3 picked by hashing user_id+date over templates
Templates (key, title, metric, target, xp):
- `tasks_3` Complete 3 tasks today — metric `tasks_completed_today`, target 3, 50 XP
- `focus_25` Focus for 25 minutes today — `focus_minutes_today` >=25, 50 XP
- `high_1` Complete 1 High/Critical task today — `high_completed_today` >=1, 40 XP
- `habit_1` Log any habit today — `habits_logged_today` >=1, 20 XP
- `on_time_1` Complete 1 task before its deadline today — `on_time_today` >=1, 40 XP
- `no_overdue` Finish the day with zero overdue tasks — `overdue_now` == 0 AND `tasks_planned_today` >=1, 30 XP
`GET /gamification/challenges` → `{date, challenges:[{key,title,metric,target,progress,completed,claimed,xp_reward}]}` (today, UTC date of server `now`; progress computed live from tasks/focus_sessions/habit_logs).
`POST /gamification/challenges/{key}/claim` → if not completed → 400 {detail}; if already claimed → 200 {already_claimed:true, awarded_xp:0,...}; else award once, key `challenge:{user_id}:{date}:{key}`, return `{awarded_xp,total_xp,level,leveled_up}` (leveled_up: level after > level before).

### Weekly missions (Mon–Sun week, server time)
Templates: `week_tasks_15` (15 tasks, 300 XP) · `week_focus_300` (300 focus min, 250 XP) · `week_active_5` (productive on 5 distinct days, 200 XP) · `week_high_5` (5 High/Critical completions, 200 XP) · `week_discipline` (0 consequences this week AND >=5 tasks completed, 200 XP).
`GET /gamification/missions` → `{week_start, week_end, missions:[{key,title,target,progress,completed,claimed,xp_reward}]}`.
`POST /gamification/missions/{key}/claim` → same semantics, key `mission:{user_id}:{week_start_iso}:{key}`.

### Achievements v2 — claimable XP rewards
Existing derived keys + keys below. Each definition: `{key,name,description,xp_reward,icon}`.
`GET /achievements` → `[{key,name,description,xp_reward,icon,unlocked,claimed}]` (unlocked=derived condition true; claimed=XP tx exists key `achievement:{user_id}:{key}`).
`POST /achievements/{key}/claim` → 400 if not unlocked; 200 already_claimed if claimed; else award xp_reward once. Claiming `seven_streak` also grants +1 streak freeze (source `achievement:seven_streak`, once — guard by same tx existence).
Definitions: first_task 10 (≥1 completion) · five_tasks 50 (≥5) · thirty_tasks 150 (≥30) · hundred_xp 100 (total_xp≥100) · daily_goal 100 (≥100 XP earned any single day) · seven_streak 200 (current/best streak ≥7) · focus_60 50 (≥60 focus min total) · focus_600 150 (≥600) · focus_1500 400 (≥1500) · no_miss_week 100 (≥1 completion last 7d AND 0 consequences last 7d) · level_5 200 (level≥5) · perfect_day 150 (some past day: planned≥3 and all planned completed that day).
Dashboard `achievements` field: keep existing shape for backward compat, add `xp_reward`+`claimed` to each item.

### Personal records + streak history
`GET /gamification/records` → `{current_streak,best_streak,total_xp,level,total_tasks_completed,total_focus_minutes,best_day:{date,tasks_completed}|null,max_focus_day:{date,minutes}|null,perfect_days:int,last_30_days:[{date,productive}]}` — productive = ≥1 completion that day OR streak-freeze applied that date. Best streak must consider freeze-covered days.

### Streak freezes
Table `streak_freezes`: id, user_id, source, earned_at, used_for_date (nullable).
`GET /gamification/streak-freezes` → `{available:int, freezes:[{id,source,earned_at,used_for_date}]}`.
`POST /gamification/streak-freezes/apply {date:"YYYY-MM-DD"}` → validates: date is past, not today, no completion that day, not already frozen, available>0 → consume oldest unused freeze, set used_for_date. Errors 400 with detail. Streak computation (dashboard + records) treats freeze-covered dates as productive.
Earn rule MVP: only via seven_streak achievement claim (above). Document in code.

### Cosmetic rewards (unlock by level, own forever once unlocked/claimed)
Catalog (key,title,unlock_level,icon): `title_beginner` L1 · `title_scholar` L3 · `title_focused` L5 · `title_discipline_machine` L8 · `title_lifeos_legend` L12 · `frame_bronze` L2 · `frame_violet` L6 · `frame_gold` L10.
`GET /gamification/rewards` → `{rewards:[{key,title,kind:title|frame,unlock_level,unlocked,owned}]}` where unlocked = level≥unlock_level, owned = claimed/equipped-owned row (claiming is free, just records ownership).
`POST /gamification/rewards/{key}/claim` → 400 if locked; idempotent owned=true. No XP cost/award.
Table `user_rewards`: id, user_id, reward_key, UNIQUE(user_id,reward_key), claimed_at.

### Level-up signal
Every XP-awarding response that returns `{total_xp,level}` also returns `leveled_up:bool` (level strictly greater than before this tx). Achievement/challenge/mission claims included. Task complete/uncomplete keep existing fields + add `leveled_up`.

## Frontend (Task 4)
- Achievements page becomes **Game Hub** (nav label "Challenges & Rewards" keep route key achievements): Level hero (ring, XP bar, XP-to-next, title from rewards owned/equipped), **Daily Challenges** cards (progress bar, Claim button enabled only when completed & unclaimed; claimed shows ✓ +XP), **Weekly Missions** same pattern, **Achievements** grid with xp_reward + Claim button when unlocked&unclaimed, **Rewards** (titles/frames: locked shows required level, unlocked→Claim/Owned, Equip button for titles → localStorage `lifeos-title`, shown in sidebar/topbar), **Personal Records** cards (best streak, best day, total focus, perfect days), **Streak Freeze** card (available count, Apply-for-yesterday button when yesterday missed & available>0).
- Dashboard additions: Challenges mini-card (today's 3, compact progress, claim inline), streak-freeze count chip near streak, **Quick Add input** (title + Enter/button creates task priority Medium status todo due today, then refreshes list — fewer clicks).
- Level-up celebration: component `LevelUpModal` — when any XP-awarding response has `leveled_up:true` (task complete, focus complete, claims), show animated modal (level number, ring burst CSS, button "Awesome") and store `lifeos-level`. Respect reduced-motion.
- All claim/apply actions: loading-disabled button, success toast `+N XP`, refresh dashboard data (bumpRefresh pattern already in app), errors toast detail.
- No new npm deps. Hand-rolled progress bars/rings reuse components/charts.

## Tests required (backend)
Daily challenge progress+claim-once (complete template deterministically: in test, complete 3 tasks today then claim tasks_3 once, second claim awarded 0); claim incomplete → 400; mission claim once per week; achievement claim once + locked claim 400; seven_streak claim grants freeze (available 1; second claim no extra); freeze apply covers missed day → streak not broken (construct: completions 3 days ago..today pattern, missed yesterday, apply freeze for yesterday → dashboard streak ≥3); freeze apply invalid cases 400 (today, already productive, none available); rewards claim locked 400 (level1 claiming L8) / unlocked idempotent; records fields present; leveled_up true when crossing level threshold via claims/completions (craft XP near boundary via many completions or direct tx in fixture — test helper may insert xp_transactions directly with unique keys).
Keep all 11 existing tests passing; dashboard shape backward compatible (+fields only).
