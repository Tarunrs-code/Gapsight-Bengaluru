import io

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from backend.db import connect, now


@pytest.fixture()
def ctx(tmp_path):
    app = create_app({"DATABASE_PATH": str(tmp_path / "t.db"), "UPLOAD_DIR": str(tmp_path / "up"), "TESTING": True})
    db = connect(app.config["DATABASE_PATH"])
    def mk(email, role, wards=()):
        cur = db.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                         (email, email, generate_password_hash("password123"), role, now()))
        for w in wards:
            db.execute("INSERT INTO ward_assignments VALUES(?,?)", (cur.lastrowid, w))
    mk("city@x.in", "HIGHER_ADMIN"); mk("a@x.in", "LOCAL_ADMIN", ["W001", "W002"]); mk("b@x.in", "LOCAL_ADMIN", ["W003"])
    mk("c@x.in", "CITIZEN"); mk("d@x.in", "CITIZEN")
    db.commit(); db.close()
    return app


def login(app, email, portal=None):
    c = app.test_client()
    r = c.post("/api/auth/login", json={"email": email, "password": "password123", "portal": portal})
    return c, r


def file(c, ward="W001", text="Exposed wire hanging near school, danger to children"):
    return c.post("/api/complaints", json={"category": "Streetlights & electricity", "description": text, "ward_id": ward})


def after_photo(c, pid):
    return c.post("/api/complaints/%s/after-photo" % pid,
                  data={"photo": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 20), "a.png")})


def test_resolving_needs_after_photo(ctx):
    c, _ = login(ctx, "c@x.in")
    pid = file(c).json["id"]
    local, _ = login(ctx, "a@x.in")
    body = {"status": "Resolved", "note": "Wire removed"}
    assert local.patch("/api/complaints/" + pid, json=body).status_code == 400
    assert after_photo(c, pid).status_code == 403
    assert after_photo(local, pid).status_code == 200
    assert local.patch("/api/complaints/" + pid, json=body).status_code == 200
    assert c.get("/api/complaints/%s/after-photo" % pid).status_code == 200
    assert c.post("/api/complaints/%s/reopen" % pid, json={}).json["has_after_photo"] is False


def test_overdue_escalates_and_return_gives_new_deadline(ctx):
    c, _ = login(ctx, "c@x.in")
    pid = file(c).json["id"]
    db = connect(ctx.config["DATABASE_PATH"])
    db.execute("UPDATE complaints SET due_at='2000-01-01T00:00:00'")
    db.commit(); db.close()
    city, _ = login(ctx, "city@x.in")
    row = city.get("/api/complaints").json[0]
    assert row["escalated"] == 1 and row["overdue"]
    city.post("/api/complaints/%s/escalation" % pid, json={"action": "return"})
    row = city.get("/api/complaints").json[0]
    assert row["escalated"] == 0 and not row["overdue"]
    assert city.put("/api/deadlines", json={"Other": 0}).status_code == 400
    assert city.put("/api/deadlines", json={"Other": 10}).status_code == 200
    assert city.get("/api/deadlines").json["Other"] == 10


def test_me_too(ctx):
    c, _ = login(ctx, "c@x.in")
    pid = file(c).json["id"]
    other, _ = login(ctx, "d@x.in")
    q = "/api/complaints/nearby?ward_id=W001&category=Streetlights %26 electricity"
    rows = other.get(q).json
    assert [r["public_id"] for r in rows] == [pid] and "description" not in rows[0]
    assert c.get(q).json == []
    assert c.post("/api/complaints/%s/support" % pid).status_code == 400
    assert other.post("/api/complaints/%s/support" % pid).json["supporters"] == 1
    assert other.post("/api/complaints/%s/support" % pid).json["supporters"] == 1
    assert other.get("/api/complaints/" + pid).status_code == 404


def test_rating_and_public_dashboard(ctx):
    c, _ = login(ctx, "c@x.in")
    pid = file(c).json["id"]
    url = "/api/complaints/%s/rating" % pid
    assert c.post(url, json={"stars": 4}).status_code == 400
    local, _ = login(ctx, "a@x.in")
    after_photo(local, pid)
    local.patch("/api/complaints/" + pid, json={"status": "Resolved", "note": "Wire removed"})
    assert c.post(url, json={"stars": 9}).status_code == 400
    assert c.post(url, json={"stars": 4}).json["rating"] == 4
    guest = ctx.test_client()
    assert guest.get("/dashboard").status_code == 200
    assert guest.get("/api/public/wards").json == [{"ward_id": "W001", "ward_name": ctx.wards.collection["features"][0]["properties"]["ward_name"],
                                                    "open": 0, "resolved": 1, "rating": 4.0, "ratings": 1}]


