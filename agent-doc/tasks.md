# LIFEOS MVP — Task Graph (Chief-of-Staff)

Context: read `agent-doc/PRD.md`, `agent-doc/api.md`, `agent-doc/database.md` before any task. Locked: dual theme (Professional default + Futuristic Dark toggle), first screen = Dashboard, accountability = user-configured only.

## Checkpoint 0: Setup
- [x] agent-doc created, git repo + `agent-dev` branch, ledger created

### Task 1: Backend API (FastAPI) — `backend/` ✅ DONE (11 tests, chief-verified)
Blocked by: None
- Title: Auth, Tasks+XP idempotent, Focus sessions (timestamp-based), Accountability Engine, Dashboard/Analytics, Goals/Habits, Notifications, Export
- Acceptance: PRD §13 backend items; pytest green (auth, task CRUD + complete-twice-no-double-XP, accountability overdue-once incl. grace + cancelled-exempt, timer pause/resume elapsed, user isolation)
- Verification: `cd backend && python -m pytest -q` and server boots `uvicorn app.main:app --port 8000`

### Task 2: Frontend (React+TS+Vite+Tailwind) — `frontend/` ✅ DONE (build green, chief-verified)
Blocked by: None (contract frozen in api.md)
- Title: Auth screen, Dashboard (live clock, circular timer ring, score/XP/streak, today tasks, deadlines, weekly chart), Tasks board, Focus page, Calendar month, Goals/Habits, Accountability page, Analytics, Achievements, Settings (dual theme)
- Acceptance: builds clean; timer derived from server ends_at (survives refresh); theme toggle persists; responsive; keyboard N = new task
- Verification: `cd frontend && npm install && npm run build`

## Checkpoint 1: Integration
- [x] Backend tests pass on `agent-dev` (11 passed, chief re-run)
- [x] Frontend build passes on `agent-dev` (chief re-run, green)
- [x] End-to-end smoke: register → create task w/ past deadline + rule → evaluate triggers consequence once (2nd evaluate no-op, −25 XP) → complete twice XP once (+30) → timer start/pause/resume + active-session recovery → dashboard consistent (13/13, real HTTP on temp DB)

## Phase 5 — Gamification Engine v2 (spec: agent-doc/specs/gamification-phase5.md)

### Task 3: Backend gamification v2 — `backend/`
Blocked by: None (spec frozen; existing XP/dashboard must stay backward compatible)
- Daily challenges (deterministic 3/day, live progress, claim once), weekly missions (claim once/week), claimable achievements (+XP, seven_streak grants streak freeze), streak freezes apply + streak calc treats frozen days productive, cosmetic rewards catalog/claim, personal records + 30-day history, `leveled_up` on all XP-awarding responses
- Verification: `cd backend && .venv\Scripts\python -m pytest -q` all green incl. new tests listed in spec; boot check on port **8011** (8000 par live dev server chal raha hai — usey disturb mat karna)

### Task 4: Frontend Game Hub — `frontend/`
Blocked by: None (spec frozen)
- Achievements page → Challenges & Rewards hub (daily challenges, weekly missions, achievement claims, rewards equip title, personal records, streak-freeze apply), Dashboard: challenges mini-card + freeze chip + Quick Add input (Enter = create), LevelUpModal on `leveled_up:true` from any XP response
- Verification: `cd frontend && npm run build` green (dev server 5173 already running HMR par — dusra dev server mat chalana)

## Checkpoint 2: Phase 5 integration
- [x] Backend tests pass (old 11 + new 17 = 28, chief re-run; incl. chief fix: picked-only challenge claim guard + dynamic tests)
- [x] Frontend build passes (chief re-run green)
- [x] E2E smoke on temp DB: 16/16 — challenge claim once (+40 on_time_1), non-picked claim 400, achievement claim once, locked achievement/reward 400, freeze-apply-no-freeze 400, missions/records shapes, dashboard backward-compat. Live backend restarted on :8000 with Phase 5 code (gamification route 401-no-token confirmed, not 404)

### Task 5: Final review + fix pass
Blocked by: Task 3, Task 4, Checkpoint 2
- Verification: full tests + build again

