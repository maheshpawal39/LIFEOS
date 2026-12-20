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

## Out of scope (later phases)
AI coach, teams/multi-user orgs, mobile app, Postgres migration scripts, WebSocket realtime (polling/refetch is fine for MVP), email reminders.
