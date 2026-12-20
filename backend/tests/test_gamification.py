import datetime as dtmod
from datetime import datetime, timedelta, timezone

from app.database import SessionLocal
from app.models import Task, XPTransaction, StreakFreeze


def utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_utc():
    return utcnow_naive().date()


def iso(delta_days=0, delta_minutes=0):
    return (datetime.now(timezone.utc) + timedelta(days=delta_days, minutes=delta_minutes)).isoformat().replace("+00:00", "Z")


def my_id(client, auth):
    return client.get("/auth/me", headers=auth).json()["id"]


def make_task(client, auth, title="T", priority="Low", deadline=None):
    body = {"title": title, "priority": priority}
    if deadline:
        body["deadline"] = deadline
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


def insert_task(user_id, title="seed", days_ago=0, priority="Medium", status="completed", deadline_days_ago=None):
    db = SessionLocal()
    try:
        now = utcnow_naive()
        t = Task(user_id=user_id, title=title, priority=priority, status=status,
                 completed_at=(now - timedelta(days=days_ago)) if status == "completed" else None,
                 created_at=now - timedelta(days=days_ago),
                 deadline=(now - timedelta(days=deadline_days_ago)) if deadline_days_ago is not None else None,
                 actual_minutes=0, tags=[])
        db.add(t); db.commit(); db.refresh(t)
        return t.id
    finally:
        db.close()


def insert_freeze(user_id, source="test"):
    db = SessionLocal()
    try:
        f = StreakFreeze(user_id=user_id, source=source, earned_at=utcnow_naive(), used_for_date=None)
        db.add(f); db.commit(); db.refresh(f)
        return f.id
    finally:
        db.close()


# ---------- daily challenges ----------
def test_challenges_get_deterministic_3(client, auth):
    r1 = client.get("/gamification/challenges", headers=auth)
    assert r1.status_code == 200, r1.text
    data = r1.json()
    assert data["date"] == today_utc().isoformat()
    assert len(data["challenges"]) == 3
    keys = {c["key"] for c in data["challenges"]}
    assert keys <= {"tasks_3", "focus_25", "high_1", "habit_1", "on_time_1", "no_overdue"}
    for c in data["challenges"]:
        assert set(c) >= {"key", "title", "metric", "target", "progress", "completed", "claimed", "xp_reward"}
    r2 = client.get("/gamification/challenges", headers=auth).json()
    assert [c["key"] for c in r2["challenges"]] == [c["key"] for c in data["challenges"]]  # stable within day


def test_daily_challenge_incomplete_400_then_claim_once(client, auth):
    picked = client.get("/gamification/challenges", headers=auth).json()["challenges"]
    picked_keys = [c["key"] for c in picked]
    # incomplete claim (fresh user: nothing completed/planned) -> 400
    r = client.post(f"/gamification/challenges/{picked_keys[0]}/claim", headers=auth)
    assert r.status_code == 400, r.text
    # complete 3 tasks today (1 High w/ future deadline -> tasks_3/high_1/on_time_1 metrics)
    # + a 25-min focus session (-> focus_25): at least one picked challenge is now completed
    t = make_task(client, auth, "C0", "High", deadline=iso(delta_minutes=120))
    complete(client, auth, t["id"])
    for i in range(2):
        t = make_task(client, auth, f"C{i + 1}", "Low")
        complete(client, auth, t["id"])
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 1500}).json()
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    picked = client.get("/gamification/challenges", headers=auth).json()["challenges"]
    candidates = [c for c in picked if c["completed"] and not c["claimed"]]
    assert candidates, f"expected a completed picked challenge, got {picked}"
    target = candidates[0]
    before = client.get("/auth/me", headers=auth).json()["total_xp"]
    r1 = client.post(f"/gamification/challenges/{target['key']}/claim", headers=auth)
    assert r1.status_code == 200, r1.text
    body = r1.json()
    assert body["awarded_xp"] == target["xp_reward"] and body["already_claimed"] is False
    assert body["total_xp"] == before + target["xp_reward"] and "leveled_up" in body
    # second claim: awarded 0, already_claimed, total unchanged
    r2 = client.post(f"/gamification/challenges/{target['key']}/claim", headers=auth)
    assert r2.status_code == 200
    assert r2.json()["awarded_xp"] == 0 and r2.json()["already_claimed"] is True
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == before + target["xp_reward"]
    # guard: a template NOT picked today cannot be claimed even if its metric is complete
    all_keys = ["tasks_3", "focus_25", "high_1", "habit_1", "on_time_1", "no_overdue"]
    not_picked = [k for k in all_keys if k not in picked_keys]
    assert not_picked
    r3 = client.post(f"/gamification/challenges/{not_picked[0]}/claim", headers=auth)
    assert r3.status_code == 400, r3.text


