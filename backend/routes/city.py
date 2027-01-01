import csv
import io
import json
import re

from flask import Blueprint, current_app, jsonify, make_response, request
from werkzeug.security import generate_password_hash

from backend.db import now
from backend.routes.auth import EMAIL_RE, assigned_wards, audit, login_required
from backend.services import zones

city_bp = Blueprint("city", __name__)
ADMINS = ("LOCAL_ADMIN", "HIGHER_ADMIN")


@city_bp.get("/wards")
def wards():
    """Ward names are public reference data (needed on the sign-up page)."""
    from backend.routes.auth import db
    conn = db()
    try:
        rows = conn.execute("SELECT ward_id,ward_no,ward_name,area_sq_km FROM wards ORDER BY ward_no")
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@city_bp.get("/public/wards")
def public_wards():
    """No login needed: totals per ward only, nothing about any person or single complaint."""
    from backend.routes.auth import db
    conn = db()
    try:
        rows = conn.execute(
            """SELECT w.ward_id,w.ward_name,
               SUM(c.status IN ('Submitted','Under Review','In Progress','Reopened')) AS open,
               SUM(c.status='Resolved') AS resolved,
               ROUND(AVG(c.rating),1) AS rating, COUNT(c.rating) AS ratings
               FROM complaints c JOIN wards w ON w.ward_id=c.ward_id
               WHERE c.is_demo=0 OR ?
               GROUP BY w.ward_id ORDER BY open DESC, w.ward_name""",
            (request.args.get("demo") == "1",))
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@city_bp.get("/wards/locate")
@login_required("CITIZEN", *ADMINS)
def locate(conn, user):
    try:
        lat, lng = float(request.args["lat"]), float(request.args["lng"])
    except (KeyError, ValueError):
        return jsonify({"error": "lat and lng are required"}), 400
    ward_id = current_app.wards.locate(lat, lng)
    if not ward_id:
        return jsonify({"error": "Outside BBMP wards"}), 404
    w = conn.execute("SELECT ward_id,ward_name FROM wards WHERE ward_id=?", (ward_id,)).fetchone()
    return jsonify(dict(w))


@city_bp.get("/map/boundaries")
@login_required("CITIZEN", *ADMINS)
def boundaries(conn, user):
    """Static ward polygons (cacheable). Zone colours come from /map/zones."""
    resp = jsonify(current_app.wards.collection)
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


@city_bp.get("/map/zones")
@login_required("CITIZEN", *ADMINS)
def zone_status(conn, user):
    orange, red = zones.get_thresholds(conn)
    scores = zones.ward_scores(conn)
    mine = assigned_wards(conn, user["id"]) if user["role"] == "LOCAL_ADMIN" else None
    out, counts = {}, {"GREEN": 0, "ORANGE": 0, "RED": 0}
    for w in conn.execute("SELECT ward_id,ward_name FROM wards"):
        s = scores.get(w["ward_id"], {"score": 0, "open": 0, "escalated_open": 0, "total": 0, "resolved": 0})
        z = zones.zone_for(s["score"], orange, red)
        counts[z] += 1
        out[w["ward_id"]] = {"zone": z, "score": s["score"], "open": s["open"], "escalated_open": s["escalated_open"],
                             "total": s["total"], "resolved": s["resolved"],
                             "mine": None if mine is None else w["ward_id"] in mine}
    return jsonify({"thresholds": {"orange": orange, "red": red}, "counts": counts, "wards": out})


