from sqlalchemy import Column, Integer, String, Boolean, Date, DateTime, ForeignKey, JSON, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from .database import Base
import datetime


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    color = Column(String, nullable=True)


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(String, default="Medium")
    status = Column(String, default="todo")
    start_date = Column(DateTime, nullable=True)
    deadline = Column(DateTime, nullable=True)
    estimated_minutes = Column(Integer, nullable=True)
    actual_minutes = Column(Integer, default=0)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    tags = Column(JSON, default=list)
    recurrence = Column(String, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    subtasks = relationship("Subtask", backref="task", cascade="all, delete-orphan", order_by="Subtask.position")


class Subtask(Base):
    __tablename__ = "subtasks"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    title = Column(String, nullable=False)
    completed = Column(Boolean, default=False)
    position = Column(Integer, default=0)


class FocusSession(Base):
    __tablename__ = "focus_sessions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    mode = Column(String, default="focus")
    duration_seconds = Column(Integer, nullable=False)
    status = Column(String, default="running")
    started_at = Column(DateTime, default=utcnow)
    ends_at = Column(DateTime, nullable=True)
    accumulated_seconds = Column(Integer, default=0)
    paused_at = Column(DateTime, nullable=True)
    segment_started_at = Column(DateTime, nullable=True)
    paused_seconds = Column(Integer, default=0)
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Goal(Base):
    __tablename__ = "goals"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    kind = Column(String, default="long_term")
    target = Column(Integer, default=0)
    unit = Column(String, nullable=True)
    progress = Column(Integer, default=0)
    deadline = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Habit(Base):
    __tablename__ = "habits"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    frequency = Column(String, default="daily")
    created_at = Column(DateTime, default=utcnow)


class HabitLog(Base):
    __tablename__ = "habit_logs"
    id = Column(Integer, primary_key=True, index=True)
    habit_id = Column(Integer, ForeignKey("habits.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    completed_at = Column(DateTime, default=utcnow)


class AccountabilityRule(Base):
    __tablename__ = "accountability_rules"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    rule_type = Column(String, nullable=False)
    xp_amount = Column(Integer, default=0)
    grace_minutes = Column(Integer, default=0)
    challenge_text = Column(Text, nullable=True)
    enabled = Column(Boolean, default=True)


class ConsequenceLog(Base):
    __tablename__ = "consequence_logs"
    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(Integer, ForeignKey("accountability_rules.id"), nullable=False)
    task_id = Column(Integer, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    rule_type = Column(String, nullable=False)
    triggered_at = Column(DateTime, default=utcnow)
    status = Column(String, default="pending")
    message = Column(Text, nullable=True)
    xp_deducted = Column(Integer, default=0)
    idempotency_key = Column(String, unique=True, index=True, nullable=False)
    note = Column(Text, nullable=True)


class XPTransaction(Base):
    __tablename__ = "xp_transactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    reason = Column(String, nullable=False)
    idempotency_key = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class StreakFreeze(Base):
    __tablename__ = "streak_freezes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    source = Column(String, nullable=True)
    earned_at = Column(DateTime, default=utcnow)
    used_for_date = Column(Date, nullable=True)


class UserReward(Base):
    __tablename__ = "user_rewards"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    reward_key = Column(String, nullable=False)
    claimed_at = Column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "reward_key", name="uq_user_reward"),)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    message = Column(Text, nullable=True)
    kind = Column(String, default="info")
    task_id = Column(Integer, nullable=True)
    read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    dedupe_key = Column(Text, nullable=True, index=True)


class UserSettings(Base):
    __tablename__ = "user_settings"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True, unique=True, index=True, nullable=False)
    quiet_start = Column(String, default="23:00")
    quiet_end = Column(String, default="07:00")
    notify_deadline_reminders = Column(Boolean, default=True)
    notify_challenge_ready = Column(Boolean, default=True)
    notify_streak_risk = Column(Boolean, default=True)
    notify_mission_ready = Column(Boolean, default=True)
    last_seen_level = Column(Integer, default=1)
