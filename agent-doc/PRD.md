# LIFEOS — Locked PRD (v0.1, 20 Dec 2026)

**Vision:** A productivity system that doesn't just track what you do, but actively helps you become disciplined.
Not a plain To-Do list. A Gamified Productivity & Personal Accountability Platform.

## Locked decisions (this build)
1. **Dual theme:** Theme-A *Futuristic Dark* (navy/charcoal, violet + electric-blue neon, glass cards, glow circular rings, spring animations) AND Theme-B *Clean Professional* (calm colors, simple spacing, strong typography). **Default = Professional**, toggle stored per user (localStorage + setting). Same layout/data, only palette/effects change.
2. **First exact screen = Dashboard:** Live clock (time+date+seconds) on top, Circular Focus Timer card, Productivity Score, XP/Level/Streak cards, Today's Tasks, Upcoming Deadlines, Weekly chart, Quick Actions (Add Task / Start Focus).
3. **Accountability Engine (signature):** consequences are **user-configured only** (XP deduction, reflection prompt, recovery task, recovery focus session, personal challenge text). No dangerous punishment, no automatic financial penalty, grace period + pause/disable controls mandatory. Rescheduled/cancelled tasks are never punished; system errors never punished.
4. **MVP scope = PRD §13 acceptance criteria.** Later phases (AI coach, teams, mobile app) are out of scope but architecture must not block them.
5. Stack: React+TypeScript+Vite+Tailwind frontend (`frontend/`), Python FastAPI+Pydantic+SQLAlchemy backend (`backend/`), SQLite locally (Postgres via `DATABASE_URL`), JWT auth.

## MVP pages
`/dashboard` (first screen) · Tasks (kanban + list, subtasks, priorities, deadlines, recurring text field) · Calendar (month view, deadline dots) · Focus (big timer, modes 25/5/50/10/custom) · Goals & Habits · Accountability (rules + consequence log) · Analytics (weekly bars, focus, category donut, heatmap, most-productive-hour) · Achievements (XP, level, badges) · Settings (theme, accent, export data)

## GOVERNING PRINCIPLE — Low-Time User (Mahesh, 20-12, ALWAYS)
The user will NOT spend much time in this app. Design every feature for a user who opens it for seconds:
- Status understood in <5s on the first screen (score, streak, next task, claimable rewards).
- Add task <5s / max 2 actions (global Quick Add: floating +, `Ctrl/Cmd+K`, `N`).
- Complete in 1 click anywhere. Claim reward in 1 click. No core loop >3 clicks — deeper detail is optional, never the required path.
- Coach suggests one-tap actions (Start Focus / Complete / Claim), not homework essays.
- Notifications respect quiet hours + user prefs; never spam. (Spec: `agent-doc/specs/phase6-7-lowtime-coach.md`.)

## Non-negotiables
- Timer math from **timestamps** (server `started_at`/`ends_at`, pause accumulates), never interval counting. Sessions survive refresh.
- XP: every award/deduction = row in `xp_transactions` with **unique idempotency key** per (user, reason, entity). Completing a task twice never double-awards.
- Deadline evaluation server-side; overdue beyond grace + rule enabled + task not completed/cancelled ⇒ consequence logged **once per deadline**, notification created, XP deducted once.
- All user-owned rows isolated by `user_id`. Passwords hashed (PBKDF2 stdlib). JWT bearer.
- Responsive desktop/tablet/mobile. Keyboard shortcuts (N=new task). Reduced-motion respected.

## XP economy (configurable defaults)
Task complete: Low 10 · Medium 20 · High 30 · Critical 50 XP (+10 bonus if finished before deadline). First task 10 · 5 tasks 50 · daily goal 100 · 7-day streak 200.
Level: `level = floor(sqrt(total_xp/100)) + 1`. Achievements derived from totals/streaks (see api.md).
