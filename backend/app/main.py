import os, math, hashlib, hmac, secrets, random, re, json, datetime as dtmod
from datetime import datetime, timedelta, timezone, date
from typing import Optional, Any, List

import jwt
from fastapi import FastAPI, Depends, HTTPException, Header, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import Base, engine, get_db, ensure_notifications_dedupe_key
from .models import (User, Category, Task, Subtask, FocusSession, Goal, Habit, HabitLog,
                     AccountabilityRule, ConsequenceLog, XPTransaction, Notification, StreakFreeze,
                     UserReward, UserSettings, utcnow)

Base.metadata.create_all(bind=engine)
ensure_notifications_dedupe_key()

SECRET = os.environ.get("LIFEOS_JWT_SECRET", "dev-only-secret-change-me-before-deploy-lifeos-0123456789")
PRIORITIES = ["Low", "Medium", "High", "Critical"]
XP_BY_PRIORITY = {"Low": 10, "Medium": 20, "High": 30, "Critical": 50}
STATUSES = ["backlog", "todo", "in_progress", "review", "completed", "blocked", "cancelled"]
FOCUS_MODES = ["focus", "short_break", "long_focus", "long_break", "custom"]
FOCUS_LIKE = ["focus", "long_focus", "custom"]
RULE_TYPES = ["xp_deduction", "reflection", "recovery_task", "focus_session", "personal_challenge"]
GOAL_KINDS = ["daily", "weekly", "monthly", "long_term"]