## Phase 6+7 — Low-Time UX + Notifications + Coach (spec: agent-doc/specs/phase6-7-lowtime-coach.md)
**Principle (always remember): user won't spend much time — status in <5s, add <5s/2 actions, complete 1 click, claim 1 click, core loop ≤3 clicks.**

### Task 6: Backend Phase 6+7 — `backend/`
Blocked by: None (spec frozen; dashboard backward-compatible +fields; existing 28 tests stay green)
- user_settings table + GET/PUT /settings/notifications (quiet hours), notifications.dedupe_key startup migration, POST /notifications/evaluate (challenge_ready/mission_ready/streak_risk/deadline_soon/level_up, prefs+quiet respected, idempotent), dashboard +claimable_count/streak_at_risk/next_task, GET /coach/insights (rules + optional LLM via env LIFEOS_AI_* w/ fallback), analytics +week_over_week/best_hour/estimate_accuracy_pct/completed_today
- Verification: pytest all green incl. new test_phase67.py; boot check port 8012 temp DB (live :8000 chal raha hai — disturb mat karna)

### Task 7: Frontend low-time UX — `frontend/`
Blocked by: None (spec frozen)
- Settings notification prefs wired to backend; Dashboard: Next Best Task card (1-click Focus/Complete), streak-at-risk banner, claimable chip + sidebar badge, Coach card (top-2 insights w/ action buttons); Global Quick Add (floating +, Ctrl/Cmd+K, N anywhere, ? shortcuts modal); Tasks card quick actions (Complete/Focus/Edit/Delete); Analytics insight strip + coach list; shared CoachCard component
- Verification: `npm run build` green (dev :5173 HMR live hai — dusra dev server nahi)

## Checkpoint 3: Phase 6+7 integration
- [x] Backend tests pass (28 old + 14 new = 42, chief re-run)
- [x] Frontend build passes (chief re-run green)
- [x] E2E smoke temp DB: 12/12 — settings defaults/PUT persist/invalid-400, pref-OFF suppress, challenge_ready exactly once (2nd evaluate 0), quiet-window suppress, coach overdue+claimable kinds, next_task=Overdue, analytics new fields, dashboard claimable/streak_at_risk/next_task. (Note: first smoke run 11/12 was a SCRIPT bug — UTC 05:xx falls in default quiet 23:00–07:00 UTC, backend correctly suppressed; fixed script proved prefs/quiet both work.) Live :8000 restarted new code (routes 401 confirmed), DB migration ran on existing lifeos.db

### Task 8: Final review + fix pass (Phase 7)
Blocked by: Task 6, Task 7, Checkpoint 3
- Verification: full tests + build again
- NOTE Phase 8 deployment (GitHub/Vercel): Mahesh ke explicit kehne par hi hoga — abhi nahi, code local safe. Tests-hardening is task me included.

## Phase 8 — Deployment (Mahesh ne explicit bola: push + deploy karo)
- [x] GitHub: repo `maheshpawal39/LIFEOS` (public) created via gh; `main` (default) + `agent-dev` pushed @ b40906e → 5799708
- [x] Vercel Option A (demo, Mahesh-selected): frontend static + backend serverless `/api` function (api/index.py prefix-strip), SQLite on /tmp (EPHEMERAL — data resets on cold start/redeploy), JWT secret in Vercel env. Fix applied: `"framework": null` (FastAPI preset was hijacking all routes + skipping static build; deps then installed from root requirements).
- [x] Prod verify: https://lifeos-ruddy-mu.vercel.app → / 200 LIFEOS, /api/health ok, register 201, task create 201, dashboard 200
- [x] Proper permanent hosting = **SVGI ERP pattern** (Mahesh ne bola "same way"): Vercel Services (frontend vite + api Docker container, backend/Dockerfile uvicorn server:app prefix-strip), **Neon PostgreSQL** `lifeos-db` provisioned via Vercel Marketplace (`vercel install neon`), DATABASE_URL=unpooled, psycopg v3. Prod-verified + persistence proven across redeploy (login+task survive). Supersedes Option A /tmp demo.
- AI on Vercel: OFF (no key set there — rules coach only; same as local until valid key provided)

## Out of scope (later phases)
AI coach, teams/multi-user orgs, mobile app, Postgres migration scripts, WebSocket realtime (polling/refetch is fine for MVP), email reminders.
