# LIFEOS MVP — Task Graph (Chief-of-Staff)

Context: read `agent-doc/PRD.md`, `agent-doc/api.md`, `agent-doc/database.md` before any task. Locked: dual theme (Professional default + Futuristic Dark toggle), first screen = Dashboard, accountability = user-configured only.

## Checkpoint 0: Setup
- [x] agent-doc created, git repo + `agent-dev` branch, ledger created

### Task 1: Backend API (FastAPI) — `backend/`
Blocked by: None
- Title: Auth, Tasks+XP idempotent, Focus sessions (timestamp-based), Accountability Engine, Dashboard/Analytics, Goals/Habits, Notifications, Export
- Acceptance: PRD §13 backend items; pytest green (auth, task CRUD + complete-twice-no-double-XP, accountability overdue-once incl. grace + cancelled-exempt, timer pause/resume elapsed, user isolation)
- Verification: `cd backend && python -m pytest -q` and server boots `uvicorn app.main:app --port 8000`

### Task 2: Frontend (React+TS+Vite+Tailwind) — `frontend/`
Blocked by: None (contract frozen in api.md)
- Title: Auth screen, Dashboard (live clock, circular timer ring, score/XP/streak, today tasks, deadlines, weekly chart), Tasks board, Focus page, Calendar month, Goals/Habits, Accountability page, Analytics, Achievements, Settings (dual theme)
- Acceptance: builds clean; timer derived from server ends_at (survives refresh); theme toggle persists; responsive; keyboard N = new task
- Verification: `cd frontend && npm install && npm run build`

## Checkpoint 1: Integration
- [x] Backend tests pass on `agent-dev` (11 passed, chief re-run)
- [x] Frontend build passes on `agent-dev` (chief re-run, green)
- [x] End-to-end smoke: register → create task w/ past deadline + rule → evaluate triggers consequence once (2nd evaluate no-op, −25 XP) → complete twice XP once (+30) → timer start/pause/resume + active-session recovery → dashboard consistent (13/13, real HTTP on temp DB)

### Task 3: Final review + fix pass
Blocked by: Task 1, Task 2, Checkpoint 1
- Verification: full tests + build again

## Out of scope (later phases)
AI coach, teams/multi-user orgs, mobile app, Postgres migration scripts, WebSocket realtime (polling/refetch is fine for MVP), email reminders.
