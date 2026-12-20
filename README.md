# LIFEOS — Your Life. Your Time. Your Rules.

Gamified Productivity & Personal Accountability Platform (web-first MVP).
Not just a to-do list: plan your day, track every minute, earn XP/levels/streaks, and let **your own pre-chosen consequences** keep you honest when deadlines slip. No financial/physical punishment — ever. Consequences are user-configured (XP deduction, reflection, recovery task/focus session).

**Locked design:** Dual theme — *Clean Professional* (default) + *Futuristic Dark* (neon violet/electric-blue), toggle in the topbar. First screen = Dashboard (live clock · circular focus timer · productivity score · XP/level/streak · today's tasks · deadlines · weekly chart).

Docs: `agent-doc/PRD.md` (product) · `agent-doc/api.md` (frozen API contract) · `agent-doc/database.md` · `agent-doc/tasks.md`

## Run (local dev)

Backend (Python 3.11+, FastAPI, SQLite by default):
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (React + TypeScript + Vite):
```powershell
cd frontend
npm install
npm run dev   # http://localhost:5173
```
Open http://localhost:5173 → Register → create a task with a deadline → set an Accountability rule → complete tasks to earn XP → start a focus timer (survives refresh).

Env: backend `DATABASE_URL` (unset = SQLite `lifeos.db`; Postgres URL works too), `LIFEOS_JWT_SECRET`. Frontend `VITE_API_URL` (default `http://localhost:8000`).

## Verify
```powershell
cd backend;  .\.venv\Scripts\python -m pytest -q
cd frontend; npm run build
```

## Roadmap beyond MVP
Phase 2: calendar drag-scheduling · notifications engine (quiet hours are UI-local in MVP) · WebSocket realtime.
Phase 3: AI productivity coach (only once reliable personal data exists) · teams · mobile app.