def test_focus_challenge_progress(client, auth):
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 1500}).json()
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    ch = {c["key"]: c for c in client.get("/gamification/challenges", headers=auth).json()["challenges"]}
    before = client.get("/auth/me", headers=auth).json()["total_xp"]
    r = client.post("/gamification/challenges/focus_25/claim", headers=auth)
    if "focus_25" in ch:
        assert ch["focus_25"]["progress"] >= 25 and ch["focus_25"]["completed"] is True
        assert r.status_code == 200, r.text
        assert r.json()["awarded_xp"] == 50
        assert client.get("/auth/me", headers=auth).json()["total_xp"] == before + 50
    else:
        # focus_25 not picked today -> guard rejects claim
        assert r.status_code == 400, r.text


# ---------- weekly missions ----------
def test_mission_incomplete_400_and_claim_once(client, auth):
    data = client.get("/gamification/missions", headers=auth).json()
    today = today_utc()
    monday = today - timedelta(days=today.weekday())
    assert data["week_start"] == monday.isoformat()
    assert data["week_end"] == (monday + timedelta(days=6)).isoformat()
    assert {m["key"] for m in data["missions"]} == {
        "week_tasks_15", "week_focus_300", "week_active_5", "week_high_5", "week_discipline"}
    assert client.post("/gamification/missions/week_tasks_15/claim", headers=auth).status_code == 400
    uid = my_id(client, auth)
    for i in range(15):
        insert_task(uid, f"M{i}", days_ago=0)
    m = {x["key"]: x for x in client.get("/gamification/missions", headers=auth).json()["missions"]}
    assert m["week_tasks_15"]["progress"] >= 15 and m["week_tasks_15"]["completed"] is True
    before = client.get("/auth/me", headers=auth).json()["total_xp"]
    r1 = client.post("/gamification/missions/week_tasks_15/claim", headers=auth)
    assert r1.status_code == 200, r1.text
    assert r1.json()["awarded_xp"] == 300 and r1.json()["already_claimed"] is False
    r2 = client.post("/gamification/missions/week_tasks_15/claim", headers=auth)
    assert r2.json()["awarded_xp"] == 0 and r2.json()["already_claimed"] is True
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == before + 300


# ---------- achievements v2 ----------
def test_achievement_locked_400_and_claim_once(client, auth):
    assert client.post("/achievements/five_tasks/claim", headers=auth).status_code == 400
    assert client.post("/achievements/thirty_tasks/claim", headers=auth).status_code == 400
    t = make_task(client, auth, "Firsty", "Low")
    complete(client, auth, t["id"])
    lst = client.get("/achievements", headers=auth).json()
    by = {a["key"]: a for a in lst}
    # new keys present with exact xp rewards
    assert by["thirty_tasks"]["xp_reward"] == 150
    assert by["level_5"]["xp_reward"] == 200
    assert by["focus_1500"]["xp_reward"] == 400
    assert by["perfect_day"]["xp_reward"] == 150
    assert by["seven_streak"]["xp_reward"] == 200
    assert by["first_task"]["unlocked"] is True and by["first_task"]["claimed"] is False
    assert by["first_task"]["xp_reward"] == 10 and "icon" in by["first_task"]
    before = client.get("/auth/me", headers=auth).json()["total_xp"]
    r1 = client.post("/achievements/first_task/claim", headers=auth)
    assert r1.status_code == 200, r1.text
    assert r1.json()["awarded_xp"] == 10 and r1.json()["already_claimed"] is False and "leveled_up" in r1.json()
    r2 = client.post("/achievements/first_task/claim", headers=auth)
    assert r2.status_code == 200 and r2.json()["awarded_xp"] == 0 and r2.json()["already_claimed"] is True
    assert client.get("/auth/me", headers=auth).json()["total_xp"] == before + 10
    # dashboard gains xp_reward+claimed (backward compatible superset)
    dash = {a["key"]: a for a in client.get("/dashboard", headers=auth).json()["achievements"]}
    assert dash["first_task"]["xp_reward"] == 10 and dash["first_task"]["claimed"] is True
    assert dash["first_task"]["unlocked"] is True
    assert client.get("/achievements", headers=auth).json()[0]["key"] == "first_task"


