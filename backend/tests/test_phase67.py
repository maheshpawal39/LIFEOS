import datetime as dtmod
from datetime import datetime, timedelta, timezone

import pytest

from app.database import SessionLocal
from app.models import Task, XPTransaction


def utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_utc():
    return utcnow_naive().date()


def iso(delta_days=0, delta_minutes=0):
    return (datetime.now(timezone.utc) + timedelta(days=delta_days, minutes=delta_minutes)).isoformat().replace("+00:00", "Z")


def my_id(client, auth):
    return client.get("/auth/me", headers=auth).json()["id"]


def make_task(client, auth, title="T", priority="Low", deadline=None, status=None):
    body = {"title": title, "priority": priority}
    if deadline:
        body["deadline"] = deadline
    if status:
        body["status"] = status
    r = client.post("/tasks", headers=auth, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def complete(client, auth, tid):
    r = client.post(f"/tasks/{tid}/complete", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def insert_xp(user_id, amount, key, when=None):
    db = SessionLocal()
    try:
        db.add(XPTransaction(user_id=user_id, amount=amount, reason="test_seed",
                             idempotency_key=key, created_at=when or utcnow_naive()))
        db.commit()
    finally:
        db.close()


def insert_task(user_id, title="seed", days_ago=0, priority="Medium", status="completed",
                estimated=None, actual=0, deadline_days_ago=None):
    db = SessionLocal()
    try:
        now = utcnow_naive()
        t = Task(user_id=user_id, title=title, priority=priority, status=status,
                 completed_at=(now - timedelta(days=days_ago)) if status == "completed" else None,
                 created_at=now - timedelta(days=days_ago),
                 deadline=(now - timedelta(days=deadline_days_ago)) if deadline_days_ago is not None else None,
                 estimated_minutes=estimated, actual_minutes=actual, tags=[])
        db.add(t); db.commit(); db.refresh(t)
        return t.id
    finally:
        db.close()


def never_quiet(client, auth):
    r = client.put("/settings/notifications", headers=auth, json={"quiet_start": "00:00", "quiet_end": "00:00"})
    assert r.status_code == 200, r.text


def quiet_covering_now():
    now = datetime.now(timezone.utc)
    return (now - timedelta(hours=1)).strftime("%H:%M"), (now + timedelta(hours=1)).strftime("%H:%M")


def complete_picked_setup(client, auth):
    """Complete 3 tasks (1 High w/ future deadline) + a 25-min focus session:
    guarantees >=1 picked challenge completed regardless of the day's picks."""
    t = make_task(client, auth, "C0", "High", deadline=iso(delta_minutes=120))
    complete(client, auth, t["id"])
    for i in range(2):
        t = make_task(client, auth, f"C{i + 1}", "Low")
        complete(client, auth, t["id"])
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 1500}).json()
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    return client.get("/gamification/challenges", headers=auth).json()["challenges"]


def notif_kinds(client, auth):
    rows = client.get("/notifications", headers=auth).json()
    return rows, [n["kind"] for n in rows]


# ---------- settings ----------
def test_settings_defaults_put_persist_and_invalid_time(client, auth):
    assert client.get("/settings/notifications").status_code == 401
    r = client.get("/settings/notifications", headers=auth)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["quiet_start"] == "23:00" and s["quiet_end"] == "07:00"
    assert s["notify_deadline_reminders"] is True and s["notify_challenge_ready"] is True
    assert s["notify_streak_risk"] is True and s["notify_mission_ready"] is True
    assert s["last_seen_level"] == 1
    # partial PUT persists, untouched fields stay default
    r2 = client.put("/settings/notifications", headers=auth,
                    json={"quiet_start": "22:30", "notify_challenge_ready": False})
    assert r2.status_code == 200, r2.text
    b = r2.json()
    assert b["quiet_start"] == "22:30" and b["notify_challenge_ready"] is False
    assert b["quiet_end"] == "07:00" and b["notify_streak_risk"] is True
    s2 = client.get("/settings/notifications", headers=auth).json()
    assert s2["quiet_start"] == "22:30" and s2["notify_challenge_ready"] is False
    r3 = client.put("/settings/notifications", headers=auth, json={"quiet_end": "06:15", "notify_streak_risk": False})
    assert r3.status_code == 200 and r3.json()["quiet_end"] == "06:15" and r3.json()["notify_streak_risk"] is False
    # invalid HH:MM -> 400
    for bad in ["24:00", "9:00", "23:60", "abc", "12:5", ""]:
        rr = client.put("/settings/notifications", headers=auth, json={"quiet_start": bad})
        assert rr.status_code == 400, (bad, rr.text)
    rr = client.put("/settings/notifications", headers=auth, json={"quiet_end": "25:00"})
    assert rr.status_code == 400
    # failed PUTs did not clobber stored values
    assert client.get("/settings/notifications", headers=auth).json()["quiet_start"] == "22:30"


