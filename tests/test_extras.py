from tests.test_flow import ctx, file, login  # noqa: F401


def test_monsoon_assignment_hotspots_report(ctx):
    city, _ = login(ctx, "city@x.in")
    assert city.put("/api/monsoon", json={"on": True}).json["on"]
    c, _ = login(ctx, "c@x.in")
    pid = file(c, text="The drain near my house is full").json["id"]
    assert city.get("/api/complaints/" + pid).json["priority"] == "HIGH"
    url = "/api/complaints/%s/assignment" % pid
    assert c.put(url, json={}).status_code == 403
    assert city.put(url, json={"department": "BWSSB", "crew": "Team 2"}).json["crew"] == "Team 2"
    assert city.get("/api/hotspots").json == []
    assert city.get("/api/reports/monthly?month=bad").status_code == 400
    assert city.get("/api/reports/monthly?month=2000-01").status_code == 200