def test_seven_streak_claim_grants_exactly_one_freeze(client, auth):
    uid = my_id(client, auth)
    for d in range(6, -1, -1):  # today-6 .. today, 7 consecutive days
        insert_task(uid, f"S{d}", days_ago=d)
    by = {a["key"]: a for a in client.get("/achievements", headers=auth).json()}
    assert by["seven_streak"]["unlocked"] is True
    r1 = client.post("/achievements/seven_streak/claim", headers=auth)
    assert r1.status_code == 200, r1.text
    assert r1.json()["awarded_xp"] == 200
    fr = client.get("/gamification/streak-freezes", headers=auth).json()
    assert fr["available"] == 1 and len(fr["freezes"]) == 1
    assert fr["freezes"][0]["source"] == "achievement:seven_streak"
    assert fr["freezes"][0]["used_for_date"] is None
    r2 = client.post("/achievements/seven_streak/claim", headers=auth)
    assert r2.json()["already_claimed"] is True and r2.json()["awarded_xp"] == 0
    fr2 = client.get("/gamification/streak-freezes", headers=auth).json()
    assert fr2["available"] == 1 and len(fr2["freezes"]) == 1  # no extra freeze


# ---------- streak freezes ----------
def test_freeze_apply_fixes_streak(client, auth):
    uid = my_id(client, auth)
    for d in (3, 2, 0):  # missed yesterday (-1)
        insert_task(uid, f"D{d}", days_ago=d)
    dash0 = client.get("/dashboard", headers=auth).json()
    assert dash0["streak_days"] == 1
    insert_freeze(uid)
    yesterday = (today_utc() - timedelta(days=1)).isoformat()
    r = client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": yesterday})
    assert r.status_code == 200, r.text
    dash = client.get("/dashboard", headers=auth).json()
    assert dash["streak_days"] >= 3
    assert dash["streak_days"] == 4
    fr = client.get("/gamification/streak-freezes", headers=auth).json()
    assert fr["available"] == 0 and fr["freezes"][0]["used_for_date"] == yesterday


def test_freeze_apply_invalid_cases(client, auth):
    uid = my_id(client, auth)
    yesterday = (today_utc() - timedelta(days=1)).isoformat()
    # none available
    assert client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": yesterday}).status_code == 400
    insert_task(uid, "prod-2", days_ago=2)  # productive day -2
    insert_freeze(uid)
    # today -> 400
    assert client.post("/gamification/streak-freezes/apply", headers=auth,
                       json={"date": today_utc().isoformat()}).status_code == 400
    # future -> 400
    assert client.post("/gamification/streak-freezes/apply", headers=auth,
                       json={"date": (today_utc() + timedelta(days=1)).isoformat()}).status_code == 400
    # already productive -> 400
    assert client.post("/gamification/streak-freezes/apply", headers=auth,
                       json={"date": (today_utc() - timedelta(days=2)).isoformat()}).status_code == 400
    # invalid date -> 400
    assert client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": "nope"}).status_code == 400
    # valid apply, then re-apply same date -> 400
    assert client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": yesterday}).status_code == 200
    assert client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": yesterday}).status_code == 400


# ---------- rewards ----------
def test_rewards_locked_idempotent_and_level_unlock(client, auth):
    data = client.get("/gamification/rewards", headers=auth).json()
    by = {r["key"]: r for r in data["rewards"]}
    assert set(by) == {"title_beginner", "title_scholar", "title_focused", "title_discipline_machine",
                       "title_lifeos_legend", "frame_bronze", "frame_violet", "frame_gold"}
    assert by["title_discipline_machine"]["unlock_level"] == 8 and by["title_discipline_machine"]["kind"] == "title"
    assert by["frame_gold"]["kind"] == "frame" and by["frame_gold"]["unlock_level"] == 10
    # L1 claiming L8 -> 400
    assert client.post("/gamification/rewards/title_discipline_machine/claim", headers=auth).status_code == 400
    # L1 title claimable, idempotent
    r1 = client.post("/gamification/rewards/title_beginner/claim", headers=auth)
    assert r1.status_code == 200, r1.text
    assert r1.json()["owned"] is True
    r2 = client.post("/gamification/rewards/title_beginner/claim", headers=auth)
    assert r2.status_code == 200 and r2.json()["owned"] is True
    # reach level 3 (400 XP) -> scholar (L3) claimable idempotently; frame_bronze (L2) too
    uid = my_id(client, auth)
    insert_xp(uid, 400, "test_seed_level3")
    assert client.get("/auth/me", headers=auth).json()["level"] == 3
    by2 = {r["key"]: r for r in client.get("/gamification/rewards", headers=auth).json()["rewards"]}
    assert by2["title_scholar"]["unlocked"] is True and by2["title_scholar"]["owned"] is False
    assert by2["title_beginner"]["owned"] is True
    assert client.post("/gamification/rewards/title_scholar/claim", headers=auth).json()["owned"] is True
    assert client.post("/gamification/rewards/title_scholar/claim", headers=auth).json()["owned"] is True
    assert client.post("/gamification/rewards/frame_bronze/claim", headers=auth).status_code == 200
    # still locked at L3: focused is L5
    assert client.post("/gamification/rewards/title_focused/claim", headers=auth).status_code == 400


