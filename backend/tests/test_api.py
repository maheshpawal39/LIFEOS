import datetime as dtmod
from datetime import datetime, timedelta, timezone

from conftest import register


def now_iso(delta_minutes=0):
    return (datetime.now(timezone.utc) + timedelta(minutes=delta_minutes)).isoformat().replace("+00:00", "Z")


def test_health_and_root(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").json() == {"app": "LIFEOS", "version": "0.1.0"}


def test_register_login_me(client):
    r = client.post("/auth/register", json={"email": "x@test.com", "password": "pw123456", "name": "X"})
    assert r.status_code == 201
    tok = r.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    me = client.get("/auth/me", headers=h)
    assert me.status_code == 200
    assert me.json()["email"] == "x@test.com" and me.json()["level"] == 1 and me.json()["total_xp"] == 0
    # login ok + wrong
    assert client.post("/auth/login", json={"email": "x@test.com", "password": "pw123456"}).status_code == 200
    assert client.post("/auth/login", json={"email": "x@test.com", "password": "wrong"}).status_code == 401
    # unauth
    assert client.get("/auth/me").status_code == 401


def test_task_crud_subtasks_search(client, auth):
    r = client.post("/tasks", headers=auth, json={
        "title": "Write report", "priority": "High", "deadline": now_iso(60),
        "subtasks": [{"title": "draft"}, {"title": "review"}]})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "todo" and len(t["subtasks"]) == 2
    tid = t["id"]
    # search + status filter
    assert len(client.get("/tasks?q=report", headers=auth).json()) == 1
    assert len(client.get("/tasks?q=nope", headers=auth).json()) == 0
    assert len(client.get("/tasks?status=todo", headers=auth).json()) == 1
    assert len(client.get("/tasks?status=completed", headers=auth).json()) == 0
    # PUT subtask upsert: keep first, update title, add new, drop second
    first = t["subtasks"][0]
    r2 = client.put(f"/tasks/{tid}", headers=auth, json={
        "title": "Write report v2", "priority": "Critical",
        "subtasks": [{"id": first["id"], "title": "draft done", "completed": True}, {"title": "new sub"}]})
    assert r2.status_code == 200, r2.text
    subs = r2.json()["subtasks"]
    assert len(subs) == 2 and subs[0]["title"] == "draft done" and subs[0]["completed"] is True
    assert any(s["title"] == "new sub" for s in subs)
    # delete
    assert client.delete(f"/tasks/{tid}", headers=auth).status_code == 204
    assert client.get("/tasks", headers=auth).json() == []


def test_complete_twice_xp_once(client, auth):
    # High (30) + early bonus (10, deadline future) = 40
    t = client.post("/tasks", headers=auth, json={"title": "Task1", "priority": "High", "deadline": now_iso(120)}).json()
    r1 = client.post(f"/tasks/{t['id']}/complete", headers=auth).json()
    assert r1["status"] == "completed" and r1["xp_awarded"] == 40 and r1["total_xp"] == 40
    r2 = client.post(f"/tasks/{t['id']}/complete", headers=auth).json()
    assert r2["xp_awarded"] == 0 and r2["total_xp"] == 40 and r2["status"] == "completed"
    me = client.get("/auth/me", headers=auth).json()
    assert me["total_xp"] == 40


def test_uncomplete_reverses_once(client, auth):
    # Medium 20, no deadline -> no bonus
    t = client.post("/tasks", headers=auth, json={"title": "T2", "priority": "Medium"}).json()
    client.post(f"/tasks/{t['id']}/complete", headers=auth)
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == 20
    u1 = client.post(f"/tasks/{t['id']}/uncomplete", headers=auth).json()
    assert u1["status"] == "todo" and u1["xp_awarded"] == -20 and u1["total_xp"] == 0
    u2 = client.post(f"/tasks/{t['id']}/uncomplete", headers=auth).json()
    assert u2["xp_awarded"] == 0 and u2["total_xp"] == 0


def _make_overdue(client, auth, title="Overdue task"):
    t = client.post("/tasks", headers=auth, json={"title": title, "priority": "Medium", "deadline": now_iso(-60)}).json()
    return t


def test_accountability_xp_deduction_once(client, auth):
    t = _make_overdue(client, auth)
    rule = client.post("/accountability/rules", headers=auth, json={
        "task_id": t["id"], "rule_type": "xp_deduction", "xp_amount": 25, "grace_minutes": 0, "enabled": True}).json()
    assert rule["id"]
    ev1 = client.post("/accountability/evaluate", headers=auth).json()
    assert len(ev1["triggered"]) == 1 and ev1["triggered"][0]["xp_deducted"] == 25
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == -25
    cons = client.get("/accountability/consequences", headers=auth).json()
    assert len(cons) == 1 and cons[0]["status"] == "pending"
    # acknowledge
    ack = client.post(f"/accountability/consequences/{cons[0]['id']}/acknowledge", headers=auth, json={"note": "sorry"}).json()
    assert ack["status"] == "acknowledged"
    # second evaluate triggers nothing
    ev2 = client.post("/accountability/evaluate", headers=auth).json()
    assert ev2["triggered"] == []
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == -25
    # notification created
    notifs = client.get("/notifications?unread=true", headers=auth).json()
    assert len(notifs) == 1 and notifs[0]["kind"] == "accountability"
    client.post("/notifications/read-all", headers=auth)
    assert client.get("/notifications?unread=true", headers=auth).json() == []


def test_accountability_grace_future_no_trigger(client, auth):
    t = _make_overdue(client, auth, "Grace task")  # 1h ago
    client.post("/accountability/rules", headers=auth, json={
        "task_id": t["id"], "rule_type": "xp_deduction", "xp_amount": 25, "grace_minutes": 180})
    ev = client.post("/accountability/evaluate", headers=auth).json()
    assert ev["triggered"] == []
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == 0


def test_accountability_cancelled_no_trigger(client, auth):
    t = _make_overdue(client, auth, "Cancelled task")
    client.put(f"/tasks/{t['id']}", headers=auth, json={"status": "cancelled"})
    client.post("/accountability/rules", headers=auth, json={
        "task_id": t["id"], "rule_type": "xp_deduction", "xp_amount": 25, "grace_minutes": 0})
    ev = client.post("/accountability/evaluate", headers=auth).json()
    assert ev["triggered"] == []
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == 0


def test_focus_pause_resume_complete_awards_once(client, auth):
    t = client.post("/tasks", headers=auth, json={"title": "Focusable", "priority": "Low"}).json()
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 1500, "task_id": t["id"]})
    assert s.status_code == 201, s.text
    s = s.json()
    assert s["status"] == "running" and s["ends_at"] and s["elapsed_seconds"] < 60
    # active=true returns it
    act = client.get("/focus-sessions?active=true", headers=auth).json()
    assert act and act["id"] == s["id"]
    paused = client.post(f"/focus-sessions/{s['id']}/pause", headers=auth).json()
    assert paused["status"] == "paused"
    resumed = client.post(f"/focus-sessions/{s['id']}/resume", headers=auth).json()
    assert resumed["status"] == "running"
    # ends_at recalculated to approx now+1500 (within a few seconds tolerance, at least future)
    ends = datetime.fromisoformat(resumed["ends_at"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    assert 1400 < (ends - now).total_seconds() <= 1500
    assert resumed["elapsed_seconds"] >= 0
    done = client.post(f"/focus-sessions/{s['id']}/complete", headers=auth).json()
    assert done["status"] == "completed" and done["elapsed_seconds"] == 1500
    # +10 XP once; completing again no double
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == 10
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == 10
    # linked task actual_minutes += 25
    task = [x for x in client.get("/tasks", headers=auth).json() if x["id"] == t["id"]][0]
    assert task["actual_minutes"] == 25
    # active now null
    assert client.get("/focus-sessions?active=true", headers=auth).json() is None


def test_user_isolation(client, auth, auth2):
    t = client.post("/tasks", headers=auth, json={"title": "Private A"}).json()
    # B cannot see
    assert client.get("/tasks", headers=auth2).json() == []
    # B cannot get/modify/complete/delete via API (404)
    assert client.put(f"/tasks/{t['id']}", headers=auth2, json={"title": "hacked"}).status_code == 404
    assert client.post(f"/tasks/{t['id']}/complete", headers=auth2).status_code == 404
    assert client.delete(f"/tasks/{t['id']}", headers=auth2).status_code == 404
    # A's task untouched
    tasks_a = client.get("/tasks", headers=auth).json()
    assert len(tasks_a) == 1 and tasks_a[0]["title"] == "Private A" and tasks_a[0]["status"] == "todo"


def test_dashboard_analytics_goals_habits_export(client, auth):
    t = client.post("/tasks", headers=auth, json={"title": "Dash task", "priority": "Low", "category": "Work"}).json()
    client.post(f"/tasks/{t['id']}/complete", headers=auth)
    dash = client.get("/dashboard", headers=auth).json()
    assert dash["total_xp"] == 10 and dash["level"] == 1
    assert dash["today"]["done"] >= 1
    assert len(dash["weekly"]) == 7
    keys = {a["key"] for a in dash["achievements"]}
    assert {"first_task", "five_tasks", "daily_goal", "seven_streak", "hundred_xp", "focus_60", "focus_600", "no_miss_week"} <= keys
    first = [a for a in dash["achievements"] if a["key"] == "first_task"][0]
    assert first["unlocked"] is True
    an = client.get("/analytics", headers=auth).json()
    assert len(an["heatmap"]) == 84 and len(an["focus_by_hour"]) == 24
    assert an["totals"]["tasks_completed"] == 1 and an["category"]["by_category"]["Work"]["done"] == 1
    # goals
    g = client.post("/goals", headers=auth, json={"title": "G", "kind": "weekly", "target": 5, "unit": "tasks"}).json()
    g2 = client.post(f"/goals/{g['id']}/progress", headers=auth, json={"amount": 2}).json()
    assert g2["progress"] == 2
    # habits idempotent per day
    h = client.post("/habits", headers=auth, json={"title": "Read", "frequency": "daily"}).json()
    client.post(f"/habits/{h['id']}/log", headers=auth)
    client.post(f"/habits/{h['id']}/log", headers=auth)
    habits = client.get("/habits", headers=auth).json()
    assert habits[0]["done_today"] is True and habits[0]["current_streak"] >= 1
    # export only own
    exp = client.get("/export", headers=auth).json()
    assert exp["user"]["email"] == "a@test.com" and len(exp["tasks"]) == 1 and len(exp["habits"]) == 1 and len(exp["habit_logs"]) == 1