# ---------- notification engine ----------
def test_quiet_hours_suppress_evaluate(client, auth):
    picked = complete_picked_setup(client, auth)
    ready = [c for c in picked if c["completed"] and not c["claimed"]]
    assert ready, picked
    qs, qe = quiet_covering_now()
    r = client.put("/settings/notifications", headers=auth, json={"quiet_start": qs, "quiet_end": qe})
    assert r.status_code == 200, r.text
    ev = client.post("/notifications/evaluate", headers=auth)
    assert ev.status_code == 200, ev.text
    assert ev.json()["created"] == 0
    _rows, kinds = notif_kinds(client, auth)
    assert "challenge_ready" not in kinds
    # leaving quiet hours -> the same ready challenge now notifies (suppression, not loss)
    never_quiet(client, auth)
    ev2 = client.post("/notifications/evaluate", headers=auth).json()
    assert "challenge_ready" in [n["kind"] for n in ev2["notifications"]]


def test_nonquiet_challenge_ready_dedupe_once(client, auth):
    uid = my_id(client, auth)
    never_quiet(client, auth)
    picked = complete_picked_setup(client, auth)
    ready = [c for c in picked if c["completed"] and not c["claimed"]]
    assert ready, picked
    ev1 = client.post("/notifications/evaluate", headers=auth).json()
    assert ev1["created"] >= 1
    cr = [n for n in ev1["notifications"] if n["kind"] == "challenge_ready"]
    assert cr, ev1
    first = cr[0]
    assert first["dedupe_key"].startswith(f"user:{uid}:")
    assert f"challenge_ready:{today_utc().isoformat()}:" in first["dedupe_key"]
    key = first["dedupe_key"].rsplit(":", 1)[-1]
    tpl = next(c for c in ready if c["key"] == key)
    assert tpl["title"] in first["message"] and str(tpl["xp_reward"]) in first["message"]
    ev2 = client.post("/notifications/evaluate", headers=auth).json()
    assert not [n for n in ev2["notifications"] if n["kind"] == "challenge_ready"]
    assert ev2["created"] == 0


def test_pref_off_suppresses_challenge_ready(client, auth):
    never_quiet(client, auth)
    r = client.put("/settings/notifications", headers=auth, json={"notify_challenge_ready": False})
    assert r.status_code == 200 and r.json()["notify_challenge_ready"] is False
    picked = complete_picked_setup(client, auth)
    assert [c for c in picked if c["completed"] and not c["claimed"]]
    ev = client.post("/notifications/evaluate", headers=auth).json()
    assert not [n for n in ev["notifications"] if n["kind"] == "challenge_ready"]
    _rows, kinds = notif_kinds(client, auth)
    assert "challenge_ready" not in kinds


def test_mission_ready_notification_dedupe(client, auth):
    uid = my_id(client, auth)
    never_quiet(client, auth)
    for i in range(15):
        insert_task(uid, f"M{i}", days_ago=0)
    today = today_utc()
    monday = today - timedelta(days=today.weekday())
    ev1 = client.post("/notifications/evaluate", headers=auth).json()
    mr = [n for n in ev1["notifications"] if n["kind"] == "mission_ready"]
    assert mr, ev1
    assert any(n["dedupe_key"] == f"user:{uid}:mission_ready:{monday.isoformat()}:week_tasks_15" for n in mr)
    ev2 = client.post("/notifications/evaluate", headers=auth).json()
    assert not [n for n in ev2["notifications"] if n["kind"] == "mission_ready"]


def test_deadline_soon_notification(client, auth):
    uid = my_id(client, auth)
    never_quiet(client, auth)
    t = make_task(client, auth, "SoonTask", "Medium", deadline=iso(delta_minutes=60))
    ev1 = client.post("/notifications/evaluate", headers=auth).json()
    ds = [n for n in ev1["notifications"] if n["kind"] == "deadline_soon" and n["task_id"] == t["id"]]
    assert ds, ev1
    assert ds[0]["dedupe_key"].startswith(f"user:{uid}:deadline_soon:{t['id']}:")
    assert t["title"] in ds[0]["message"]
    ev2 = client.post("/notifications/evaluate", headers=auth).json()
    assert not [n for n in ev2["notifications"] if n["kind"] == "deadline_soon"]


