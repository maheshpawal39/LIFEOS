# LIFEOS Backend

FastAPI backend per frozen contract in `../agent-doc/api.md`.

## Run

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Health check: `GET http://localhost:8000/health` → `{"status":"ok"}`

## Environment

- `DATABASE_URL` — default `sqlite:///./lifeos.db` (relative to `backend/`). Set to a Postgres URL to use Postgres; no migration tooling in MVP (tables created on startup).
- `LIFEOS_JWT_SECRET` — JWT signing secret (dev default if unset; set in production).

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
```

Tests use a fresh temporary SQLite database per test.

## Notes / decisions

- Passwords: stdlib `hashlib.pbkdf2_hmac` (SHA-256, random salt) — avoids bcrypt/passlib wheel risk on Python 3.14.
- Datetimes stored as naive UTC, serialized as ISO-8601 with `Z`.
- Weekly/dashboard `planned` = distinct tasks created that day OR due that day (deadline date).
- `productivity_score` capped at 100, 0 when nothing planned.
- Focus `complete` sets elapsed to full `duration_seconds` (per api.md "elapsed=duration (capped)") and awards +10 XP once for focus-like modes with elapsed >= 60s.
- Achievements are derived/display-only (no XP awarded for badges in MVP).
- `checked_tasks` in accountability evaluate = distinct non-completed/cancelled tasks linked to enabled rules that were examined.
- Task `category` in API is the category name string (or null); a `Category` row is find-or-created per user from the string. `category_id` also accepted.