# ---------- records ----------
def test_records_fields_empty_and_after_activity(client, auth):
    rec = client.get("/gamification/records", headers=auth).json()
    assert rec["current_streak"] == 0 and rec["best_streak"] == 0
    assert rec["best_day"] is None and rec["max_focus_day"] is None
    assert rec["perfect_days"] == 0 and len(rec["last_30_days"]) == 30
    assert rec["last_30_days"][-1]["date"] == today_utc().isoformat()
    assert rec["last_30_days"][-1]["productive"] is False
    t = make_task(client, auth, "RecTask", "Low")
    complete(client, auth, t["id"])
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 1500}).json()
    client.post(f"/focus-sessions/{s['id']}/complete", headers=auth)
    rec2 = client.get("/gamification/records", headers=auth).json()
    assert rec2["total_tasks_completed"] >= 1
    assert rec2["total_focus_minutes"] >= 25
    assert rec2["best_day"] == {"date": today_utc().isoformat(), "tasks_completed": 1}
    assert rec2["max_focus_day"] == {"date": today_utc().isoformat(), "minutes": 25}
    assert rec2["last_30_days"][-1]["productive"] is True
    assert rec2["current_streak"] >= 1 and rec2["best_streak"] >= rec2["current_streak"]


def test_perfect_day_records_and_achievement(client, auth):
    # 3 tasks planned yesterday (deadline yesterday), all completed (today) -> perfect past day
    for i in range(3):
        t = make_task(client, auth, f"P{i}", "Medium", deadline=iso(delta_days=-1))
        complete(client, auth, t["id"])
    rec = client.get("/gamification/records", headers=auth).json()
    assert rec["perfect_days"] >= 1
    by = {a["key"]: a for a in client.get("/achievements", headers=auth).json()}
    assert by["perfect_day"]["unlocked"] is True


def test_best_streak_with_freeze_in_records(client, auth):
    uid = my_id(client, auth)
    for d in (5, 4, 3, 1, 0):  # gap at -2, frozen below
        insert_task(uid, f"B{d}", days_ago=d)
    insert_freeze(uid)
    gap = (today_utc() - timedelta(days=2)).isoformat()
    assert client.post("/gamification/streak-freezes/apply", headers=auth, json={"date": gap}).status_code == 200
    rec = client.get("/gamification/records", headers=auth).json()
    assert rec["best_streak"] == 6  # -5..0 all productive via freeze at -2
    assert rec["current_streak"] == 6


# ---------- leveled_up ----------
def test_leveled_up_task_complete_crossing(client, auth):
    uid = my_id(client, auth)
    insert_xp(uid, 90, "test_seed_90")
    t = make_task(client, auth, "LvlTask", "Low", deadline=iso(delta_minutes=120))
    r = complete(client, auth, t["id"])  # Low 10 + early 10 = 20 -> 110 crosses L2 (100)
    assert r["xp_awarded"] == 20 and r["total_xp"] == 110 and r["level"] == 2
    assert r["leveled_up"] is True
    r2 = complete(client, auth, t["id"])  # already awarded
    assert r2["xp_awarded"] == 0 and r2["leveled_up"] is False


def test_no_level_up_when_not_crossing(client, auth):
    t = make_task(client, auth, "Small", "Low")
    r = complete(client, auth, t["id"])
    assert r["leveled_up"] is False and r["level"] == 1


def test_leveled_up_achievement_claim_crossing(client, auth):
    uid = my_id(client, auth)
    insert_task(uid, "seed-done", days_ago=0)  # first_task unlocked, no XP yet
    insert_xp(uid, 95, "test_seed_95")
    r = client.post("/achievements/first_task/claim", headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["awarded_xp"] == 10 and r.json()["total_xp"] == 105
    assert r.json()["level"] == 2 and r.json()["leveled_up"] is True


def test_leveled_up_focus_complete(client, auth):
    uid = my_id(client, auth)
    insert_xp(uid, 95, "test_seed_focus95")
    s = client.post("/focus-sessions", headers=auth, json={"mode": "focus", "duration_seconds": 300}).json()
    r = client.post(f"/focus-sessions/{s['id']}/complete", headers=auth).json()
    assert r["status"] == "completed"
    assert r["leveled_up"] is True and r["level"] == 2 and r["total_xp"] == 105
    assert r["xp_awarded"] == 10


def test_uncomplete_response_has_leveled_up(client, auth):
    t = make_task(client, auth, "Undo", "Medium")
    complete(client, auth, t["id"])
    u = client.post(f"/tasks/{t['id']}/uncomplete", headers=auth).json()
    assert u["xp_awarded"] == -20 and u["leveled_up"] is False