@city_bp.get("/stats")
@login_required(*ADMINS)
def stats(conn, user):
    scope, params = "", []
    if user["role"] == "LOCAL_ADMIN":
        ws = sorted(assigned_wards(conn, user["id"]))
        if not ws:
            return jsonify({"total": 0, "open": 0, "resolved": 0, "escalated_open": 0, "by_category": [], "top_wards": [], "trend": [], "avg_resolution_hours": None})
        scope = " AND c.ward_id IN (%s)" % ",".join("?" * len(ws))
        params = ws
    one = lambda sql, p=params: conn.execute(sql, p).fetchone()[0]
    O = "c.status IN ('Submitted','Under Review','In Progress','Reopened')"
    data = {
        "total": one("SELECT COUNT(*) FROM complaints c WHERE 1=1" + scope),
        "open": one("SELECT COUNT(*) FROM complaints c WHERE %s%s" % (O, scope)),
        "resolved": one("SELECT COUNT(*) FROM complaints c WHERE c.status='Resolved'" + scope),
        "escalated_open": one("SELECT COUNT(*) FROM complaints c WHERE c.escalated=1 AND %s%s" % (O, scope)),
        "high_open": one("SELECT COUNT(*) FROM complaints c WHERE c.priority='HIGH' AND %s%s" % (O, scope)),
        "avg_resolution_hours": conn.execute(
            "SELECT AVG((julianday(c.resolved_at)-julianday(c.created_at))*24) FROM complaints c WHERE c.status='Resolved' AND c.resolved_at IS NOT NULL" + scope, params).fetchone()[0],
    }
    data["by_category"] = [dict(r) for r in conn.execute(
        "SELECT c.category, COUNT(*) AS total, SUM(CASE WHEN %s THEN 1 ELSE 0 END) AS open FROM complaints c WHERE 1=1%s GROUP BY c.category ORDER BY total DESC" % (O, scope), params)]
    orange, red = zones.get_thresholds(conn)
    scores = zones.ward_scores(conn)
    names = {w["ward_id"]: w["ward_name"] for w in conn.execute("SELECT ward_id,ward_name FROM wards")}
    allowed = None if user["role"] == "HIGHER_ADMIN" else set(params)
    top = [{"ward_id": k, "ward_name": names[k], "zone": zones.zone_for(v["score"], orange, red), **v}
           for k, v in scores.items() if (allowed is None or k in allowed) and v["score"] > 0]
    data["top_wards"] = sorted(top, key=lambda x: -x["score"])[:10]
    data["trend"] = [dict(r) for r in conn.execute(
        "SELECT substr(c.created_at,1,10) AS day, COUNT(*) AS n FROM complaints c WHERE c.created_at >= date('now','-29 day')%s GROUP BY day ORDER BY day" % scope, params)]
    return jsonify(data)


# ---- city-admin only -------------------------------------------------------

@city_bp.get("/settings")
@login_required(*ADMINS)
def get_settings(conn, user):
    o, r = zones.get_thresholds(conn)
    return jsonify({"orange_threshold": o, "red_threshold": r, "weights": zones.WEIGHTS})


@city_bp.put("/settings")
@login_required("HIGHER_ADMIN")
def put_settings(conn, user):
    p = request.get_json(silent=True) or {}
    try:
        o, r = float(p["orange_threshold"]), float(p["red_threshold"])
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "Both thresholds must be numbers"}), 400
    if not (1 <= o < r <= 1000):
        return jsonify({"error": "Thresholds must satisfy 1 <= orange < red <= 1000"}), 400
    conn.execute("UPDATE settings SET value=? WHERE key='orange_threshold'", (str(o),))
    conn.execute("UPDATE settings SET value=? WHERE key='red_threshold'", (str(r),))
    audit(conn, "settings.thresholds", "orange=%s red=%s" % (o, r))
    escalated = sum(zones.refresh_ward(conn, w) for w in list(zones.ward_scores(conn)))
    conn.commit()
    return jsonify({"orange_threshold": o, "red_threshold": r, "newly_escalated": escalated})


def _officer(conn, row):
    d = {k: row[k] for k in ("id", "name", "email", "phone", "active", "created_at")}
    d["wards"] = [dict(w) for w in conn.execute(
        "SELECT w.ward_id,w.ward_name FROM ward_assignments a JOIN wards w ON w.ward_id=a.ward_id WHERE a.user_id=? ORDER BY w.ward_no", (row["id"],))]
    return d