app = FastAPI(title="LIFEOS", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- helpers ----------
def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def fmt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        v = value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
        return v.isoformat() + "Z"
    return value

def norm_dt(value):
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            value = datetime.fromisoformat(s)
        except Exception:
            raise HTTPException(status_code=422, detail=f"invalid datetime: {value}")
    if isinstance(value, datetime):
        if value.tzinfo:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    return value

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = 200000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False

def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    payload = {"sub": str(user.id), "email": user.email, "exp": exp}
    return jwt.encode(payload, SECRET, algorithm="HS256")

def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")
    uid = payload.get("sub")
    try:
        uid_int = int(uid)
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")
    user = db.query(User).filter(User.id == uid_int).first()
    if not user:
        raise HTTPException(status_code=401, detail="user not found")
    return user

def total_xp(db: Session, user_id: int) -> int:
    v = db.query(func.coalesce(func.sum(XPTransaction.amount), 0)).filter(XPTransaction.user_id == user_id).scalar()
    return int(v or 0)

def level_for(xp: int) -> int:
    return int(math.floor(math.sqrt(max(0, xp) / 100))) + 1

def xp_meta(db, user_id):
    xp = total_xp(db, user_id)
    lvl = level_for(xp)
    xp_disp = max(0, xp)
    to_next = lvl * lvl * 100 - xp_disp
    cur_base = (lvl - 1) * (lvl - 1) * 100
    nxt_base = lvl * lvl * 100
    prog = (xp_disp - cur_base) / (nxt_base - cur_base) if nxt_base > cur_base else 0
    return xp, lvl, int(to_next), round(float(prog), 4)

def find_xp(db, user_id, key):
    return db.query(XPTransaction).filter(XPTransaction.user_id == user_id, XPTransaction.idempotency_key == key).first()

def add_xp(db, user_id, amount, reason, key):
    if find_xp(db, user_id, key):
        return None
    tx = XPTransaction(user_id=user_id, amount=int(amount), reason=reason, idempotency_key=key)
    db.add(tx)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return tx

def award_xp(db, user_id, amount, reason, idempotency_key):
    """Award XP once (idempotency_key UNIQUE discipline via add_xp).
    Returns (awarded:int, leveled_up:bool). awarded is 0 if already awarded.
    user_id may be a User object. leveled_up = level_for(after) > level_for(before).
    NOTE: no commit here; caller commits (keeps existing tx/task semantics)."""
    uid = user_id.id if hasattr(user_id, "id") else int(user_id)
    before_level = level_for(total_xp(db, uid))
    tx = add_xp(db, uid, int(amount), reason, idempotency_key)
    if not tx:
        return 0, False
    leveled_up = level_for(total_xp(db, uid)) > before_level
    return int(amount), bool(leveled_up)

# ---------- serializers ----------
def ser_subtask(s):
    return {"id": s.id, "title": s.title, "completed": bool(s.completed), "position": s.position}

def category_name(db, task):
    if not task.category_id:
        return None
    c = db.query(Category).filter(Category.id == task.category_id).first()
    return c.name if c else None

def ser_task(db, t: Task):
    subs = sorted(t.subtasks or [], key=lambda x: (x.position or 0, x.id))
    return {
        "id": t.id, "title": t.title, "description": t.description, "priority": t.priority,
        "status": t.status, "deadline": fmt(t.deadline), "start_date": fmt(t.start_date),
        "estimated_minutes": t.estimated_minutes, "actual_minutes": t.actual_minutes or 0,
        "category": category_name(db, t), "category_id": t.category_id,
        "tags": t.tags or [], "recurrence": t.recurrence, "completed_at": fmt(t.completed_at),
        "created_at": fmt(t.created_at), "updated_at": fmt(getattr(t, "updated_at", None)),
        "subtasks": [ser_subtask(s) for s in subs],
        "user_id": t.user_id,
    }

def resolve_category(db, user_id, category_input, category_id_input):
    # returns category_id or None ; category_input may be str/int/dict/None
    cid = category_id_input
    if cid is None and isinstance(category_input, int):
        cid = category_input
    if isinstance(category_input, dict):
        if category_input.get("id") is not None:
            cid = category_input.get("id")
        elif category_input.get("name"):
            category_input = category_input.get("name")
        else:
            category_input = None
    if cid is not None:
        c = db.query(Category).filter(Category.id == cid, Category.user_id == user_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="category not found")
        return c.id
    if isinstance(category_input, str) and category_input.strip():
        name = category_input.strip()
        c = db.query(Category).filter(Category.user_id == user_id, func.lower(Category.name) == name.lower()).first()
        if not c:
            c = Category(user_id=user_id, name=name, color=None)
            db.add(c); db.flush()
        return c.id
    return None

def focus_elapsed(s: FocusSession, now=None):
    if now is None:
        now = now_utc()
    elapsed = s.accumulated_seconds or 0
    if s.status == "running" and s.segment_started_at:
        elapsed += int((now - s.segment_started_at).total_seconds())
    if elapsed < 0:
        elapsed = 0
    # cap at duration (completed sessions have accumulated == duration)
    if s.duration_seconds is not None:
        elapsed = min(elapsed, s.duration_seconds)
    return int(elapsed)

def ser_focus(s: FocusSession, now=None):
    return {
        "id": s.id, "task_id": s.task_id, "mode": s.mode, "duration_seconds": s.duration_seconds,
        "status": s.status, "started_at": fmt(s.started_at), "ends_at": fmt(s.ends_at),
        "elapsed_seconds": focus_elapsed(s, now), "paused_seconds": s.paused_seconds or 0,
        "accumulated_seconds": s.accumulated_seconds or 0, "paused_at": fmt(s.paused_at),
        "ended_at": fmt(s.ended_at), "created_at": fmt(s.created_at), "user_id": s.user_id,
    }

def ser_rule(r):
    return {"id": r.id, "task_id": r.task_id, "rule_type": r.rule_type, "xp_amount": r.xp_amount or 0,
            "grace_minutes": r.grace_minutes or 0, "challenge_text": r.challenge_text,
            "enabled": bool(r.enabled), "user_id": r.user_id}

def ser_consequence(c):
    return {"id": c.id, "rule_id": c.rule_id, "task_id": c.task_id, "rule_type": c.rule_type,
            "triggered_at": fmt(c.triggered_at), "status": c.status, "message": c.message,
            "xp_deducted": c.xp_deducted or 0, "note": getattr(c, "note", None), "user_id": c.user_id}

def ser_notification(n):
    return {"id": n.id, "message": n.message, "kind": n.kind, "task_id": n.task_id,
            "read_at": fmt(n.read_at), "read": n.read_at is not None, "created_at": fmt(n.created_at), "user_id": n.user_id,
            "dedupe_key": getattr(n, "dedupe_key", None)}

def ser_goal(g):
    return {"id": g.id, "title": g.title, "kind": g.kind, "target": g.target, "unit": g.unit,
            "progress": g.progress or 0, "deadline": fmt(g.deadline), "created_at": fmt(g.created_at), "user_id": g.user_id}

def habit_dates(db, habit_id):
    logs = db.query(HabitLog).filter(HabitLog.habit_id == habit_id).all()
    return {l.completed_at.date() for l in logs if l.completed_at}

def streak_from_dates(dates_set, today=None):
    if today is None:
        today = now_utc().date()
    if today in dates_set:
        cur = today
    elif (today - timedelta(days=1)) in dates_set:
        cur = today - timedelta(days=1)
    else:
        return 0
    n = 0
    while cur in dates_set:
        n += 1
        cur -= timedelta(days=1)
    return n

# ---------- gamification v2 helpers (Phase 5) ----------
# Date convention (documented choice): ALL day boundaries are UTC dates of the
# stored naive-UTC datetimes (completed_at, ended_at, created_at, deadline,
# triggered_at). This matches existing dashboard/weekly code.
def parse_date_value(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        try:
            return date.fromisoformat(s[:10])
        except Exception:
            return None
    return None

def freeze_dates(db, user_id):
    rows = db.query(StreakFreeze).filter(StreakFreeze.user_id == user_id).all()
    out = set()
    for r in rows:
        d = parse_date_value(getattr(r, "used_for_date", None))
        if d:
            out.add(d)
    return out

def productive_dates(db, user_id, tasks=None):
    """Productive day = >=1 task completion that UTC date OR a streak freeze
    applied for that date (used_for_date). Single helper used by dashboard,
    achievements, records and weekly-active mission."""
    if tasks is None:
        tasks = db.query(Task).filter(Task.user_id == user_id).all()
    out = {t.completed_at.date() for t in tasks if t.completed_at}
    out |= freeze_dates(db, user_id)
    return out

def best_streak_from_dates(dates_set):
    if not dates_set:
        return 0
    best = 0
    run = 0
    prev = None
    for d in sorted(dates_set):
        if prev is not None and (d - prev).days == 1:
            run += 1
        else:
            run = 1
        if run > best:
            best = run
        prev = d
    return best

def streak_values(db, user_id, tasks=None, today=None):
    prod = productive_dates(db, user_id, tasks)
    current = streak_from_dates(prod, today)
    return current, best_streak_from_dates(prod), prod

def focus_secs_of(s):
    # consistent with existing weekly/dashboard calc: accumulated or duration fallback
    return (s.accumulated_seconds or s.duration_seconds or 0)

def focus_minutes_for(db, user_id, sessions=None):
    if sessions is None:
        sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    return sum(focus_secs_of(s) for s in sessions) // 60

def planned_tasks_for_day(tasks, d):
    """Planned-that-day definition must match dashboard weekly planned:
    created that UTC day OR deadline that UTC day."""
    out = []
    for t in tasks:
        if (t.created_at and t.created_at.date() == d) or (t.deadline and t.deadline.date() == d):
            out.append(t)
    return out

def perfect_day_dates(tasks, today=None):
    """Past days (strictly before today) with planned>=3 and EVERY planned
    task (planned-that-day set above) has status completed (whenever it was
    completed). Cancelled/other statuses make it imperfect."""
    if today is None:
        today = now_utc().date()
    cand = set()
    for t in tasks:
        if t.created_at and t.created_at.date() < today:
            cand.add(t.created_at.date())
        if t.deadline and t.deadline.date() < today:
            cand.add(t.deadline.date())
    out = []
    for d in sorted(cand):
        planned = planned_tasks_for_day(tasks, d)
        if len(planned) >= 3 and all(t.status == "completed" for t in planned):
            out.append(d)
    return out

def ser_freeze(f):
    d = parse_date_value(getattr(f, "used_for_date", None))
    return {"id": f.id, "source": f.source, "earned_at": fmt(f.earned_at),
            "used_for_date": d.isoformat() if d else None, "user_id": f.user_id}

def available_freezes_count(db, user_id):
    rows = db.query(StreakFreeze).filter(StreakFreeze.user_id == user_id).all()
    return sum(1 for r in rows if parse_date_value(getattr(r, "used_for_date", None)) is None)

def ser_habit(db, h):
    dates = habit_dates(db, h.id)
    today = now_utc().date()
    return {"id": h.id, "title": h.title, "frequency": h.frequency,
            "done_today": today in dates, "current_streak": streak_from_dates(dates, today),
            "created_at": fmt(h.created_at), "user_id": h.user_id}

def get_own_task(db, user, task_id):
    t = db.query(Task).filter(Task.id == task_id, Task.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="task not found")
    return t

def get_own(db, model, user_id, obj_id, label="not found"):
    o = db.query(model).filter(model.id == obj_id, model.user_id == user_id).first()
    if not o:
        raise HTTPException(status_code=404, detail=label)
    return o

# ---------- weekly / dashboard helpers ----------
def weekly_stats(db, user_id, days=7):
    today = now_utc().date()
    tasks = db.query(Task).filter(Task.user_id == user_id).all()
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    out = []
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        completed = sum(1 for t in tasks if t.completed_at and t.completed_at.date() == d)
        planned_set = set()
        for t in tasks:
            if t.created_at and t.created_at.date() == d:
                planned_set.add(t.id)
            if t.deadline and t.deadline.date() == d:
                planned_set.add(t.id)
        planned = len(planned_set)
        focus_secs = sum((s.accumulated_seconds or s.duration_seconds or 0) for s in sessions if s.ended_at and s.ended_at.date() == d)
        out.append({"date": d.isoformat(), "completed": completed, "planned": planned, "focus_minutes": focus_secs // 60})
    return out

# Achievement definitions v2: (key, name, description, xp_reward, icon) - order
# preserves original 8 first for backward compat, then new keys appended.
# unlocked is derived live; claimed = xp tx `achievement:{user_id}:{key}` exists.
ACHIEVEMENT_DEFS = [
    ("first_task", "First Task", "Complete your first task", 10, "trophy"),
    ("five_tasks", "Five Tasks", "Complete 5 tasks", 50, "target"),
    ("daily_goal", "Daily Goal", "Earn 100 XP in a single day", 100, "sun"),
    ("seven_streak", "7-Day Streak", "Maintain a 7-day streak", 200, "flame"),
    ("hundred_xp", "100 XP", "Reach 100 total XP", 100, "star"),
    ("focus_60", "Focus 60", "Focus for 60 minutes total", 50, "timer"),
    ("focus_600", "Focus 600", "Focus for 600 minutes total", 150, "timer"),
    ("no_miss_week", "No Miss Week", "No missed deadlines this week with a completion", 100, "shield"),
    ("thirty_tasks", "Thirty Tasks", "Complete 30 tasks", 150, "trophy"),
    ("level_5", "Level 5", "Reach level 5", 200, "star"),
    ("focus_1500", "Focus 1500", "Focus for 1500 minutes total", 400, "timer"),
    ("perfect_day", "Perfect Day", "Complete all planned tasks on a day (3+ planned)", 150, "sun"),
]
ACHIEVEMENT_BY_KEY = {d[0]: {"key": d[0], "name": d[1], "description": d[2], "xp_reward": d[3], "icon": d[4]} for d in ACHIEVEMENT_DEFS}

def achievements(db, user):
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    tasks_completed = sum(1 for t in tasks if t.status == "completed")
    xp = total_xp(db, user.id)
    lvl = level_for(xp)
    # daily_goal: >=100 XP earned any single UTC day (sum of tx amounts that date)
    per_day = {}
    for tx in db.query(XPTransaction).filter(XPTransaction.user_id == user.id).all():
        if tx.created_at:
            dd = tx.created_at.date()
            per_day[dd] = per_day.get(dd, 0) + (tx.amount or 0)
    daily_ok = any(v >= 100 for v in per_day.values())
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_minutes = sum(focus_secs_of(s) for s in sessions) // 60
    cur_streak, best_streak, _prod = streak_values(db, user.id, tasks)
    streak_ok = max(cur_streak, best_streak) >= 7
    seven_ago = now_utc() - timedelta(days=7)
    recent_conseq = db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user.id, ConsequenceLog.triggered_at >= seven_ago).count()
    recent_completed = sum(1 for t in tasks if t.completed_at and t.completed_at >= seven_ago)
    perfect_ok = len(perfect_day_dates(tasks)) >= 1
    unlocked_by_key = {
        "first_task": tasks_completed >= 1,
        "five_tasks": tasks_completed >= 5,
        "daily_goal": daily_ok,
        "seven_streak": streak_ok,
        "hundred_xp": xp >= 100,
        "focus_60": focus_minutes >= 60,
        "focus_600": focus_minutes >= 600,
        "no_miss_week": recent_completed >= 1 and recent_conseq == 0,
        "thirty_tasks": tasks_completed >= 30,
        "level_5": lvl >= 5,
        "focus_1500": focus_minutes >= 1500,
        "perfect_day": perfect_ok,
    }
    out = []
    for key, name, desc, xp_reward, icon in ACHIEVEMENT_DEFS:
        claimed = find_xp(db, user.id, f"achievement:{user.id}:{key}") is not None
        out.append({"key": key, "name": name, "description": desc, "xp_reward": xp_reward,
                    "icon": icon, "icon_name": icon, "unlocked": bool(unlocked_by_key.get(key)),
                    "claimed": claimed})
    return out

# ---------- daily challenges / weekly missions / rewards (Phase 5) ----------
CHALLENGE_TEMPLATES = [
    {"key": "tasks_3", "title": "Complete 3 tasks today", "metric": "tasks_completed_today", "target": 3, "xp_reward": 50},
    {"key": "focus_25", "title": "Focus for 25 minutes today", "metric": "focus_minutes_today", "target": 25, "xp_reward": 50},
    {"key": "high_1", "title": "Complete 1 High/Critical task today", "metric": "high_completed_today", "target": 1, "xp_reward": 40},
    {"key": "habit_1", "title": "Log any habit today", "metric": "habits_logged_today", "target": 1, "xp_reward": 20},
    {"key": "on_time_1", "title": "Complete 1 task before its deadline today", "metric": "on_time_today", "target": 1, "xp_reward": 40},
    {"key": "no_overdue", "title": "Finish the day with zero overdue tasks", "metric": "overdue_now", "target": 1, "xp_reward": 30},
]
CHALLENGE_BY_KEY = {t["key"]: t for t in CHALLENGE_TEMPLATES}

MISSION_TEMPLATES = [
    {"key": "week_tasks_15", "title": "Complete 15 tasks this week", "target": 15, "xp_reward": 300},
    {"key": "week_focus_300", "title": "Focus for 300 minutes this week", "target": 300, "xp_reward": 250},
    {"key": "week_active_5", "title": "Be productive on 5 distinct days this week", "target": 5, "xp_reward": 200},
    {"key": "week_high_5", "title": "Complete 5 High/Critical tasks this week", "target": 5, "xp_reward": 200},
    {"key": "week_discipline", "title": "No consequences this week and complete 5 tasks", "target": 5, "xp_reward": 200},
]
MISSION_BY_KEY = {t["key"]: t for t in MISSION_TEMPLATES}

REWARD_CATALOG = [
    {"key": "title_beginner", "title": "Beginner", "kind": "title", "unlock_level": 1, "icon": "sprout"},
    {"key": "title_scholar", "title": "Scholar", "kind": "title", "unlock_level": 3, "icon": "book"},
    {"key": "title_focused", "title": "Focused", "kind": "title", "unlock_level": 5, "icon": "target"},
    {"key": "title_discipline_machine", "title": "Discipline Machine", "kind": "title", "unlock_level": 8, "icon": "flame"},
    {"key": "title_lifeos_legend", "title": "LIFEOS Legend", "kind": "title", "unlock_level": 12, "icon": "crown"},
    {"key": "frame_bronze", "title": "Bronze Frame", "kind": "frame", "unlock_level": 2, "icon": "frame"},
    {"key": "frame_violet", "title": "Violet Frame", "kind": "frame", "unlock_level": 6, "icon": "frame"},
    {"key": "frame_gold", "title": "Gold Frame", "kind": "frame", "unlock_level": 10, "icon": "frame"},
]
REWARD_BY_KEY = {r["key"]: r for r in REWARD_CATALOG}

def picked_challenges(user_id, today):
    """Deterministic 3/day: sha256(f"{user_id}:{date_iso}") seed -> Random.sample.
    Stable within day, differs per user/day. (Python hash() is randomized, avoid.)"""
    seed_str = f"{user_id}:{today.isoformat()}"
    seed_int = int(hashlib.sha256(seed_str.encode()).hexdigest()[:16], 16)
    rng = random.Random(seed_int)
    return rng.sample(CHALLENGE_TEMPLATES, 3)

def today_metrics(db, user_id, today=None):
    if today is None:
        today = now_utc().date()
    now = now_utc()
    tasks = db.query(Task).filter(Task.user_id == user_id).all()
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    habit_logs_today = 0
    for log in db.query(HabitLog).filter(HabitLog.user_id == user_id).all():
        if log.completed_at and log.completed_at.date() == today:
            habit_logs_today += 1
    completed_today = [t for t in tasks if t.completed_at and t.completed_at.date() == today]
    focus_today_secs = sum(focus_secs_of(s) for s in sessions if s.ended_at and s.ended_at.date() == today)
    overdue_now = sum(1 for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline < now)
    planned_today = len(planned_tasks_for_day(tasks, today))
    no_overdue_ok = (overdue_now == 0 and planned_today >= 1)
    metrics = {
        "tasks_completed_today": len(completed_today),
        "focus_minutes_today": focus_today_secs // 60,
        "high_completed_today": sum(1 for t in completed_today if (t.priority or "") in ("High", "Critical")),
        "habits_logged_today": habit_logs_today,
        "on_time_today": sum(1 for t in completed_today if t.deadline and t.completed_at and t.completed_at <= t.deadline),
        # progress for no_overdue is 1/0 (target 1): 1 iff overdue==0 AND planned>=1
        "overdue_now": 1 if no_overdue_ok else 0,
        "_overdue_count": overdue_now,
        "_planned_today": planned_today,
    }
    return metrics

def challenge_progress(tpl, metrics):
    if tpl["key"] == "no_overdue":
        prog = metrics.get("overdue_now", 0)
        return prog, prog >= 1
    prog = metrics.get(tpl["metric"], 0)
    return prog, prog >= tpl["target"]

def challenge_claimed(db, user_id, today, key):
    return find_xp(db, user_id, f"challenge:{user_id}:{today.isoformat()}:{key}") is not None

def week_range(today=None):
    if today is None:
        today = now_utc().date()
    start = today - timedelta(days=today.weekday())  # Monday
    end = start + timedelta(days=6)
    return start, end

def mission_metrics(db, user_id, week_start=None, week_end=None):
    if week_start is None:
        week_start, week_end = week_range()
    tasks = db.query(Task).filter(Task.user_id == user_id).all()
    def in_week_completed(t):
        return t.completed_at and week_start <= t.completed_at.date() <= week_end
    comps = [t for t in tasks if in_week_completed(t)]
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_secs = sum(focus_secs_of(s) for s in sessions if s.ended_at and week_start <= s.ended_at.date() <= week_end)
    prod = productive_dates(db, user_id, tasks)
    active_days = sum(1 for d in prod if week_start <= d <= week_end)
    cons_in_week = 0
    for c in db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user_id).all():
        if c.triggered_at and week_start <= c.triggered_at.date() <= week_end:
            cons_in_week += 1
    high_week = sum(1 for t in comps if (t.priority or "") in ("High", "Critical"))
    return {
        "week_tasks_15": (len(comps), len(comps) >= 15),
        "week_focus_300": (focus_secs // 60, (focus_secs // 60) >= 300),
        "week_active_5": (active_days, active_days >= 5),
        "week_high_5": (high_week, high_week >= 5),
        "week_discipline": (len(comps), len(comps) >= 5 and cons_in_week == 0),
    }

def mission_claimed(db, user_id, week_start, key):
    return find_xp(db, user_id, f"mission:{user_id}:{week_start.isoformat()}:{key}") is not None

def claim_response(db, user_id, awarded, leveled_up, already=False, extra=None):
    xp, lvl, _, _ = xp_meta(db, user_id)
    out = {"awarded_xp": int(awarded), "xp_awarded": int(awarded), "total_xp": xp, "level": lvl,
           "leveled_up": bool(leveled_up), "already_claimed": bool(already)}
    if extra:
        out.update(extra)
    return out

# ---------- Phase 6+7 helpers (settings / notifications engine / coach) ----------
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

def get_or_create_settings(db, user_id):
    s = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not s:
        s = UserSettings(user_id=user_id, quiet_start="23:00", quiet_end="07:00",
                         notify_deadline_reminders=True, notify_challenge_ready=True,
                         notify_streak_risk=True, notify_mission_ready=True, last_seen_level=1)
        db.add(s)
        db.flush()
    return s

def ser_settings(s):
    return {"user_id": s.user_id, "quiet_start": s.quiet_start, "quiet_end": s.quiet_end,
            "notify_deadline_reminders": bool(s.notify_deadline_reminders),
            "notify_challenge_ready": bool(s.notify_challenge_ready),
            "notify_streak_risk": bool(s.notify_streak_risk),
            "notify_mission_ready": bool(s.notify_mission_ready),
            "last_seen_level": int(s.last_seen_level or 1)}

def _hm_minutes(value):
    try:
        hh, mm = str(value).split(":")
        return int(hh) * 60 + int(mm)
    except Exception:
        return None

def in_quiet_hours(settings, now=None):
    """Quiet rule (UTC HH:MM): start<=end -> quiet when start<=t<end;
    start>end -> t>=start OR t<end; start==end -> never quiet.
    `settings` may be a UserSettings row or a settings dict."""
    if now is None:
        now = now_utc()
    if isinstance(settings, dict):
        start_v, end_v = settings.get("quiet_start"), settings.get("quiet_end")
    else:
        start_v, end_v = getattr(settings, "quiet_start", None), getattr(settings, "quiet_end", None)
    start = _hm_minutes(start_v)
    end = _hm_minutes(end_v)
    if start is None or end is None or start == end:
        return False
    t = now.hour * 60 + now.minute
    if start < end:
        return start <= t < end
    return t >= start or t < end

def claimable_breakdown(db, user, today=None):
    """Ready-but-unclaimed rewards: picked challenges + weekly missions +
    unlocked-unclaimed achievements. Returns count + first keys (coach/dashboard reuse)."""
    if today is None:
        today = now_utc().date()
    metrics = today_metrics(db, user.id, today)
    ch_keys = []
    for tpl in picked_challenges(user.id, today):
        _p, completed = challenge_progress(tpl, metrics)
        if completed and not challenge_claimed(db, user.id, today, tpl["key"]):
            ch_keys.append(tpl["key"])
    ws, we = week_range(today)
    mm = mission_metrics(db, user.id, ws, we)
    mi_keys = []
    for tpl in MISSION_TEMPLATES:
        _p, completed = mm[tpl["key"]]
        if completed and not mission_claimed(db, user.id, ws, tpl["key"]):
            mi_keys.append(tpl["key"])
    ach_keys = [a["key"] for a in achievements(db, user) if a["unlocked"] and not a["claimed"]]
    return {"count": len(ch_keys) + len(mi_keys) + len(ach_keys),
            "challenge_key": ch_keys[0] if ch_keys else None,
            "mission_key": mi_keys[0] if mi_keys else None,
            "achievement_key": ach_keys[0] if ach_keys else None,
            "challenge_keys": ch_keys, "mission_keys": mi_keys, "achievement_keys": ach_keys}

NEXT_TASK_STATUSES = ("backlog", "todo", "in_progress")

def next_task(db, user_id):
    """Low-time next task. Returns {"task": Task|None, "reason": str}.
    Order: 1 in_progress(earliest deadline) 2 overdue earliest 3 due-today
    High/Critical earliest 4 any due-today earliest 5 High/Critical
    backlog/todo earliest 6 any backlog/todo earliest. Statuses: backlog|todo|in_progress."""
    now = now_utc()
    today = now.date()
    tasks = db.query(Task).filter(Task.user_id == user_id, Task.status.in_(list(NEXT_TASK_STATUSES))).all()

    def sort_key(t):
        return (t.deadline is None, t.deadline or datetime.min, t.created_at or datetime.min, t.id)

    def pick(cands):
        return sorted(cands, key=sort_key)[0] if cands else None

    in_prog = [t for t in tasks if t.status == "in_progress"]
    if in_prog:
        return {"task": pick(in_prog), "reason": "In progress"}
    overdue = [t for t in tasks if t.deadline and t.deadline < now]
    if overdue:
        return {"task": pick(overdue), "reason": "Overdue"}
    due_today = [t for t in tasks if t.deadline and t.deadline.date() == today]
    hc_today = [t for t in due_today if (t.priority or "") in ("High", "Critical")]
    if hc_today:
        return {"task": pick(hc_today), "reason": "Due today"}
    if due_today:
        return {"task": pick(due_today), "reason": "Due today"}
    hc = [t for t in tasks if t.status in ("backlog", "todo") and (t.priority or "") in ("High", "Critical")]
    if hc:
        return {"task": pick(hc), "reason": "High priority"}
    rest = [t for t in tasks if t.status in ("backlog", "todo")]
    if rest:
        return {"task": pick(rest), "reason": "Next up"}
    return {"task": None, "reason": "No upcoming tasks"}

def ser_next_task(db, nt):
    t = nt.get("task") if nt else None
    return {"task": ser_task(db, t) if t else None, "reason": (nt.get("reason") if nt else "No upcoming tasks")}

def evaluate_notifications(db, user_id):
    """Notification engine (Phase 6+7). Generates challenge_ready / mission_ready /
    streak_risk / deadline_soon / level_up, each respecting prefs; ALL suppressed
    during quiet hours (level_up last_seen update is deferred until quiet ends,
    so the level-up notification is not silently lost). Dedupe keys prefix the
    user id (spec: `user:{id}:challenge_ready:{date}:{key}` etc.); insert skipped
    if the key already exists -> idempotent. Commits; returns created Notification rows.
    NOTE: accountability consequence notifications are created by
    evaluate_accountability regardless of quiet/prefs (documented exception)."""
    settings = get_or_create_settings(db, user_id)
    now = now_utc()
    today = now.date()
    created = []

    def try_create(kind, message, dedupe_key, task_id=None):
        exists = db.query(Notification).filter(Notification.user_id == user_id,
                                                Notification.dedupe_key == dedupe_key).first()
        if exists:
            return None
        n = Notification(user_id=user_id, kind=kind, message=message, task_id=task_id, dedupe_key=dedupe_key)
        db.add(n)
        db.flush()
        created.append(n)
        return n

    quiet = in_quiet_hours(settings, now)
    # level_up (no pref flag; still quiet-suppressed)
    _xp, lvl, _tn, _pg = xp_meta(db, user_id)
    last_seen = settings.last_seen_level if settings.last_seen_level is not None else 1
    if lvl > last_seen and not quiet:
        if last_seen >= 1:
            try_create("level_up", f"Level up! You reached level {lvl}.",
                       f"user:{user_id}:level_up:{lvl}")
        settings.last_seen_level = lvl
    if quiet:
        db.commit()
        return created

    # challenge_ready
    if settings.notify_challenge_ready:
        metrics = today_metrics(db, user_id, today)
        for tpl in picked_challenges(user_id, today):
            _p, completed = challenge_progress(tpl, metrics)
            if completed and not challenge_claimed(db, user_id, today, tpl["key"]):
                try_create("challenge_ready",
                           f"Challenge ready: {tpl['title']} (+{tpl['xp_reward']} XP) — claim your reward!",
                           f"user:{user_id}:challenge_ready:{today.isoformat()}:{tpl['key']}")
    # mission_ready
    if settings.notify_mission_ready:
        ws, we = week_range(today)
        mm = mission_metrics(db, user_id, ws, we)
        for tpl in MISSION_TEMPLATES:
            _p, completed = mm[tpl["key"]]
            if completed and not mission_claimed(db, user_id, ws, tpl["key"]):
                try_create("mission_ready",
                           f"Mission ready: {tpl['title']} (+{tpl['xp_reward']} XP) — claim your reward!",
                           f"user:{user_id}:mission_ready:{ws.isoformat()}:{tpl['key']}")
    # streak_risk (UTC hour >= 17 only)
    if settings.notify_streak_risk and now.hour >= 17:
        streak, _best, _prod = streak_values(db, user_id, None, today)
        tasks = db.query(Task).filter(Task.user_id == user_id).all()
        completions_today = sum(1 for t in tasks if t.completed_at and t.completed_at.date() == today)
        if streak >= 2 and completions_today == 0:
            try_create("streak_risk",
                       f"Streak at risk: complete a task today to keep your {streak}-day streak alive.",
                       f"user:{user_id}:streak_risk:{today.isoformat()}")
    # deadline_soon (within (now, now+2h])
    if settings.notify_deadline_reminders:
        tasks = db.query(Task).filter(Task.user_id == user_id).all()
        horizon = now + timedelta(hours=2)
        for t in tasks:
            if t.status in ("completed", "cancelled") or not t.deadline:
                continue
            if now < t.deadline <= horizon:
                dl_iso = fmt(t.deadline)
                try_create("deadline_soon",
                           f"Deadline soon: '{t.title}' is due at {dl_iso}.",
                           f"user:{user_id}:deadline_soon:{t.id}:{dl_iso}",
                           task_id=t.id)
    db.commit()
    return created

# ---------- analytics calculators (shared by /analytics and /coach/insights) ----------
def week_over_week_counts(tasks, today=None):
    """7d windows by completed_at date: this = [today-6 .. today], last = [today-13 .. today-7]."""
    if today is None:
        today = now_utc().date()
    this_start = today - timedelta(days=6)
    last_start = today - timedelta(days=13)
    last_end = today - timedelta(days=7)
    this_n = last_n = 0
    for t in tasks:
        if not t.completed_at:
            continue
        d = t.completed_at.date()
        if this_start <= d <= today:
            this_n += 1
        elif last_start <= d <= last_end:
            last_n += 1
    return this_n, last_n

def best_hour_calc(db, user_id, now=None):
    """Last-30d focus minutes by started_at hour. Returns (best|None, total_minutes).
    best is None when total < 60 minutes."""
    if now is None:
        now = now_utc()
    cutoff = now - timedelta(days=30)
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user_id, FocusSession.status == "completed",
                                             FocusSession.mode.in_(FOCUS_LIKE)).all()
    per_hour = {h: 0 for h in range(24)}
    total_secs = 0
    for s in sessions:
        if not s.started_at or s.started_at < cutoff:
            continue
        secs = focus_secs_of(s)
        total_secs += secs
        per_hour[s.started_at.hour] += secs
    total_minutes = total_secs // 60
    if total_minutes < 60:
        return None, total_minutes
    peak_hour = max(range(24), key=lambda h: per_hour[h])  # earliest hour wins ties
    return {"hour": peak_hour, "minutes": per_hour[peak_hour] // 60}, total_minutes

def estimate_accuracy_calc(tasks):
    """Over completed tasks with estimated>=10 & actual>0.
    Returns (pct_int|None, avg_ratio|None, n). pct None when n<3."""
    ratios = []
    for t in tasks:
        if t.status != "completed":
            continue
        est = t.estimated_minutes or 0
        act = t.actual_minutes or 0
        if est >= 10 and act > 0:
            ratios.append(act / est)
    n = len(ratios)
    if n == 0:
        return None, None, 0
    avg = sum(ratios) / n
    pct = int(round(avg * 100)) if n >= 3 else None
    return pct, avg, n

# ---------- accountability evaluate ----------
def evaluate_accountability(db, user_id):
    now = now_utc()
    triggered = []
    checked_ids = set()
    rules = db.query(AccountabilityRule).filter(AccountabilityRule.user_id == user_id, AccountabilityRule.enabled == True).all()  # noqa
    for rule in rules:
        task = db.query(Task).filter(Task.id == rule.task_id, Task.user_id == user_id).first()
        if not task or not task.deadline:
            continue
        if task.status in ("completed", "cancelled"):
            continue
        checked_ids.add(task.id)
        grace = rule.grace_minutes or 0
        if not (task.deadline < now - timedelta(minutes=grace)):
            continue
        deadline_iso = fmt(task.deadline)
        key = f"acc:{rule.id}:{task.id}:{deadline_iso}"
        exists = db.query(ConsequenceLog).filter(ConsequenceLog.idempotency_key == key).first()
        if exists:
            continue
        xp_amount = rule.xp_amount or 0
        xp_deducted = xp_amount if rule.rule_type == "xp_deduction" else 0
        recovery = None
        if rule.rule_type == "recovery_task":
            recovery = Task(user_id=user_id, title=f"Recovery: {task.title}",
                            description=f"Recovery task for missed deadline: {task.title}",
                            priority=task.priority or "Medium", status="todo",
                            deadline=now + timedelta(days=1), tags=[], actual_minutes=0)
            db.add(recovery); db.flush()
        if rule.rule_type == "xp_deduction":
            message = f"You missed the deadline for '{task.title}'. {xp_deducted} XP deducted."
        elif rule.rule_type == "reflection":
            prompt_text = rule.challenge_text or "Write a short reflection on why this slipped and how you will prevent it."
            message = f"Reflection needed: you missed the deadline for '{task.title}'. {prompt_text}"
        elif rule.rule_type == "recovery_task":
            message = f"You missed the deadline for '{task.title}'. Recovery task created: Recovery: {task.title} (id {recovery.id}) due tomorrow."
        elif rule.rule_type == "focus_session":
            extra = f" {rule.challenge_text}" if rule.challenge_text else ""
            message = f"You missed the deadline for '{task.title}'. Complete a recovery focus session.{extra}".strip()
        elif rule.rule_type == "personal_challenge":
            challenge = rule.challenge_text or "Complete your personal challenge."
            message = f"Personal challenge: {challenge} — you missed the deadline for '{task.title}'."
        else:
            message = f"You missed the deadline for '{task.title}'."
        cons = ConsequenceLog(rule_id=rule.id, task_id=task.id, user_id=user_id, rule_type=rule.rule_type,
                              triggered_at=now, status="pending", message=message,
                              xp_deducted=xp_deducted, idempotency_key=key)
        db.add(cons)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        if rule.rule_type == "xp_deduction" and xp_amount:
            add_xp(db, user_id, -xp_amount, "accountability", f"acc_xp:{rule.id}:{task.id}:{deadline_iso}")
        db.add(Notification(user_id=user_id, message=message, kind="accountability", task_id=task.id))
        db.flush()
        triggered.append(ser_consequence(cons))
    db.commit()
    return triggered, len(checked_ids)

# ---------- schemas ----------
class RegisterIn(BaseModel):
    email: str
    password: str
    name: Optional[str] = None

class LoginIn(BaseModel):
    email: str
    password: str

class SubtaskIn(BaseModel):
    id: Optional[int] = None
    title: str
    completed: bool = False
    position: Optional[int] = None

class TaskIn(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    deadline: Optional[Any] = None
    start_date: Optional[Any] = None
    estimated_minutes: Optional[int] = None
    actual_minutes: Optional[int] = None
    category: Optional[Any] = None
    category_id: Optional[int] = None
    tags: Optional[List[Any]] = None
    recurrence: Optional[str] = None
    subtasks: Optional[List[SubtaskIn]] = None

class FocusIn(BaseModel):
    mode: str = "focus"
    duration_seconds: int
    task_id: Optional[int] = None

class RuleIn(BaseModel):
    task_id: Optional[int] = None
    rule_type: Optional[str] = None
    xp_amount: Optional[int] = None
    grace_minutes: Optional[int] = None
    challenge_text: Optional[str] = None
    enabled: Optional[bool] = None

class AckIn(BaseModel):
    note: Optional[str] = None

class GoalIn(BaseModel):
    title: Optional[str] = None
    kind: Optional[str] = None
    target: Optional[int] = None
    unit: Optional[str] = None
    progress: Optional[int] = None
    deadline: Optional[Any] = None

class ProgressIn(BaseModel):
    amount: int = 1

class HabitIn(BaseModel):
    title: Optional[str] = None
    frequency: Optional[str] = None

class CategoryIn(BaseModel):
    name: str
    color: Optional[str] = None

class FreezeApplyIn(BaseModel):
    date: str

class SettingsIn(BaseModel):
    quiet_start: Optional[str] = None
    quiet_end: Optional[str] = None
    notify_deadline_reminders: Optional[bool] = None
    notify_challenge_ready: Optional[bool] = None
    notify_streak_risk: Optional[bool] = None
    notify_mission_ready: Optional[bool] = None

# ---------- routes ----------
@app.get("/")
def root():
    return {"app": "LIFEOS", "version": "0.1.0"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/auth/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = (body.email or "").strip().lower()
    if "@" not in email or not body.password:
        raise HTTPException(status_code=422, detail="valid email and password required")
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="email already registered")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user); db.commit(); db.refresh(user)
    token = make_token(user)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email, "name": user.name}}

@app.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    email = (body.email or "").strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password or "", user.password_hash):
        raise HTTPException(status_code=401, detail="invalid credentials")
    token = make_token(user)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email, "name": user.name}}

