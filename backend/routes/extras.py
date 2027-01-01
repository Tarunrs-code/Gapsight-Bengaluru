"""Departments and crews, monsoon mode, hotspots, monthly report."""
import csv
import io
import re

from flask import Blueprint, jsonify, make_response, request

from backend.routes.auth import assigned_wards, audit, db, login_required
from backend.routes.complaints import _fetch, can_edit
from backend.services import zones

extras_bp = Blueprint("extras", __name__)
ADMINS = ("LOCAL_ADMIN", "HIGHER_ADMIN")
DEPARTMENTS = ("City corporation (GBA)", "BESCOM", "BWSSB")
MONSOON = re.compile(r"\b(flood\w*|water ?logg\w*|drain\w*|fallen tree|tree (has )?fell)\b", re.I)
TABLE = "CREATE TABLE IF NOT EXISTS assignments (complaint_id INTEGER PRIMARY KEY, department TEXT, crew TEXT)"


def suggest_department(category, text):
    t = (category + " " + text).lower()
    if re.search(r"electric|streetlight|live wire|transformer|power cut", t):
        return "BESCOM"
    if re.search(r"water supply|sewage|sewer|drinking water|no water", t):
        return "BWSSB"
    return DEPARTMENTS[0]


def monsoon_on(conn):
    row = conn.execute("SELECT value FROM settings WHERE key='monsoon'").fetchone()
    return bool(row) and row["value"] == "1"


@extras_bp.after_app_request
def raise_monsoon_priority(resp):
    if request.method != "POST" or request.path != "/api/complaints" or resp.status_code != 201:
        return resp
    conn = db()
    try:
        c = _fetch(conn, resp.get_json()["id"])
        if monsoon_on(conn) and c["status"] == "Submitted" and MONSOON.search(c["description"]):
            conn.execute("UPDATE complaints SET priority='HIGH' WHERE id=?", (c["id"],))
            conn.execute("INSERT INTO complaint_events(complaint_id,kind,note,created_at) VALUES(?,?,?,?)",
                         (c["id"], "priority", "Monsoon mode: priority set to HIGH", c["created_at"]))
            zones.refresh_ward(conn, c["ward_id"])
            conn.commit()
    finally:
        conn.close()
    return resp


@extras_bp.route("/monsoon", methods=["GET", "PUT"])
@login_required(*ADMINS)
def monsoon(conn, user):
    if request.method == "PUT":
        if user["role"] != "HIGHER_ADMIN":
            return jsonify({"error": "Only the city administration can change this"}), 403
        on = "1" if (request.get_json(silent=True) or {}).get("on") is True else "0"
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('monsoon',?)", (on,))
        audit(conn, "monsoon", on)
        conn.commit()
    return jsonify({"on": monsoon_on(conn)})


@extras_bp.route("/complaints/<public_id>/assignment", methods=["GET", "PUT"])
@login_required(*ADMINS)
def assignment(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_edit(conn, user, c):
        return jsonify({"error": "Not yours to assign"}), 404
    conn.execute(TABLE)
    if request.method == "PUT":
        p = request.get_json(silent=True) or {}
        dept, crew = p.get("department"), str(p.get("crew", "")).strip()[:60]
        if dept not in DEPARTMENTS:
            return jsonify({"error": "Choose a department"}), 400
        conn.execute("INSERT OR REPLACE INTO assignments VALUES(?,?,?)", (c["id"], dept, crew))
        conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,datetime('now','localtime'))",
                     (c["id"], user["id"], "assigned", "%s %s" % (dept, crew)))
        conn.commit()
    row = conn.execute("SELECT department,crew FROM assignments WHERE complaint_id=?", (c["id"],)).fetchone()
    return jsonify({"departments": DEPARTMENTS, "crew": row["crew"] if row else "",
                    "department": row["department"] if row else suggest_department(c["category"], c["description"]),
                    "saved": bool(row)})


def scoped(conn, user, sql, params=()):
    rows = conn.execute(sql, params).fetchall()
    if user["role"] == "LOCAL_ADMIN":
        mine = assigned_wards(conn, user["id"])
        rows = [r for r in rows if r["ward_id"] in mine]
    return [dict(r) for r in rows]


@extras_bp.get("/hotspots")
@login_required(*ADMINS)
def hotspots(conn, user):
    """Three or more reports of one category in about the same 100 m, in 90 days."""
    return jsonify(scoped(conn, user, """SELECT c.ward_id,w.ward_name,c.category,COUNT(*) AS n,
        AVG(c.lat) AS lat,AVG(c.lng) AS lng FROM complaints c JOIN wards w ON w.ward_id=c.ward_id
        WHERE c.lat IS NOT NULL AND c.status<>'Rejected' AND c.created_at>=date('now','-90 day')
        GROUP BY c.ward_id,c.category,ROUND(c.lat,3),ROUND(c.lng,3) HAVING n>=3 ORDER BY n DESC LIMIT 30"""))


@extras_bp.get("/reports/monthly")
@login_required(*ADMINS)
def monthly(conn, user):
    month = request.args.get("month", "")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        return jsonify({"error": "Choose a month"}), 400
    rows = scoped(conn, user, """SELECT c.ward_id,w.ward_name,COUNT(*) AS reported,
        SUM(c.status='Resolved') AS resolved,SUM(c.escalated) AS escalated,ROUND(AVG(c.rating),1) AS rating
        FROM complaints c JOIN wards w ON w.ward_id=c.ward_id
        WHERE substr(c.created_at,1,7)=? AND c.is_demo=0 GROUP BY c.ward_id""", (month,))
    out = io.StringIO()
    out.write("\ufeff")  # so Excel reads it as UTF-8
    w = csv.writer(out)
    w.writerow(["Ward ID", "Ward", "Reported", "Resolved", "Escalated", "Rating"])
    w.writerows(r.values() for r in rows)
    resp = make_response(out.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=gapsight_%s.csv" % month
    return resp