def test_level_up_notification_flow(client, auth):
    uid = my_id(client, auth)
    never_quiet(client, auth)
    dash0 = client.get("/dashboard", headers=auth).json()  # baseline at L1
    assert dash0["level"] == 1
    _rows, kinds0 = notif_kinds(client, auth)
    assert "level_up" not in kinds0
    assert client.get("/settings/notifications", headers=auth).json()["last_seen_level"] == 1
    insert_xp(uid, 100, "test_seed_lvl100")  # crosses to L2
    dash1 = client.get("/dashboard", headers=auth).json()
    assert dash1["level"] == 2
    rows, kinds = notif_kinds(client, auth)
    lu = [n for n in rows if n["kind"] == "level_up"]
    assert len(lu) == 1
    assert lu[0]["dedupe_key"] == f"user:{uid}:level_up:2"
    assert client.get("/settings/notifications", headers=auth).json()["last_seen_level"] == 2
    client.get("/dashboard", headers=auth)  # third dashboard: no duplicate
    _rows2, kinds2 = notif_kinds(client, auth)
    assert kinds2.count("level_up") == 1


def test_streak_risk_branch_by_current_utc_hour(client, auth):
    uid = my_id(client, auth)
    never_quiet(client, auth)
    for d in (2, 1):  # streak 2 ending yesterday, nothing completed today
        insert_task(uid, f"S{d}", days_ago=d)
    hour = datetime.now(timezone.utc).hour
    ev = client.post("/notifications/evaluate", headers=auth).json()
    sr = [n for n in ev["notifications"] if n["kind"] == "streak_risk"]
    if hour >= 17:
        assert sr, ev
        assert sr[0]["dedupe_key"] == f"user:{uid}:streak_risk:{today_utc().isoformat()}"
        ev2 = client.post("/notifications/evaluate", headers=auth).json()
        assert not [n for n in ev2["notifications"] if n["kind"] == "streak_risk"]
    else:
        assert not sr, ev
        _rows, kinds = notif_kinds(client, auth)
        assert "streak_risk" not in kinds


# ---------- dashboard additions ----------
def test_dashboard_new_fields_shape_and_next_task(client, auth):
    uid = my_id(client, auth)
    dash = client.get("/dashboard", headers=auth).json()
    assert isinstance(dash["claimable_count"], int) and dash["claimable_count"] == 0
    assert dash["streak_at_risk"] is False
    assert dash["next_task"] == {"task": None, "reason": "No upcoming tasks"}
    # streak 2 (yesterday + day before), nothing today -> at risk
    for d in (2, 1):
        insert_task(uid, f"S{d}", days_ago=d)
    dash2 = client.get("/dashboard", headers=auth).json()
    assert dash2["streak_days"] == 2 and dash2["streak_at_risk"] is True
    # next_task tier 1: in_progress beats overdue todo
    make_task(client, auth, "OverdueTodo", "Low", deadline=iso(delta_days=-1))
    inprog = make_task(client, auth, "InProg", "Medium", deadline=iso(delta_days=1), status="in_progress")
    dash3 = client.get("/dashboard", headers=auth).json()
    assert dash3["next_task"]["reason"] == "In progress"
    assert dash3["next_task"]["task"]["id"] == inprog["id"]


def test_dashboard_claimable_count_after_setup(client, auth):
    never_quiet(client, auth)
    picked = complete_picked_setup(client, auth)
    assert [c for c in picked if c["completed"] and not c["claimed"]]
    dash = client.get("/dashboard", headers=auth).json()
    assert isinstance(dash["claimable_count"], int) and dash["claimable_count"] >= 1
    assert isinstance(dash["streak_at_risk"], bool)
    assert set(dash["next_task"].keys()) == {"task", "reason"}
    assert dash["streak_at_risk"] is False  # tasks completed today


# ---------- coach ----------
def test_coach_overdue_scenario(client, auth, monkeypatch):
    monkeypatch.delenv("LIFEOS_AI_API_KEY", raising=False)
    oldest = make_task(client, auth, "Oldest", "Low", deadline=iso(delta_days=-3))
    make_task(client, auth, "Mid", "Low", deadline=iso(delta_days=-2))
    make_task(client, auth, "Newer", "Low", deadline=iso(delta_days=-1))
    make_task(client, auth, "Future", "Low", deadline=iso(delta_days=2))
    coach = client.get("/coach/insights", headers=auth).json()
    assert coach["generated_by"] == "rules" and coach["summary"] is None
    assert len(coach["insights"]) <= 5
    for ins in coach["insights"]:
        assert set(ins["action"].keys()) == {"label", "kind", "task_id", "challenge_key", "mission_key", "achievement_key"}
        assert ins["severity"] in ("warning", "good", "info")
    ov = [i for i in coach["insights"] if i["kind"] == "overdue"]
    assert ov and ov[0]["severity"] == "warning"
    assert ov[0]["action"]["kind"] == "create_recovery_task"
    assert ov[0]["action"]["task_id"] == oldest["id"]
    assert coach["next_task"]["task"]["id"] == oldest["id"]
    assert coach["next_task"]["reason"] == "Overdue"


