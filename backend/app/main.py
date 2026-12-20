import os, math, hashlib, hmac, secrets, datetime as dtmod
from datetime import datetime, timedelta, timezone, date
from typing import Optional, Any, List

import jwt
from fastapi import FastAPI, Depends, HTTPException, Header, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import (User, Category, Task, Subtask, FocusSession, Goal, Habit, HabitLog,
                     AccountabilityRule, ConsequenceLog, XPTransaction, Notification, utcnow)

Base.metadata.create_all(bind=engine)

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
            "read_at": fmt(n.read_at), "read": n.read_at is not None, "created_at": fmt(n.created_at), "user_id": n.user_id}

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

def achievements(db, user):
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    tasks_completed = sum(1 for t in tasks if t.status == "completed")
    xp = total_xp(db, user.id)
    xp_today = db.query(func.coalesce(func.sum(XPTransaction.amount), 0)).filter(
        XPTransaction.user_id == user.id, func.date(XPTransaction.created_at) == now_utc().date().isoformat()).scalar()
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_minutes = sum((s.accumulated_seconds or s.duration_seconds or 0) for s in sessions) // 60
    comp_dates = {t.completed_at.date() for t in tasks if t.completed_at}
    streak = streak_from_dates(comp_dates)
    seven_ago = now_utc() - timedelta(days=7)
    recent_conseq = db.query(ConsequenceLog).filter(ConsequenceLog.user_id == user.id, ConsequenceLog.triggered_at >= seven_ago).count()
    recent_completed = sum(1 for t in tasks if t.completed_at and t.completed_at >= seven_ago)
    defs = [
        ("first_task", "First Task", "Complete your first task", tasks_completed >= 1, "trophy"),
        ("five_tasks", "Five Tasks", "Complete 5 tasks", tasks_completed >= 5, "target"),
        ("daily_goal", "Daily Goal", "Earn 100 XP in a day", int(xp_today or 0) >= 100, "sun"),
        ("seven_streak", "7-Day Streak", "Maintain a 7-day streak", streak >= 7, "flame"),
        ("hundred_xp", "100 XP", "Reach 100 total XP", xp >= 100, "star"),
        ("focus_60", "Focus 60", "Focus for 60 minutes total", focus_minutes >= 60, "timer"),
        ("focus_600", "Focus 600", "Focus for 600 minutes total", focus_minutes >= 600, "timer"),
        ("no_miss_week", "No Miss Week", "No missed deadlines this week with a completion", recent_completed >= 1 and recent_conseq == 0, "shield"),
    ]
    return [{"key": k, "name": n, "description": d, "unlocked": bool(u), "icon_name": icon} for k, n, d, u, icon in defs]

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
    existing = find_xp(db, user.id, key)
    awarded = 0
    if not existing:
        tx = add_xp(db, user.id, amount, "task_complete", key)
        awarded = amount if tx else 0
    if task.status != "completed" or not task.completed_at:
        task.status = "completed"; task.completed_at = now
    task.updated_at = now
    db.commit(); db.refresh(task)
    xp, lvl, _, _ = xp_meta(db, user.id)
    out = ser_task(db, task)
    out.update({"xp_awarded": awarded, "awarded_xp": awarded, "total_xp": xp, "level": lvl})
    return out

@app.post("/tasks/{task_id}/uncomplete")
def uncomplete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = get_own_task(db, user, task_id)
    now = now_utc()
    awarded = 0
    complete_tx = find_xp(db, user.id, f"task_complete:{task.id}")
    uncomplete_tx = find_xp(db, user.id, f"task_uncomplete:{task.id}")
    if complete_tx and not uncomplete_tx:
        tx = add_xp(db, user.id, -complete_tx.amount, "task_uncomplete", f"task_uncomplete:{task.id}")
        if tx:
            awarded = -complete_tx.amount
    task.status = "todo"; task.completed_at = None; task.updated_at = now
    db.commit(); db.refresh(task)
    xp, lvl, _, _ = xp_meta(db, user.id)
    out = ser_task(db, task)
    out.update({"xp_awarded": awarded, "awarded_xp": awarded, "total_xp": xp, "level": lvl})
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
        return ser_focus(s)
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
    if s.mode in FOCUS_LIKE and elapsed >= 60:
        add_xp(db, user.id, 10, "focus_complete", f"focus:{s.id}")
    if s.task_id:
        t = db.query(Task).filter(Task.id == s.task_id, Task.user_id == user.id).first()
        if t:
            t.actual_minutes = (t.actual_minutes or 0) + (elapsed // 60)
            t.updated_at = now
    db.commit(); db.refresh(s)
    return ser_focus(s, now)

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
    now = now_utc(); today = now.date()
    xp, lvl, to_next, prog = xp_meta(db, user.id)
    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    today_total_set = {t.id for t in tasks if (t.created_at and t.created_at.date() == today) or (t.deadline and t.deadline.date() == today)}
    today_done = sum(1 for t in tasks if t.completed_at and t.completed_at.date() == today)
    productivity = round((today_done / len(today_total_set) * 100) if today_total_set else 0, 1)
    if productivity > 100:
        productivity = 100.0
    comp_dates = {t.completed_at.date() for t in tasks if t.completed_at}
    streak = streak_from_dates(comp_dates, today)
    sessions = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status == "completed", FocusSession.mode.in_(FOCUS_LIKE)).all()
    focus_today_secs = sum((s.accumulated_seconds or s.duration_seconds or 0) for s in sessions if s.ended_at and s.ended_at.date() == today)
    active = db.query(FocusSession).filter(FocusSession.user_id == user.id, FocusSession.status.in_(["running", "paused"])).order_by(FocusSession.created_at.desc(), FocusSession.id.desc()).first()
    upcoming = [t for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline >= now]
    upcoming.sort(key=lambda t: t.deadline)
    overdue = [t for t in tasks if t.status not in ("completed", "cancelled") and t.deadline and t.deadline < now]
    overdue.sort(key=lambda t: t.deadline)
    unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at == None).count()  # noqa
    weekly = weekly_stats(db, user.id, 7)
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
    return {
        "weekly": weekly_stats(db, user.id, 7),
        "category": {"done": done_count, "total": len(tasks), "by_category": by_cat},
        "focus_by_hour": focus_by_hour, "heatmap": heatmap,
        "totals": {"tasks_completed": done_count, "focus_minutes": total_focus_secs // 60,
                   "missed_deadlines": missed, "completion_rate": completion_rate},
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