def test_portal_must_match_role(ctx):
    assert login(ctx, "c@x.in", "CITIZEN")[1].status_code == 200
    assert login(ctx, "c@x.in", "HIGHER_ADMIN")[1].status_code == 403
    assert login(ctx, "c@x.in")[0].get("/api/auth/me").json["role"] == "CITIZEN"


def test_pages_are_role_gated(ctx):
    c, _ = login(ctx, "c@x.in")
    assert c.get("/city").status_code == 302 and c.get("/citizen").status_code == 200
    assert ctx.test_client().get("/ward").status_code == 302


def test_zone_turns_red_and_escalates(ctx):
    c, _ = login(ctx, "c@x.in")
    ids = []
    for _ in range(5):                      # 5 HIGH = 15 points = red threshold
        r = file(c)
        assert r.status_code == 201
        ids.append(r.json["id"])
    assert r.json["ward_zone"] == "RED" and r.json["handled_by"] == "City administration"
    local, _ = login(ctx, "a@x.in")
    rows = local.get("/api/complaints").json
    assert len(rows) == 5 and all(x["escalated"] and not x["can_edit"] for x in rows)
    assert local.patch("/api/complaints/" + ids[0], json={"status": "In Progress"}).status_code == 403
    city, _ = login(ctx, "city@x.in")
    assert after_photo(city, ids[0]).status_code == 200
    assert city.patch("/api/complaints/" + ids[0], json={"status": "Resolved", "note": "Fixed by BESCOM"}).status_code == 200
    z = city.get("/api/map/zones").json
    assert z["wards"]["W001"]["zone"] == "ORANGE" and z["wards"]["W001"]["open"] == 4
    assert city.post("/api/complaints/%s/escalation" % ids[1], json={"action": "return"}).json["escalated"] == 0


def test_orange_stays_with_ward_officer(ctx):
    c, _ = login(ctx, "c@x.in")
    for _ in range(3):
        file(c, text="Exposed wire danger")     # 9 points -> orange
    local, _ = login(ctx, "a@x.in")
    rows = local.get("/api/complaints").json
    assert len(rows) == 3 and all(x["can_edit"] and not x["escalated"] for x in rows)
    assert local.patch("/api/complaints/" + rows[0]["public_id"], json={"status": "Under Review"}).status_code == 200
    assert local.get("/api/map/zones").json["wards"]["W001"]["zone"] == "ORANGE"


def test_scoping_and_privacy(ctx):
    c, _ = login(ctx, "c@x.in")
    pid = file(c).json["id"]
    other, _ = login(ctx, "d@x.in")
    assert other.get("/api/complaints/" + pid).status_code == 404
    assert other.get("/api/complaints").json == []
    wrong_ward, _ = login(ctx, "b@x.in")
    assert wrong_ward.get("/api/complaints").json == []
    assert wrong_ward.patch("/api/complaints/" + pid, json={"status": "Resolved", "note": "nope nope"}).status_code == 404
    assert c.get("/api/officers").status_code == 403
    assert c.put("/api/settings", json={"orange_threshold": 2, "red_threshold": 3}).status_code == 403


def test_thresholds_change_escalates(ctx):
    c, _ = login(ctx, "c@x.in")
    file(c); file(c)                              # 6 points, orange
    city, _ = login(ctx, "city@x.in")
    assert city.put("/api/settings", json={"orange_threshold": 2, "red_threshold": 6}).json["newly_escalated"] == 2
    assert city.put("/api/settings", json={"orange_threshold": 9, "red_threshold": 3}).status_code == 400


def test_locate_by_coordinates_and_officer_creation(ctx):
    c, _ = login(ctx, "c@x.in")
    w = ctx.wards.collection["features"][10]["properties"]
    r = c.post("/api/complaints", json={"category": "Other", "description": "Something is wrong here", "lat": w["lat"], "lng": w["lng"]})
    assert r.status_code == 201 and r.json["ward_id"] == w["ward_id"]
    assert c.post("/api/complaints", json={"category": "Other", "description": "Far away from city xx", "lat": 28.6, "lng": 77.2}).status_code == 400
    city, _ = login(ctx, "city@x.in")
    r = city.post("/api/officers", json={"name": "New Officer", "email": "n@x.in", "password": "longpassword", "ward_ids": ["W010"]})
    assert r.status_code == 201 and ctx.test_client().post("/api/auth/login", json={"email": "n@x.in", "password": "longpassword", "portal": "LOCAL_ADMIN"}).status_code == 200
    assert len(ctx.wards.ids) == 243