def test_coach_claimable_and_focus_suggestion(client, auth, auth2, monkeypatch):
    monkeypatch.delenv("LIFEOS_AI_API_KEY", raising=False)
    never_quiet(client, auth)
    picked = complete_picked_setup(client, auth)
    ready_keys = {c["key"] for c in picked if c["completed"] and not c["claimed"]}
    assert ready_keys
    coach = client.get("/coach/insights", headers=auth).json()
    cl = [i for i in coach["insights"] if i["kind"] == "claimable"]
    assert cl and cl[0]["severity"] == "good"
    assert cl[0]["action"]["kind"] == "claim_challenge"
    assert cl[0]["action"]["challenge_key"] in ready_keys
    # second user: pending High task, no focus today -> focus_suggestion fires
    ht = make_task(client, auth2, "HighPending", "High", deadline=iso(delta_days=1))
    coach2 = client.get("/coach/insights", headers=auth2).json()
    fs = [i for i in coach2["insights"] if i["kind"] == "focus_suggestion"]
    assert fs and fs[0]["severity"] == "info"
    assert fs[0]["action"]["kind"] == "start_focus" and fs[0]["action"]["task_id"] == ht["id"]
    assert not [i for i in coach2["insights"] if i["kind"] == "streak_risk"]


def test_coach_llm_fallback_and_success(client, auth, monkeypatch):
    import httpx

    class FakeResp:
        def __init__(self, text=None):
            self._text = text

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": self._text}}]} if self._text else {}

    monkeypatch.setenv("LIFEOS_AI_API_KEY", "test-key")
    monkeypatch.setenv("LIFEOS_AI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.delenv("LIFEOS_AI_MODEL", raising=False)

    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(httpx, "post", boom)
    coach = client.get("/coach/insights", headers=auth).json()
    assert coach["generated_by"] == "rules" and coach["summary"] is None
    assert isinstance(coach["insights"], list)

    def ok(*a, **k):
        return FakeResp("Great start — complete your next task to keep momentum.")

    monkeypatch.setattr(httpx, "post", ok)
    coach2 = client.get("/coach/insights", headers=auth).json()
    assert coach2["generated_by"] == "llm"
    assert coach2["summary"] == "Great start — complete your next task to keep momentum."


# ---------- analytics additions ----------
def test_analytics_new_fields(client, auth):
    uid = my_id(client, auth)
    an = client.get("/analytics", headers=auth).json()
    wow = an["week_over_week"]
    assert set(wow.keys()) == {"this_completed", "last_completed", "delta_pct"}
    assert isinstance(wow["this_completed"], int) and isinstance(wow["last_completed"], int)
    assert wow["delta_pct"] is None  # last == 0
    assert an["best_hour"] is None
    assert an["estimate_accuracy_pct"] is None
    assert an["completed_today"] == 0
    # estimate accuracy: 3 completed tasks estimated 60 actual 120 -> ratio 2.0 -> 200%
    for i in range(3):
        insert_task(uid, f"E{i}", days_ago=0, estimated=60, actual=120)
    insert_task(uid, "LastWeek", days_ago=8, estimated=None, actual=0)
    an2 = client.get("/analytics", headers=auth).json()
    assert an2["estimate_accuracy_pct"] == 200
    assert an2["completed_today"] == 3
    wow2 = an2["week_over_week"]
    assert wow2["this_completed"] >= 3 and wow2["last_completed"] >= 1
    assert isinstance(wow2["delta_pct"], (int, float))
    # best hour: 75-minute completed focus session today
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 4500}).json()
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    an3 = client.get("/analytics", headers=auth).json()
    assert an3["best_hour"] is not None
    assert 0 <= an3["best_hour"]["hour"] <= 23 and an3["best_hour"]["minutes"] >= 60
    # old fields still present
    assert len(an3["heatmap"]) == 84 and len(an3["focus_by_hour"]) == 24