@city_bp.get("/officers")
@login_required("HIGHER_ADMIN")
def officers(conn, user):
    rows = conn.execute("SELECT * FROM users WHERE role='LOCAL_ADMIN' ORDER BY name").fetchall()
    return jsonify([_officer(conn, r) for r in rows])


def _valid_wards(conn, ids):
    ids = [str(i) for i in (ids or [])]
    if not ids:
        return None
    found = {r["ward_id"] for r in conn.execute("SELECT ward_id FROM wards WHERE ward_id IN (%s)" % ",".join("?" * len(ids)), ids)}
    return ids if found == set(ids) else None


@city_bp.post("/officers")
@login_required("HIGHER_ADMIN")
def create_officer(conn, user):
    p = request.get_json(silent=True) or {}
    name, email, pw = str(p.get("name", "")).strip(), str(p.get("email", "")).strip().lower(), str(p.get("password", ""))
    ward_ids = _valid_wards(conn, p.get("ward_ids"))
    if len(name) < 2 or not EMAIL_RE.match(email) or len(pw) < 8:
        return jsonify({"error": "Name, valid email and a password of 8+ characters are required"}), 400
    if ward_ids is None:
        return jsonify({"error": "Assign at least one valid ward"}), 400
    if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        return jsonify({"error": "Email already in use"}), 409
    cur = conn.execute("INSERT INTO users(name,email,password_hash,role,phone,created_at) VALUES(?,?,?,?,?,?)",
                       (name, email, generate_password_hash(pw), "LOCAL_ADMIN", str(p.get("phone", ""))[:20], now()))
    for w in ward_ids:
        conn.execute("INSERT INTO ward_assignments(user_id,ward_id) VALUES(?,?)", (cur.lastrowid, w))
    audit(conn, "officer.create", email)
    conn.commit()
    return jsonify(_officer(conn, conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@city_bp.patch("/officers/<int:uid>")
@login_required("HIGHER_ADMIN")
def edit_officer(conn, user, uid):
    row = conn.execute("SELECT * FROM users WHERE id=? AND role='LOCAL_ADMIN'", (uid,)).fetchone()
    if not row:
        return jsonify({"error": "Officer not found"}), 404
    p = request.get_json(silent=True) or {}
    if "ward_ids" in p:
        ward_ids = _valid_wards(conn, p["ward_ids"])
        if ward_ids is None:
            return jsonify({"error": "Assign at least one valid ward"}), 400
        conn.execute("DELETE FROM ward_assignments WHERE user_id=?", (uid,))
        for w in ward_ids:
            conn.execute("INSERT INTO ward_assignments(user_id,ward_id) VALUES(?,?)", (uid, w))
    if "active" in p:
        conn.execute("UPDATE users SET active=? WHERE id=?", (1 if p["active"] else 0, uid))
    if p.get("password"):
        if len(str(p["password"])) < 8:
            return jsonify({"error": "Password must be at least 8 characters"}), 400
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(str(p["password"])), uid))
    audit(conn, "officer.update", str(uid))
    conn.commit()
    return jsonify(_officer(conn, conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()))


@city_bp.get("/export/complaints.csv")
@login_required("HIGHER_ADMIN")
def export_csv(conn, user):
    rows = conn.execute("""SELECT c.public_id,c.ward_id,w.ward_name,c.category,c.priority,c.status,
        CASE c.escalated WHEN 1 THEN 'City administration' ELSE 'Ward officer' END AS handled_by,
        c.created_at,c.resolved_at,c.description FROM complaints c JOIN wards w ON w.ward_id=c.ward_id ORDER BY c.created_at DESC""").fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(rows[0].keys() if rows else ["public_id"])
    for r in rows:
        # Neutralise spreadsheet formula injection from citizen-supplied text.
        w.writerow([("'" + v) if isinstance(v, str) and v[:1] in "=+-@" else v for v in tuple(r)])
    resp = make_response(out.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=gapsight_complaints.csv"
    return resp