@app.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    xp, lvl, _, _ = xp_meta(db, user.id)
    return {"id": user.id, "email": user.email, "name": user.name, "total_xp": xp, "level": lvl}

# tasks
@app.get("/tasks")
def list_tasks(status: Optional[str] = None, q: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Task).filter(Task.user_id == user.id)
    if status:
        query = query.filter(Task.status == status)
    tasks = query.all()
    if q:
        ql = q.lower()
        tasks = [t for t in tasks if ql in (t.title or "").lower() or ql in (t.description or "").lower()]
    # newest deadline first-ish: deadline desc, None last, then created desc
    def sort_key(t):
        return (t.deadline is not None, t.deadline or datetime.min, t.created_at or datetime.min)
    tasks.sort(key=sort_key, reverse=True)
    return [ser_task(db, t) for t in tasks]

@app.post("/tasks", status_code=201)
def create_task(body: TaskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.title or not body.title.strip():
        raise HTTPException(status_code=422, detail="title required")
    priority = body.priority or "Medium"
    status = body.status or "todo"
    if priority not in PRIORITIES:
        raise HTTPException(status_code=422, detail="invalid priority")
    if status not in STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    cat_id = resolve_category(db, user.id, body.category, body.category_id)
    task = Task(user_id=user.id, title=body.title.strip(), description=body.description,
                priority=priority, status=status, deadline=norm_dt(body.deadline),
                start_date=norm_dt(body.start_date), estimated_minutes=body.estimated_minutes,
                actual_minutes=body.actual_minutes or 0, category_id=cat_id,
                tags=body.tags or [], recurrence=body.recurrence,
                completed_at=now_utc() if status == "completed" else None)
    db.add(task); db.flush()
    if body.subtasks:
        for i, s in enumerate(body.subtasks):
            db.add(Subtask(task_id=task.id, user_id=user.id, title=s.title, completed=bool(s.completed), position=s.position if s.position is not None else i))
    db.commit(); db.refresh(task)
    return ser_task(db, task)

@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = get_own_task(db, user, task_id)
    fields = body.model_fields_set
    if "title" in fields and body.title is not None:
        task.title = body.title
    if "description" in fields:
        task.description = body.description
    if "priority" in fields and body.priority is not None:
        if body.priority not in PRIORITIES:
            raise HTTPException(status_code=422, detail="invalid priority")
        task.priority = body.priority
    if "status" in fields and body.status is not None:
        if body.status not in STATUSES:
            raise HTTPException(status_code=422, detail="invalid status")
        task.status = body.status
        if body.status == "completed" and not task.completed_at:
            task.completed_at = now_utc()
        elif body.status != "completed":
            task.completed_at = None
    if "deadline" in fields:
        task.deadline = norm_dt(body.deadline)
    if "start_date" in fields:
        task.start_date = norm_dt(body.start_date)
    if "estimated_minutes" in fields:
        task.estimated_minutes = body.estimated_minutes
    if "actual_minutes" in fields and body.actual_minutes is not None:
        task.actual_minutes = body.actual_minutes
    if "tags" in fields:
        task.tags = body.tags or []
    if "recurrence" in fields:
        task.recurrence = body.recurrence
    if "category" in fields or "category_id" in fields:
        task.category_id = resolve_category(db, user.id, body.category if "category" in fields else None,
                                            body.category_id if "category_id" in fields else None)
    task.updated_at = now_utc()
    if "subtasks" in fields and body.subtasks is not None:
        existing = {s.id: s for s in (task.subtasks or [])}
        keep_ids = set()
        for i, s_in in enumerate(body.subtasks):
            pos = s_in.position if s_in.position is not None else i
            if s_in.id is not None and s_in.id in existing:
                s = existing[s_in.id]
                s.title = s_in.title; s.completed = bool(s_in.completed); s.position = pos
                keep_ids.add(s.id)
            else:
                ns = Subtask(task_id=task.id, user_id=user.id, title=s_in.title, completed=bool(s_in.completed), position=pos)
                db.add(ns); db.flush(); keep_ids.add(ns.id)
        for sid, s in existing.items():
            if sid not in keep_ids:
                db.delete(s)
    db.commit(); db.refresh(task)
    return ser_task(db, task)

@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = get_own_task(db, user, task_id)
    db.delete(task); db.commit()
    return Response(status_code=204)

@app.post("/tasks/{task_id}/complete")
def complete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = get_own_task(db, user, task_id)
    now = now_utc()
    base = XP_BY_PRIORITY.get(task.priority or "Medium", 20)
    amount = base + (10 if task.deadline and task.deadline > now else 0)
    key = f"task_complete:{task.id}"
    awarded, leveled_up = award_xp(db, user.id, amount, "task_complete", key)
    if task.status != "completed" or not task.completed_at:
        task.status = "completed"; task.completed_at = now
    task.updated_at = now
    db.commit(); db.refresh(task)
    xp, lvl, _, _ = xp_meta(db, user.id)
    out = ser_task(db, task)
    out.update({"xp_awarded": awarded, "awarded_xp": awarded, "total_xp": xp, "level": lvl, "leveled_up": leveled_up})
    return out

@app.post("/tasks/{task_id}/uncomplete")
def uncomplete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = get_own_task(db, user, task_id)
    now = now_utc()
    awarded = 0
    leveled_up = False
    complete_tx = find_xp(db, user.id, f"task_complete:{task.id}")
    uncomplete_tx = find_xp(db, user.id, f"task_uncomplete:{task.id}")
    if complete_tx and not uncomplete_tx:
        awarded, leveled_up = award_xp(db, user.id, -complete_tx.amount, "task_uncomplete", f"task_uncomplete:{task.id}")
    task.status = "todo"; task.completed_at = None; task.updated_at = now
    db.commit(); db.refresh(task)
    xp, lvl, _, _ = xp_meta(db, user.id)
    out = ser_task(db, task)
    out.update({"xp_awarded": awarded, "awarded_xp": awarded, "total_xp": xp, "level": lvl, "leveled_up": leveled_up})
    return out

# categories (extra, harmless)
@app.get("/categories")
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cats = db.query(Category).filter(Category.user_id == user.id).all()
    return [{"id": c.id, "name": c.name, "color": c.color, "user_id": c.user_id} for c in cats]

@app.post("/categories", status_code=201)
def create_category(body: CategoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = Category(user_id=user.id, name=body.name.strip(), color=body.color)
    db.add(c); db.commit(); db.refresh(c)
    return {"id": c.id, "name": c.name, "color": c.color, "user_id": c.user_id}

@app.delete("/categories/{cid}", status_code=204)
def delete_category(cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = get_own(db, Category, user.id, cid, "category not found")
    db.delete(c); db.commit()
    return Response(status_code=204)

# focus sessions
@app.post("/focus-sessions", status_code=201)
def create_focus(body: FocusIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.mode not in FOCUS_MODES:
        raise HTTPException(status_code=422, detail="invalid mode")
    if not body.duration_seconds or body.duration_seconds <= 0:
        raise HTTPException(status_code=422, detail="duration_seconds must be positive")
    if body.task_id is not None:
        get_own_task(db, user, body.task_id)
    now = now_utc()
    s = FocusSession(user_id=user.id, task_id=body.task_id, mode=body.mode, duration_seconds=int(body.duration_seconds),
                     status="running", started_at=now, ends_at=now + timedelta(seconds=int(body.duration_seconds)),
                     accumulated_seconds=0, paused_at=None, segment_started_at=now, paused_seconds=0)
    db.add(s); db.commit(); db.refresh(s)
    return ser_focus(s, now)

@app.get("/focus-sessions")
def list_focus(active: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if active:
        s = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status.in_(["running", "paused"])).order_by(FocusSession.created_at.desc(), FocusSession.id.desc()).first()
        return ser_focus(s) if s else None
    rows = db.query(FocusSession).filter(FocusSession.user_id == user.id).order_by(FocusSession.created_at.desc(), FocusSession.id.desc()).limit(50).all()
    return [ser_focus(s) for s in rows]

def get_own_focus(db, user, sid):
    s = db.query(FocusSession).filter(FocusSession.id == sid, FocusSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="focus session not found")
    return s

@app.post("/focus-sessions/{sid}/pause")
def pause_focus(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_own_focus(db, user, sid)
    if s.status == "paused":
        return ser_focus(s)
    if s.status != "running":
        raise HTTPException(status_code=400, detail="session not running")
    now = now_utc()
    if s.segment_started_at:
        s.accumulated_seconds = (s.accumulated_seconds or 0) + int((now - s.segment_started_at).total_seconds())
        if s.accumulated_seconds > s.duration_seconds:
            s.accumulated_seconds = s.duration_seconds
    s.paused_at = now; s.segment_started_at = None; s.status = "paused"
    db.commit(); db.refresh(s)
    return ser_focus(s, now)

@app.post("/focus-sessions/{sid}/resume")
def resume_focus(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_own_focus(db, user, sid)
    if s.status == "running":
        return ser_focus(s)
    if s.status != "paused":
        raise HTTPException(status_code=400, detail="session not paused")
    now = now_utc()
    if s.paused_at:
        s.paused_seconds = (s.paused_seconds or 0) + int((now - s.paused_at).total_seconds())
    remaining = max(0, (s.duration_seconds or 0) - (s.accumulated_seconds or 0))
    s.ends_at = now + timedelta(seconds=remaining)
    s.segment_started_at = now; s.paused_at = None; s.status = "running"
    db.commit(); db.refresh(s)
    return ser_focus(s, now)

@app.post("/focus-sessions/{sid}/complete")
def complete_focus(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_own_focus(db, user, sid)
    if s.status == "completed":
        xp, lvl, _, _ = xp_meta(db, user.id)
        out = ser_focus(s)
        out.update({"xp_awarded": 0, "awarded_xp": 0, "total_xp": xp, "level": lvl, "leveled_up": False})
        return out
    if s.status == "cancelled":
        raise HTTPException(status_code=400, detail="session cancelled")
    now = now_utc()
    # Per api.md: elapsed = duration (capped)
    s.accumulated_seconds = s.duration_seconds or 0
    s.status = "completed"; s.ended_at = now; s.segment_started_at = None; s.paused_at = None
    if s.paused_at:
        pass
    # award + add minutes only on first completion (status transition handled above)
    elapsed = s.accumulated_seconds or 0
    awarded = 0
    leveled_up = False
    if s.mode in FOCUS_LIKE and elapsed >= 60:
        awarded, leveled_up = award_xp(db, user.id, 10, "focus_complete", f"focus:{s.id}")
    if s.task_id:
        t = db.query(Task).filter(Task.id == s.task_id, Task.user_id == user.id).first()
        if t:
            t.actual_minutes = (t.actual_minutes or 0) + (elapsed // 60)
            t.updated_at = now
    db.commit(); db.refresh(s)
    xp, lvl, _, _ = xp_meta(db, user.id)
    out = ser_focus(s, now)
    out.update({"xp_awarded": awarded, "awarded_xp": awarded, "total_xp": xp, "level": lvl, "leveled_up": leveled_up})
    return out

@app.post("/focus-sessions/{sid}/cancel")
def cancel_focus(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_own_focus(db, user, sid)
    if s.status == "cancelled":
        return ser_focus(s)
    if s.status == "completed":
        raise HTTPException(status_code=400, detail="session already completed")
    now = now_utc()
    s.accumulated_seconds = focus_elapsed(s, now)
    s.status = "cancelled"; s.ended_at = now; s.segment_started_at = None; s.paused_at = None
    db.commit(); db.refresh(s)
    return ser_focus(s, now)

# accountability
@app.get("/accountability/rules")
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(AccountabilityRule).filter(AccountabilityRule.user_id == user.id).all()
    return [ser_rule(r) for r in rows]

@app.post("/accountability/rules", status_code=201)
def create_rule(body: RuleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.task_id is None:
        raise HTTPException(status_code=422, detail="task_id required")
    get_own_task(db, user, body.task_id)
    rule_type = body.rule_type or "xp_deduction"
    if rule_type not in RULE_TYPES:
        raise HTTPException(status_code=422, detail="invalid rule_type")
    r = AccountabilityRule(user_id=user.id, task_id=body.task_id, rule_type=rule_type,
                           xp_amount=body.xp_amount if body.xp_amount is not None else 0,
                           grace_minutes=body.grace_minutes if body.grace_minutes is not None else 0,
                           challenge_text=body.challenge_text,
                           enabled=True if body.enabled is None else bool(body.enabled))
    db.add(r); db.commit(); db.refresh(r)
    return ser_rule(r)

@app.put("/accountability/rules/{rid}")
def update_rule(rid: int, body: RuleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_own(db, AccountabilityRule, user.id, rid, "rule not found")
    fields = body.model_fields_set
    if "task_id" in fields and body.task_id is not None:
        get_own_task(db, user, body.task_id); r.task_id = body.task_id
    if "rule_type" in fields and body.rule_type is not None:
        if body.rule_type not in RULE_TYPES:
            raise HTTPException(status_code=422, detail="invalid rule_type")
        r.rule_type = body.rule_type
    if "xp_amount" in fields and body.xp_amount is not None:
        r.xp_amount = body.xp_amount
    if "grace_minutes" in fields and body.grace_minutes is not None:
        r.grace_minutes = body.grace_minutes
    if "challenge_text" in fields:
        r.challenge_text = body.challenge_text
    if "enabled" in fields and body.enabled is not None:
        r.enabled = bool(body.enabled)
    db.commit(); db.refresh(r)
    return ser_rule(r)

@app.delete("/accountability/rules/{rid}", status_code=204)
def delete_rule(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_own(db, AccountabilityRule, user.id, rid, "rule not found")
    db.delete(r); db.commit()
    return Response(status_code=204)

@app.post("/accountability/evaluate")
def evaluate(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    triggered, checked = evaluate_accountability(db, user.id)
    return {"triggered": triggered, "checked_tasks": checked}

@app.get("/accountability/consequences")
def list_consequences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user.id).order_by(ConsequenceLog.triggered_at.desc(), ConsequenceLog.id.desc()).all()
    return [ser_consequence(c) for c in rows]

@app.post("/accountability/consequences/{cid}/acknowledge")
def ack_consequence(cid: int, body: AckIn = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(ConsequenceLog).filter(ConsequenceLog.id == cid, ConsequenceLog.user_id == user.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="consequence not found")
    c.status = "acknowledged"
    if body and body.note:
        c.note = body.note
    db.commit(); db.refresh(c)
    return ser_consequence(c)

# dashboard / analytics
@app.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        evaluate_accountability(db, user.id)
    except Exception:
        db.rollback()
    try:
        evaluate_notifications(db, user.id)
    except Exception:
        db.rollback()
    now = now_utc(); today = now.date()
    xp, lvl, to_next, prog = xp_meta(db, user.id)
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    today_total_set = {t.id for t in tasks if (t.created_at and t.created_at.date() == today) or (t.deadline and t.deadline.date() == today)}
    today_done = sum(1 for t in tasks if t.completed_at and t.completed_at.date() == today)
    productivity = round((today_done / len(today_total_set) * 100) if today_total_set else 0, 1)
    if productivity > 100:
        productivity = 100.0
    streak, _best_streak, _prod = streak_values(db, user.id, tasks, today)
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_today_secs = sum((s.accumulated_seconds or s.duration_seconds or 0) for s in sessions if s.ended_at and s.ended_at.date() == today)
    active = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status.in_(["running", "paused"])).order_by(FocusSession.created_at.desc(), FocusSession.id.desc()).first()
    upcoming = [t for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline >= now]
    upcoming.sort(key=lambda t: t.deadline)
    overdue = [t for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline < now]
    overdue.sort(key=lambda t: t.deadline)
    unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at == None).count()  # noqa
    weekly = weekly_stats(db, user.id, 7)
    breakdown = claimable_breakdown(db, user, today)
    return {
        "date": today.isoformat(), "total_xp": xp, "level": lvl, "xp_to_next_level": to_next,
        "level_progress": prog, "streak_days": streak, "productivity_score": productivity,
        "today": {"total": len(today_total_set), "done": today_done},
        "focus_minutes_today": focus_today_secs // 60,
        "active_focus_session": ser_focus(active, now) if active else None,
        "upcoming_deadlines": [ser_task(db, t) for t in upcoming[:5]],
        "overdue": [ser_task(db, t) for t in overdue],
        "notifications_unread": unread, "weekly": weekly,
        "achievements": achievements(db, user),
        "streak_freezes_available": available_freezes_count(db, user.id),
        "available_streak_freezes": available_freezes_count(db, user.id),
        "claimable_count": breakdown["count"],
        "streak_at_risk": bool(streak >= 2 and today_done == 0),
        "next_task": ser_next_task(db, next_task(db, user.id)),
    }

@app.get("/analytics")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        evaluate_accountability(db, user.id)
    except Exception:
        db.rollback()
    now = now_utc(); today = now.date()
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    non_cancelled = [t for t in tasks if t.status != "cancelled"]
    done_count = sum(1 for t in tasks if t.status == "completed")
    by_cat = {}
    for t in tasks:
        name = category_name(db, t) or "Uncategorized"
        entry = by_cat.setdefault(name, {"done": 0, "total": 0})
        entry["total"] += 1
        if t.status == "completed":
            entry["done"] += 1
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_by_hour = {str(h): 0 for h in range(24)}
    hour_secs = {h: 0 for h in range(24)}
    total_focus_secs = 0
    for s in sessions:
        secs = s.accumulated_seconds or s.duration_seconds or 0
        total_focus_secs += secs
        if s.started_at:
            hour_secs[s.started_at.hour] += secs
    for h in range(24):
        focus_by_hour[str(h)] = hour_secs[h] // 60
    heatmap = []
    comp_by_date = {}
    for t in tasks:
        if t.completed_at:
            d = t.completed_at.date(); comp_by_date[d] = comp_by_date.get(d, 0) + 1
    for offset in range(83, -1, -1):
        d = today - timedelta(days=offset)
        heatmap.append({"date": d.isoformat(), "count": comp_by_date.get(d, 0)})
    missed = db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user.id).count()
    completion_rate = round((done_count / len(non_cancelled) * 100) if non_cancelled else 0, 1)
    wow_this, wow_last = week_over_week_counts(tasks, today)
    delta_pct = None if wow_last == 0 else round((wow_this - wow_last) / wow_last * 100, 1)
    bh, _bh_total = best_hour_calc(db, user.id, now)
    est_pct, _avg_ratio, _est_n = estimate_accuracy_calc(tasks)
    return {
        "weekly": weekly_stats(db, user.id, 7),
        "category": {"done": done_count, "total": len(tasks), "by_category": by_cat},
        "focus_by_hour": focus_by_hour, "heatmap": heatmap,
        "totals": {"tasks_completed": done_count, "focus_minutes": total_focus_secs // 60,
                   "missed_deadlines": missed, "completion_rate": completion_rate},
        "week_over_week": {"this_completed": wow_this, "last_completed": wow_last, "delta_pct": delta_pct},
        "best_hour": bh,
        "estimate_accuracy_pct": est_pct,
        "completed_today": sum(1 for t in tasks if t.completed_at and t.completed_at.date() == today),
    }

# notifications
@app.get("/notifications")
def list_notifications(unread: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Notification).filter(Notification.user_id == user.id)
    if unread:
        q = q.filter(Notification.read_at == None)  # noqa
    rows = q.order_by(Notification.created_at.desc(), Notification.id.desc()).all()
    return [ser_notification(n) for n in rows]

@app.post("/notifications/read-all")
def read_all_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = now_utc()
    rows = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at == None).all()  # noqa
    for n in rows:
        n.read_at = now
    db.commit()
    return {"updated": len(rows)}

@app.post("/notifications/{nid}/read")
def read_notification(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == nid, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="notification not found")
    if not n.read_at:
        n.read_at = now_utc()
    db.commit(); db.refresh(n)
    return ser_notification(n)

@app.post("/notifications/evaluate")
def evaluate_notifications_route(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    created = evaluate_notifications(db, user.id)
    return {"created": len(created), "notifications": [ser_notification(n) for n in created]}

# notification settings
@app.get("/settings/notifications")
def get_notification_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_or_create_settings(db, user.id)
    db.commit()
    db.refresh(s)
    return ser_settings(s)

@app.put("/settings/notifications")
def put_notification_settings(body: SettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_or_create_settings(db, user.id)
    fields = body.model_fields_set
    if "quiet_start" in fields:
        if not body.quiet_start or not TIME_RE.match(body.quiet_start):
            raise HTTPException(status_code=400, detail="invalid quiet_start (expected HH:MM)")
        s.quiet_start = body.quiet_start
    if "quiet_end" in fields:
        if not body.quiet_end or not TIME_RE.match(body.quiet_end):
            raise HTTPException(status_code=400, detail="invalid quiet_end (expected HH:MM)")
        s.quiet_end = body.quiet_end
    if "notify_deadline_reminders" in fields and body.notify_deadline_reminders is not None:
        s.notify_deadline_reminders = bool(body.notify_deadline_reminders)
    if "notify_challenge_ready" in fields and body.notify_challenge_ready is not None:
        s.notify_challenge_ready = bool(body.notify_challenge_ready)
    if "notify_streak_risk" in fields and body.notify_streak_risk is not None:
        s.notify_streak_risk = bool(body.notify_streak_risk)
    if "notify_mission_ready" in fields and body.notify_mission_ready is not None:
        s.notify_mission_ready = bool(body.notify_mission_ready)
    db.commit()
    db.refresh(s)
    return ser_settings(s)

# goals
@app.get("/goals")
def list_goals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Goal).filter(Goal.user_id == user.id).all()
    return [ser_goal(g) for g in rows]

@app.post("/goals", status_code=201)
def create_goal(body: GoalIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.title or not body.title.strip():
        raise HTTPException(status_code=422, detail="title required")
    kind = body.kind or "long_term"
    if kind not in GOAL_KINDS:
        raise HTTPException(status_code=422, detail="invalid kind")
    g = Goal(user_id=user.id, title=body.title.strip(), kind=kind, target=body.target or 0,
             unit=body.unit, progress=body.progress or 0, deadline=norm_dt(body.deadline))
    db.add(g); db.commit(); db.refresh(g)
    return ser_goal(g)

@app.put("/goals/{gid}")
def update_goal(gid: int, body: GoalIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = get_own(db, Goal, user.id, gid, "goal not found")
    fields = body.model_fields_set
    if "title" in fields and body.title is not None:
        g.title = body.title
    if "kind" in fields and body.kind is not None:
        if body.kind not in GOAL_KINDS:
            raise HTTPException(status_code=422, detail="invalid kind")
        g.kind = body.kind
    if "target" in fields and body.target is not None:
        g.target = body.target
    if "unit" in fields:
        g.unit = body.unit
    if "progress" in fields and body.progress is not None:
        g.progress = body.progress
    if "deadline" in fields:
        g.deadline = norm_dt(body.deadline)
    db.commit(); db.refresh(g)
    return ser_goal(g)

@app.delete("/goals/{gid}", status_code=204)
def delete_goal(gid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = get_own(db, Goal, user.id, gid, "goal not found")
    db.delete(g); db.commit()
    return Response(status_code=204)

@app.post("/goals/{gid}/progress")
def goal_progress(gid: int, body: ProgressIn = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = get_own(db, Goal, user.id, gid, "goal not found")
    amt = body.amount if body and body.amount is not None else 1
    g.progress = (g.progress or 0) + int(amt)
    db.commit(); db.refresh(g)
    return ser_goal(g)

# habits
@app.get("/habits")
def list_habits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Habit).filter(Habit.user_id == user.id).all()
    return [ser_habit(db, h) for h in rows]

@app.post("/habits", status_code=201)
def create_habit(body: HabitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.title or not body.title.strip():
        raise HTTPException(status_code=422, detail="title required")
    h = Habit(user_id=user.id, title=body.title.strip(), frequency=body.frequency or "daily")
    db.add(h); db.commit(); db.refresh(h)
    return ser_habit(db, h)

@app.delete("/habits/{hid}", status_code=204)
def delete_habit(hid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    h = get_own(db, Habit, user.id, hid, "habit not found")
    db.delete(h); db.commit()
    return Response(status_code=204)

@app.post("/habits/{hid}/log")
def log_habit(hid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    h = get_own(db, Habit, user.id, hid, "habit not found")
    today = now_utc().date()
    dates = habit_dates(db, h.id)
    if today not in dates:
        db.add(HabitLog(habit_id=h.id, user_id=user.id, completed_at=now_utc()))
        db.commit(); db.refresh(h)
    return ser_habit(db, h)

# ---------- gamification v2 routes ----------
@app.get("/gamification/challenges")
def get_challenges(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = now_utc().date()
    metrics = today_metrics(db, user.id, today)
    out = []
    for tpl in picked_challenges(user.id, today):
        prog, completed = challenge_progress(tpl, metrics)
        out.append({"key": tpl["key"], "title": tpl["title"], "metric": tpl["metric"],
                    "target": tpl["target"], "progress": prog, "completed": bool(completed),
                    "claimed": challenge_claimed(db, user.id, today, tpl["key"]),
                    "xp_reward": tpl["xp_reward"]})
    return {"date": today.isoformat(), "challenges": out}

@app.post("/gamification/challenges/{key}/claim")
def claim_challenge(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tpl = CHALLENGE_BY_KEY.get(key)
    if not tpl:
        raise HTTPException(status_code=404, detail="challenge not found")
    today = now_utc().date()
    # already-claimed takes precedence (idempotent re-claim even if progress later drops)
    if challenge_claimed(db, user.id, today, key):
        return claim_response(db, user.id, 0, False, already=True, extra={"key": key, "date": today.isoformat()})
    picked_keys = {t["key"] for t in picked_challenges(user.id, today)}
    if key not in picked_keys:
        raise HTTPException(status_code=400, detail="challenge not available today")
    metrics = today_metrics(db, user.id, today)
    _prog, completed = challenge_progress(tpl, metrics)
    if not completed:
        raise HTTPException(status_code=400, detail="challenge not completed")
    awarded, leveled_up = award_xp(db, user.id, tpl["xp_reward"], "challenge",
                                   f"challenge:{user.id}:{today.isoformat()}:{key}")
    db.commit()
    return claim_response(db, user.id, awarded, leveled_up, already=False, extra={"key": key, "date": today.isoformat()})

@app.get("/gamification/missions")
def get_missions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws, we = week_range()
    mm = mission_metrics(db, user.id, ws, we)
    out = []
    for tpl in MISSION_TEMPLATES:
        prog, completed = mm[tpl["key"]]
        out.append({"key": tpl["key"], "title": tpl["title"], "target": tpl["target"],
                    "progress": prog, "completed": bool(completed),
                    "claimed": mission_claimed(db, user.id, ws, tpl["key"]),
                    "xp_reward": tpl["xp_reward"]})
    return {"week_start": ws.isoformat(), "week_end": we.isoformat(), "missions": out}

@app.post("/gamification/missions/{key}/claim")
def claim_mission(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tpl = MISSION_BY_KEY.get(key)
    if not tpl:
        raise HTTPException(status_code=404, detail="mission not found")
    ws, we = week_range()
    if mission_claimed(db, user.id, ws, key):
        return claim_response(db, user.id, 0, False, already=True,
                              extra={"key": key, "week_start": ws.isoformat(), "week_end": we.isoformat()})
    mm = mission_metrics(db, user.id, ws, we)
    _prog, completed = mm[key]
    if not completed:
        raise HTTPException(status_code=400, detail="mission not completed")
    awarded, leveled_up = award_xp(db, user.id, tpl["xp_reward"], "mission",
                                   f"mission:{user.id}:{ws.isoformat()}:{key}")
    db.commit()
    return claim_response(db, user.id, awarded, leveled_up, already=False,
                          extra={"key": key, "week_start": ws.isoformat(), "week_end": we.isoformat()})

@app.get("/achievements")
def list_achievements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return achievements(db, user)

@app.post("/achievements/{key}/claim")
def claim_achievement(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tpl = ACHIEVEMENT_BY_KEY.get(key)
    if not tpl:
        raise HTTPException(status_code=404, detail="achievement not found")
    current = {a["key"]: a for a in achievements(db, user)}
    item = current.get(key)
    if not item or not item["unlocked"]:
        # already-claimed check after unlocked: if claimed it was unlocked at claim time.
        # But a claimed-then-no-longer-unlocked achievement should still report already_claimed.
        if find_xp(db, user.id, f"achievement:{user.id}:{key}"):
            return claim_response(db, user.id, 0, False, already=True, extra={"key": key, "xp_reward": tpl["xp_reward"]})
        raise HTTPException(status_code=400, detail="achievement locked")
    if item["claimed"]:
        return claim_response(db, user.id, 0, False, already=True, extra={"key": key, "xp_reward": tpl["xp_reward"]})
    awarded, leveled_up = award_xp(db, user.id, tpl["xp_reward"], f"achievement:{key}",
                                   f"achievement:{user.id}:{key}")
    # seven_streak also grants exactly ONE streak freeze, once (guarded by tx existence above:
    # reaching here means no achievement tx existed, and award created it now).
    if awarded and key == "seven_streak":
        db.add(StreakFreeze(user_id=user.id, source="achievement:seven_streak", earned_at=now_utc(), used_for_date=None))
    db.commit()
    return claim_response(db, user.id, awarded, leveled_up, already=False, extra={"key": key, "xp_reward": tpl["xp_reward"]})

@app.get("/gamification/records")
def get_records(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = now_utc().date()
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    xp, lvl, _, _ = xp_meta(db, user.id)
    current, best, prod = streak_values(db, user.id, tasks, today)
    total_done = sum(1 for t in tasks if t.status == "completed")
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    total_focus = focus_minutes_for(db, user.id, sessions)
    # best_day by completed_at date count (earliest wins ties)
    comp_by_date = {}
    for t in tasks:
        if t.completed_at:
            d = t.completed_at.date(); comp_by_date[d] = comp_by_date.get(d, 0) + 1
    best_day = None
    for d in sorted(comp_by_date):
        if best_day is None or comp_by_date[d] > best_day["tasks_completed"]:
            best_day = {"date": d.isoformat(), "tasks_completed": comp_by_date[d]}
    # max_focus_day by ended_at date minutes (earliest wins ties)
    focus_by_date = {}
    for s in sessions:
        if s.ended_at:
            d = s.ended_at.date(); focus_by_date[d] = focus_by_date.get(d, 0) + focus_secs_of(s)
    max_focus_day = None
    for d in sorted(focus_by_date):
        mins = focus_by_date[d] // 60
        if max_focus_day is None or mins > max_focus_day["minutes"]:
            max_focus_day = {"date": d.isoformat(), "minutes": mins}
    perfect = len(perfect_day_dates(tasks, today))
    last30 = []
    for offset in range(29, -1, -1):
        d = today - timedelta(days=offset)
        last30.append({"date": d.isoformat(), "productive": d in prod})
    return {"current_streak": current, "best_streak": best, "total_xp": xp, "level": lvl,
            "total_tasks_completed": total_done, "total_focus_minutes": total_focus,
            "best_day": best_day, "max_focus_day": max_focus_day, "perfect_days": perfect,
            "last_30_days": last30}

@app.get("/gamification/streak-freezes")
def list_freezes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(StreakFreeze).filter(StreakFreeze.user_id == user.id).order_by(StreakFreeze.id.asc()).all()
    available = sum(1 for r in rows if parse_date_value(getattr(r, "used_for_date", None)) is None)
    return {"available": available, "freezes": [ser_freeze(r) for r in rows]}

@app.post("/gamification/streak-freezes/apply")
def apply_freeze(body: FreezeApplyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Earn rule MVP: only via seven_streak achievement claim (see claim_achievement).
    today = now_utc().date()
    target = parse_date_value(body.date) if body and body.date else None
    if target is None:
        raise HTTPException(status_code=400, detail="invalid date")
    if target >= today:
        raise HTTPException(status_code=400, detail="can only apply freeze to a past date")
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    if any(t.completed_at and t.completed_at.date() == target for t in tasks):
        raise HTTPException(status_code=400, detail="that day was already productive")
    if target in freeze_dates(db, user.id):
        raise HTTPException(status_code=400, detail="that day is already covered by a freeze")
    unused = db.query(StreakFreeze).filter(StreakFreeze.user_id == user.id).all()
    unused = [r for r in unused if parse_date_value(getattr(r, "used_for_date", None)) is None]
    if not unused:
        raise HTTPException(status_code=400, detail="no streak freezes available")
    unused.sort(key=lambda r: (r.earned_at or datetime.min, r.id))
    chosen = unused[0]
    chosen.used_for_date = target
    db.commit(); db.refresh(chosen)
    current, _best, _prod = streak_values(db, user.id, None, today)
    out = ser_freeze(chosen)
    out.update({"applied": True, "date": target.isoformat(), "available": len(unused) - 1,
                "streak_days": current, "current_streak": current})
    return out

@app.get("/gamification/rewards")
def list_rewards(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _xp, lvl, _, _ = xp_meta(db, user.id)
    owned_keys = {r.reward_key for r in db.query(UserReward).filter(UserReward.user_id == user.id).all()}
    out = []
    for r in REWARD_CATALOG:
        out.append({"key": r["key"], "title": r["title"], "kind": r["kind"], "unlock_level": r["unlock_level"],
                    "icon": r["icon"], "unlocked": lvl >= r["unlock_level"], "owned": r["key"] in owned_keys})
    return {"rewards": out}

@app.post("/gamification/rewards/{key}/claim")
def claim_reward(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = REWARD_BY_KEY.get(key)
    if not r:
        raise HTTPException(status_code=404, detail="reward not found")
    _xp, lvl, _, _ = xp_meta(db, user.id)
    if lvl < r["unlock_level"]:
        raise HTTPException(status_code=400, detail="reward locked by level")
    existing = db.query(UserReward).filter(UserReward.user_id == user.id, UserReward.reward_key == key).first()
    already = existing is not None
    if not existing:
        db.add(UserReward(user_id=user.id, reward_key=key, claimed_at=now_utc()))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            already = True
    return {"key": key, "title": r["title"], "kind": r["kind"], "unlock_level": r["unlock_level"],
            "icon": r["icon"], "unlocked": True, "owned": True, "already_owned": already, "claimed": True}

# ---------- coach (Phase 6+7) ----------
def _coach_action(label, kind, task_id=None, challenge_key=None, mission_key=None, achievement_key=None):
    return {"label": label, "kind": kind, "task_id": task_id, "challenge_key": challenge_key,
            "mission_key": mission_key, "achievement_key": achievement_key}

@app.get("/coach/insights")
def coach_insights(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rule-based coach (max 5, priority order: streak_risk -> overdue -> claimable ->
    focus_suggestion -> trend -> best_hour -> estimate_accuracy). Optional LLM
    summary when LIFEOS_AI_API_KEY is set; any failure falls back to rules only.
    Never calls the network when the key is absent."""
    now = now_utc()
    today = now.date()
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    nt = next_task(db, user.id)
    nt_task = nt.get("task")
    insights = []

    def add(kind, title, detail, severity, action):
        insights.append({"id": kind, "kind": kind, "title": title, "detail": detail,
                         "severity": severity, "action": action})

    # 1 streak_risk
    streak, _best, _prod = streak_values(db, user.id, tasks, today)
    today_done = sum(1 for t in tasks if t.completed_at and t.completed_at.date() == today)
    if streak >= 2 and today_done == 0 and nt_task is not None:
        add("streak_risk", "Streak at risk",
            f"Complete a task today to keep your {streak}-day streak alive.",
            "warning", _coach_action("Complete next task", "complete_task", task_id=nt_task.id))

    # 2 overdue
    overdue = [t for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline < now]
    overdue.sort(key=lambda t: (t.deadline, t.created_at or datetime.min, t.id))
    if overdue:
        oldest = overdue[0]
        if len(overdue) >= 3:
            action = _coach_action("Create recovery task", "create_recovery_task", task_id=oldest.id)
        else:
            focus_target = nt_task if nt_task is not None else oldest
            action = _coach_action("Start focus", "start_focus", task_id=focus_target.id)
        add("overdue", f"{len(overdue)} overdue task(s)",
            f"Oldest overdue: {oldest.title} (due {fmt(oldest.deadline)}).",
            "warning", action)

    # 3 claimable
    breakdown = claimable_breakdown(db, user, today)
    if breakdown["count"] > 0:
        if breakdown["challenge_key"]:
            action = _coach_action("Claim reward", "claim_challenge", challenge_key=breakdown["challenge_key"])
        elif breakdown["mission_key"]:
            action = _coach_action("Claim reward", "claim_mission", mission_key=breakdown["mission_key"])
        elif breakdown["achievement_key"]:
            action = _coach_action("Claim reward", "claim_achievement", achievement_key=breakdown["achievement_key"])
        else:
            action = _coach_action("View rewards", "open_achievements")
        add("claimable", f"{breakdown['count']} reward(s) ready to claim",
            "You have rewards waiting — claim them in one tap.",
            "good", action)

    # 4 focus_suggestion
    sessions_today = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed",
                                                   FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_today_minutes = sum(focus_secs_of(s) for s in sessions_today if s.ended_at and s.ended_at.date() == today) // 60
    pending_hc = [t for t in tasks if t.status in ("backlog", "todo", "in_progress") and (t.priority or "") in ("High", "Critical")]
    pending_hc.sort(key=lambda t: (t.deadline is None, t.deadline or datetime.min, t.created_at or datetime.min, t.id))
    if focus_today_minutes < 25 and len(pending_hc) >= 1:
        bt = pending_hc[0]
        add("focus_suggestion", "Time for a focus session",
            "Less than 25 minutes focused today — start with your high-priority task.",
            "info", _coach_action("Start focus", "start_focus", task_id=bt.id))

    # 5 trend (this 7d vs prior 7d by completed_at)
    wow_this, wow_last = week_over_week_counts(tasks, today)
    if wow_this + wow_last > 0 and not (wow_this > 0 and wow_last == 0):
        if wow_this < wow_last:
            add("trend", "Completions are dipping",
                f"{wow_this} tasks completed in the last 7 days vs {wow_last} before.",
                "warning", _coach_action(None, "none"))
        elif wow_this >= wow_last and wow_this > 0 and wow_last > 0:
            add("trend", "You're trending up",
                f"{wow_this} tasks completed in the last 7 days vs {wow_last} before.",
                "good", _coach_action(None, "none"))

    # 6 best_hour (last30d focus >= 120 min)
    bh, bh_total = best_hour_calc(db, user.id, now)
    if bh is not None and bh_total >= 120:
        add("best_hour", f"Best focus hour: {bh['hour']:02d}:00",
            f"You focused most around {bh['hour']:02d}:00 in the last 30 days ({bh['minutes']} min).",
            "info", _coach_action("Open tasks", "open_tasks"))

    # 7 estimate_accuracy
    _pct, avg_ratio, est_n = estimate_accuracy_calc(tasks)
    if est_n >= 3 and avg_ratio is not None:
        if avg_ratio > 1.5:
            add("estimate_accuracy", "You tend to under-estimate",
                f"Your tasks take about {avg_ratio:.1f}x the estimated time.",
                "warning", _coach_action("Open tasks", "open_tasks"))
        elif 0.8 <= avg_ratio <= 1.2:
            add("estimate_accuracy", "Estimates are accurate",
                f"Your actual time is about {avg_ratio:.1f}x your estimates.",
                "good", _coach_action("Open tasks", "open_tasks"))

    insights = insights[:5]

    summary = None
    generated_by = "rules"
    api_key = os.environ.get("LIFEOS_AI_API_KEY")
    if api_key:
        try:
            import httpx
            base = (os.environ.get("LIFEOS_AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
            model = os.environ.get("LIFEOS_AI_MODEL") or "gpt-4o-mini"
            payload = {
                "streak_days": streak,
                "completed_today": today_done,
                "overdue_count": len(overdue),
                "claimable_count": breakdown["count"],
                "focus_minutes_today": focus_today_minutes,
                "week_over_week": {"this_completed": wow_this, "last_completed": wow_last},
                "best_hour": bh,
                "estimate_accuracy_ratio": round(avg_ratio, 2) if avg_ratio is not None else None,
                "next_task_reason": nt.get("reason"),
                "insights": [i["title"] for i in insights],
            }
            resp = httpx.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model,
                      "messages": [
                          {"role": "system", "content": "You are a concise productivity coach. Reply with ONE short, friendly English sentence summarizing the user's day and suggesting the single best next action. No lists, no markdown."},
                          {"role": "user", "content": "User stats (JSON): " + json.dumps(payload)},
                      ],
                      "temperature": 0.3},
                timeout=float(os.environ.get("LIFEOS_AI_TIMEOUT") or "8"))
            resp.raise_for_status()
            text = ((resp.json() or {}).get("choices") or [{}])[0].get("message", {}).get("content") or ""
            text = str(text).strip()
            if text:
                summary = text
                generated_by = "llm"
        except Exception:
            summary = None
            generated_by = "rules"

    return {"insights": insights, "summary": summary, "generated_by": generated_by,
            "next_task": ser_next_task(db, nt)}

# export
@app.get("/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    cats = db.query(Category).filter(Category.user_id == user.id).all()
    goals = db.query(Goal).filter(Goal.user_id == user.id).all()
    habits = db.query(Habit).filter(Habit.user_id == user.id).all()
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id).all()
    rules = db.query(AccountabilityRule).filter(AccountabilityRule.user_id == user.id).all()
    cons = db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user.id).all()
    notifs = db.query(Notification).filter(Notification.user_id == user.id).all()
    xps = db.query(XPTransaction).filter(XPTransaction.user_id == user.id).all()
    # habit logs
    habit_logs = []
    for h in habits:
        for log in db.query(HabitLog).filter(HabitLog.habit_id == h.id).all():
            habit_logs.append({"id": log.id, "habit_id": log.habit_id, "completed_at": fmt(log.completed_at)})
    xp_total, lvl, _, _ = xp_meta(db, user.id)
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name, "created_at": fmt(user.created_at), "total_xp": xp_total, "level": lvl},
        "tasks": [ser_task(db, t) for t in tasks],
        "categories": [{"id": c.id, "name": c.name, "color": c.color} for c in cats],
        "goals": [ser_goal(g) for g in goals],
        "habits": [ser_habit(db, h) for h in habits],
        "habit_logs": habit_logs,
        "focus_sessions": [ser_focus(s) for s in sessions],
        "accountability_rules": [ser_rule(r) for r in rules],
        "consequences": [ser_consequence(c) for c in cons],
        "notifications": [ser_notification(n) for n in notifs],
        "xp_transactions": [{"id": x.id, "amount": x.amount, "reason": x.reason, "idempotency_key": x.idempotency_key, "created_at": fmt(x.created_at)} for x in xps],
    }
