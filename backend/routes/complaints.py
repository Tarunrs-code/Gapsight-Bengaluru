import math
import os
import uuid


from flask import Blueprint, current_app, jsonify, request, send_file
from werkzeug.utils import secure_filename

from backend.db import now
from backend.routes.auth import assigned_wards, audit, login_required
from backend.services import ai, deadlines, zones
from backend.services.triage import CATEGORIES, suggest_priority
from backend.services import photo_check

complaints_bp = Blueprint("complaints", __name__)
STATUSES = ("Submitted", "Under Review", "In Progress", "Resolved", "Rejected", "Reopened")
PRIORITIES = ("HIGH", "MEDIUM", "LOW")
ADMINS = ("LOCAL_ADMIN", "HIGHER_ADMIN")
NEARBY_METRES = 300


def handler_of(c):
    return "City administration" if c["escalated"] else "Ward officer"


def shape_row(r, user, conn):
    d = dict(r)
    d["handler"] = handler_of(r)
    d["can_edit"] = can_edit(conn, user, r)
    d["has_photo"] = bool(r["photo"])
    d.pop("photo", None)
    d["has_after_photo"] = bool(r["after_photo"])
    d.pop("after_photo", None)
    d["overdue"] = deadlines.is_overdue(r)
    d["supporters"] = conn.execute("SELECT COUNT(*) FROM complaint_supports WHERE complaint_id=?", (r["id"],)).fetchone()[0]
    if user["role"] != "HIGHER_ADMIN":
        d.pop("citizen_id", None)
        if user["role"] == "CITIZEN":
            d.pop("citizen_name", None)
    return d


def can_edit(conn, user, c):
    if user["role"] == "HIGHER_ADMIN":
        return True
    if user["role"] == "LOCAL_ADMIN":
        # A ward officer works only on non-escalated complaints inside their wards.
        return (not c["escalated"]) and c["ward_id"] in assigned_wards(conn, user["id"])
    return False


def can_view(conn, user, c):
    if user["role"] == "HIGHER_ADMIN":
        return True
    if user["role"] == "LOCAL_ADMIN":
        return c["ward_id"] in assigned_wards(conn, user["id"])
    return c["citizen_id"] == user["id"]


SELECT = """SELECT c.id,c.citizen_id,c.public_id,c.ward_id,w.ward_name,c.category,c.description,c.location_text,c.lat,c.lng,
    c.suggested_priority,c.priority,c.status,c.escalated,c.escalated_at,c.escalation_reason,c.resolution_note,
    c.created_at,c.updated_at,c.resolved_at,c.photo,c.after_photo,c.due_at,c.rating,c.is_demo,u.name AS citizen_name
    FROM complaints c JOIN wards w ON w.ward_id=c.ward_id JOIN users u ON u.id=c.citizen_id"""


@complaints_bp.get("/categories")
def categories():
    return jsonify(CATEGORIES)


def image_extension(upload):
    """File extension for a real PNG, JPG or WEBP upload, else None."""
    head = upload.stream.read(16)
    upload.stream.seek(0)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return ".webp"
    return None


@complaints_bp.post("/complaints")
@login_required("CITIZEN")
def create(conn, user):
    data = request.form if request.form else (request.get_json(silent=True) or {})
    category = str(data.get("category", "")).strip()
    description = str(data.get("description", "")).strip()
    ward_id = str(data.get("ward_id", "")).strip()
    lat, lng = data.get("lat") or None, data.get("lng") or None
    try:
        lat = float(lat) if lat is not None else None
        lng = float(lng) if lng is not None else None
    except ValueError:
        return jsonify({"error": "Invalid location"}), 400
    if category not in CATEGORIES:
        return jsonify({"error": "Choose a category"}), 400
    if len(description) < 15:
        return jsonify({"error": "Please describe the issue in at least 15 characters"}), 400
    if len(description) > 2000:
        return jsonify({"error": "Description is too long (max 2000 characters)"}), 400
    if lat is not None and lng is not None and not ward_id:
        ward_id = current_app.wards.locate(lat, lng) or ""
        if not ward_id:
            return jsonify({"error": "That location is outside Bengaluru's BBMP wards. Pick the ward manually."}), 400
    if not conn.execute("SELECT 1 FROM wards WHERE ward_id=?", (ward_id,)).fetchone():
        return jsonify({"error": "Choose the ward where the issue is"}), 400

    photo = None
    upload = request.files.get("photo")
    if upload and upload.filename:
        ext = image_extension(upload)
        if not ext:
            return jsonify({"error": "Photo must be a PNG, JPG or WEBP image"}), 400
        if photo_check.is_relevant(upload, category + ": " + description) is False:
            return jsonify({"error": "Irrelevant image. Upload a photo of the issue."}), 400
        os.makedirs(current_app.config["UPLOAD_DIR"], exist_ok=True)
        photo = secure_filename(uuid.uuid4().hex + ext)
        upload.save(os.path.join(current_app.config["UPLOAD_DIR"], photo))

    priority, hits = suggest_priority(description, category)
    image = None
    if photo:
        with open(os.path.join(current_app.config["UPLOAD_DIR"], photo), "rb") as f:
            image = f.read()
    others = [{"id": r["public_id"], "text": r["description"][:300], "location": r["location_text"]}
              for r in conn.execute("SELECT public_id,description,location_text FROM complaints WHERE ward_id=? "
                                    "AND status IN ('Submitted','Under Review','In Progress','Reopened') "
                                    "ORDER BY id DESC LIMIT 30", (ward_id,))]
    media = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}.get((photo or "").rsplit(".", 1)[-1])
    result = ai.analyse(description, category, str(data.get("location_text", ""))[:250],
                        CATEGORIES, others, image, media)
    if result and result.get("priority") in PRIORITIES:
        priority = result["priority"]  # otherwise the keyword rule stays
    ts, public_id = now(), "GS-" + uuid.uuid4().hex[:8].upper()
    cur = conn.execute(
        """INSERT INTO complaints(public_id,citizen_id,ward_id,category,description,location_text,lat,lng,photo,
           suggested_priority,priority,created_at,updated_at,due_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (public_id, user["id"], ward_id, category, description, str(data.get("location_text", ""))[:250],
         lat, lng, photo, priority, priority, ts, ts, deadlines.due_at(conn, category)))
    cid = cur.lastrowid
    irrelevant = bool(photo and result and result.get("photo_matches") is False)
    reason = "Irrelevant photo: it does not show the reported problem (AI check)."
    conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,to_status,note,created_at) VALUES(?,?,?,?,?,?)",
                 (cid, user["id"], "created", "Submitted", "Complaint submitted", ts))
    if result:
        conn.execute("INSERT INTO complaint_events(complaint_id,kind,note,created_at) VALUES(?,?,?,?)",
                     (cid, "ai", ai.officer_note(result, [o["id"] for o in others], bool(photo)), ts))
    if photo and not result:
        conn.execute("INSERT INTO complaint_events(complaint_id,kind,note,created_at) VALUES(?,?,?,?)",
                     (cid, "ai", "Photo NOT verified: the AI check was unavailable. Please check it yourself.", ts))
    for a in conn.execute("SELECT user_id FROM ward_assignments WHERE ward_id=?", (ward_id,)):
        zones.notify(conn, a["user_id"], "New complaint", "%s: %s" % (public_id, category), cid)
    if irrelevant:
        conn.execute("UPDATE complaints SET status='Rejected',resolution_note=? WHERE id=?", (reason, cid))
        conn.execute("INSERT INTO complaint_events(complaint_id,kind,from_status,to_status,note,created_at) VALUES(?,?,?,?,?,?)",
                     (cid, "status", "Submitted", "Rejected", reason, ts))
    escalated = zones.refresh_ward(conn, ward_id)
    conn.commit()
    row = conn.execute("SELECT escalated FROM complaints WHERE id=?", (cid,)).fetchone()
    zone, score = zones.ward_zone(conn, ward_id)
    return jsonify({"id": public_id, "ward_id": ward_id, "suggested_priority": priority, "indicators": hits,
                    "handled_by": "City administration" if row["escalated"] else "Ward officer",
                    "ward_zone": zone, "rejected_reason": reason if irrelevant else None}), 201


@complaints_bp.get("/complaints")
@login_required("CITIZEN", *ADMINS)
def list_complaints(conn, user):
    deadlines.escalate_overdue(conn)
    where, params = [], []
    if user["role"] == "CITIZEN":
        where.append("c.citizen_id=?")
        params.append(user["id"])
    elif user["role"] == "LOCAL_ADMIN":
        wards = assigned_wards(conn, user["id"])
        if not wards:
            return jsonify([])
        where.append("c.ward_id IN (%s)" % ",".join("?" * len(wards)))
        params += sorted(wards)
    a = request.args
    if a.get("status") == "open":
        where.append("(c.status IN ('Submitted','Under Review','In Progress','Reopened') "
                     "OR (c.status='Rejected' AND c.resolution_note LIKE 'Irrelevant photo%'))")
    elif a.get("status") in STATUSES:
        where.append("c.status=?")
        params.append(a["status"])
    if a.get("category"):
        where.append("c.category=?")
        params.append(a["category"])
    if a.get("ward_id"):
        where.append("c.ward_id=?")
        params.append(a["ward_id"])
    if a.get("priority") in PRIORITIES:
        where.append("c.priority=?")
        params.append(a["priority"])
    if a.get("handler") == "city":
        where.append("c.escalated=1")
    elif a.get("handler") == "ward":
        where.append("c.escalated=0")
    if a.get("q"):
        where.append("(c.public_id LIKE ? OR c.description LIKE ? OR w.ward_name LIKE ?)")
        params += ["%" + a["q"] + "%"] * 3
    sql = SELECT + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY c.escalated DESC, CASE c.priority WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END, c.created_at DESC LIMIT 500"
    if user["role"] == "CITIZEN":
        sql = sql.replace("c.escalated DESC, ", "").replace("CASE c.priority WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END, ", "")
    rows = conn.execute(sql, params).fetchall()
    return jsonify([shape_row(r, user, conn) for r in rows])


def _fetch(conn, public_id):
    return conn.execute(SELECT + " WHERE c.public_id=?", (public_id,)).fetchone()


@complaints_bp.get("/complaints/<public_id>")
@login_required("CITIZEN", *ADMINS)
def detail(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c):
        return jsonify({"error": "Complaint not found"}), 404
    d = shape_row(c, user, conn)
    d["events"] = [dict(e) for e in conn.execute(
        """SELECT e.kind,e.from_status,e.to_status,e.note,e.created_at,
           COALESCE(u.name,'System') AS actor FROM complaint_events e
           LEFT JOIN users u ON u.id=e.actor_id WHERE e.complaint_id=? ORDER BY e.id""", (c["id"],))]
    if user["role"] == "CITIZEN":  # AI notes are for officers only
        d["events"] = [e for e in d["events"] if e["kind"] != "ai"]
    return jsonify(d)


@complaints_bp.patch("/complaints/<public_id>")
@login_required(*ADMINS)
def update(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c):
        return jsonify({"error": "Complaint not found"}), 404
    if not can_edit(conn, user, c):
        return jsonify({"error": "This complaint was escalated to the city administration. Only they can update it."}), 403
    p = request.get_json(silent=True) or {}
    status = p.get("status", c["status"])
    priority = p.get("priority", c["priority"])
    note = str(p.get("note", "")).strip()[:1000]
    if status not in STATUSES or priority not in PRIORITIES:
        return jsonify({"error": "Invalid status or priority"}), 400
    if status in ("Resolved", "Rejected") and len(note) < 5:
        return jsonify({"error": "Add a short note explaining the resolution or rejection"}), 400
    if status == "Resolved" and c["status"] != "Resolved" and not c["after_photo"]:
        return jsonify({"error": "Upload an 'after' photo before marking this resolved"}), 400
    ts = now()
    resolved_at = ts if status == "Resolved" else None
    conn.execute("""UPDATE complaints SET status=?,priority=?,updated_at=?,resolved_at=?,
                    resolution_note=COALESCE(?,resolution_note) WHERE id=?""",
                 (status, priority, ts, resolved_at, note if status in ("Resolved", "Rejected") else None, c["id"]))
    if status != c["status"]:
        conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,from_status,to_status,note,created_at) VALUES(?,?,?,?,?,?,?)",
                     (c["id"], user["id"], "status", c["status"], status, note, ts))
        zones.notify(conn, c["citizen_id"], "Complaint update", "%s is now %s" % (c["public_id"], status), c["id"])
        for s in conn.execute("SELECT user_id FROM complaint_supports WHERE complaint_id=?", (c["id"],)).fetchall():
            zones.notify(conn, s["user_id"], "Complaint you support", "%s is now %s" % (c["public_id"], status))
        if status == "Reopened":
            conn.execute("UPDATE complaints SET due_at=?,after_photo=NULL,rating=NULL WHERE id=?",
                         (deadlines.due_at(conn, c["category"]), c["id"]))
    if priority != c["priority"]:
        conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                     (c["id"], user["id"], "priority", "Priority changed %s -> %s" % (c["priority"], priority), ts))
    audit(conn, "complaint.update", "%s %s/%s" % (public_id, status, priority))
    zones.refresh_ward(conn, c["ward_id"])
    conn.commit()
    return jsonify(shape_row(_fetch(conn, public_id), user, conn))


@complaints_bp.post("/complaints/<public_id>/escalation")
@login_required(*ADMINS)
def escalation(conn, user, public_id):
    """Ward officers can escalate manually; only the city admin can return a complaint."""
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c):
        return jsonify({"error": "Complaint not found"}), 404
    p = request.get_json(silent=True) or {}
    action = p.get("action")
    note = str(p.get("note", "")).strip()[:500]
    ts = now()
    if action == "escalate":
        if c["escalated"]:
            return jsonify({"error": "Already escalated"}), 400
        if len(note) < 5:
            return jsonify({"error": "Add a reason for escalating"}), 400
        conn.execute("UPDATE complaints SET escalated=1,escalated_at=?,escalation_reason=?,updated_at=? WHERE id=?",
                     (ts, "Escalated manually: " + note, ts, c["id"]))
        kind = "escalated"
        for u in conn.execute("SELECT id FROM users WHERE role='HIGHER_ADMIN' AND active=1"):
            zones.notify(conn, u["id"], "Complaint escalated", "%s escalated by %s" % (c["public_id"], user["name"]), c["id"])
    elif action == "return":
        if user["role"] != "HIGHER_ADMIN":
            return jsonify({"error": "Only the city administration can return a complaint"}), 403
        if not c["escalated"]:
            return jsonify({"error": "Complaint is not escalated"}), 400
        conn.execute("UPDATE complaints SET escalated=0,escalated_at=NULL,escalation_reason=NULL,updated_at=? WHERE id=?", (ts, c["id"]))
        # A fresh target time, otherwise an overdue complaint would bounce straight back.
        conn.execute("UPDATE complaints SET due_at=? WHERE id=?", (deadlines.due_at(conn, c["category"]), c["id"]))
        kind = "returned"
        note = note or "Returned to ward officer"
    else:
        return jsonify({"error": "action must be escalate or return"}), 400
    conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                 (c["id"], user["id"], kind, note, ts))
    audit(conn, "complaint." + action, public_id)
    conn.commit()
    return jsonify(shape_row(_fetch(conn, public_id), user, conn))


@complaints_bp.post("/complaints/<public_id>/reopen")
@login_required("CITIZEN")
def reopen(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c):
        return jsonify({"error": "Complaint not found"}), 404
    if c["status"] != "Resolved":
        return jsonify({"error": "Only resolved complaints can be reopened"}), 400
    note = str((request.get_json(silent=True) or {}).get("note", "")).strip()[:500] or "Citizen says the issue is not fixed"
    ts = now()
    conn.execute("UPDATE complaints SET status='Reopened',resolved_at=NULL,after_photo=NULL,rating=NULL,due_at=?,updated_at=? WHERE id=?",
                 (deadlines.due_at(conn, c["category"]), ts, c["id"]))
    conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,from_status,to_status,note,created_at) VALUES(?,?,?,?,?,?,?)",
                 (c["id"], user["id"], "status", "Resolved", "Reopened", note, ts))
    for a in conn.execute("SELECT user_id FROM ward_assignments WHERE ward_id=?", (c["ward_id"],)):
        zones.notify(conn, a["user_id"], "Complaint reopened", c["public_id"], c["id"])
    zones.refresh_ward(conn, c["ward_id"])
    conn.commit()
    return jsonify(shape_row(_fetch(conn, public_id), user, conn))


@complaints_bp.get("/complaints/<public_id>/photo")
@login_required("CITIZEN", *ADMINS)
def photo(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c) or not c["photo"]:
        return jsonify({"error": "Not found"}), 404
    path = os.path.join(current_app.config["UPLOAD_DIR"], os.path.basename(c["photo"]))
    if not os.path.isfile(path):
        return jsonify({"error": "Not found"}), 404
    return send_file(path, conditional=True)


@complaints_bp.post("/complaints/<public_id>/after-photo")
@login_required(*ADMINS)
def upload_after_photo(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_edit(conn, user, c):
        return jsonify({"error": "Complaint not found or not yours to edit"}), 404
    if c["status"] not in zones.OPEN_STATUSES:
        return jsonify({"error": "This complaint is already closed"}), 400
    upload = request.files.get("photo")
    ext = image_extension(upload) if upload and upload.filename else None
    if not ext:
        return jsonify({"error": "Choose a PNG, JPG or WEBP photo"}), 400
    name = uuid.uuid4().hex + ext
    os.makedirs(current_app.config["UPLOAD_DIR"], exist_ok=True)
    upload.save(os.path.join(current_app.config["UPLOAD_DIR"], name))
    ts = now()
    conn.execute("UPDATE complaints SET after_photo=?,updated_at=? WHERE id=?", (name, ts, c["id"]))
    conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                 (c["id"], user["id"], "after photo", "Photo of the completed work uploaded", ts))
    audit(conn, "complaint.after_photo", public_id)
    conn.commit()
    return jsonify({"ok": True})


@complaints_bp.get("/complaints/<public_id>/after-photo")
@login_required("CITIZEN", *ADMINS)
def after_photo(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c) or not c["after_photo"]:
        return jsonify({"error": "Not found"}), 404
    path = os.path.join(current_app.config["UPLOAD_DIR"], os.path.basename(c["after_photo"]))
    if not os.path.isfile(path):
        return jsonify({"error": "Not found"}), 404
    return send_file(path, conditional=True)


def metres(lat1, lng1, lat2, lng2):
    x = math.radians(lng2 - lng1) * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(x, math.radians(lat2 - lat1)) * 6371000


@complaints_bp.get("/complaints/nearby")
@login_required("CITIZEN")
def nearby(conn, user):
    """Other people's open complaints. No names, descriptions or photos are shared."""
    ward_id, category = request.args.get("ward_id", ""), request.args.get("category", "")
    lat, lng = request.args.get("lat", type=float), request.args.get("lng", type=float)
    rows = conn.execute(
        """SELECT c.public_id,c.category,c.status,c.location_text,c.lat,c.lng,c.created_at,
           (SELECT COUNT(*) FROM complaint_supports s WHERE s.complaint_id=c.id) AS supporters,
           EXISTS(SELECT 1 FROM complaint_supports s WHERE s.complaint_id=c.id AND s.user_id=?) AS supported
           FROM complaints c WHERE c.ward_id=? AND c.category=? AND c.citizen_id<>? AND c.status IN
           ('Submitted','Under Review','In Progress','Reopened') ORDER BY c.id DESC LIMIT 100""",
        (user["id"], ward_id, category, user["id"])).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["distance"] = None
        if None not in (lat, lng, r["lat"], r["lng"]):
            d["distance"] = round(metres(lat, lng, r["lat"], r["lng"]))
            if d["distance"] > NEARBY_METRES:
                continue
        del d["lat"], d["lng"]
        out.append(d)
    out.sort(key=lambda d: d["distance"] if d["distance"] is not None else NEARBY_METRES + 1)
    return jsonify(out[:5])


@complaints_bp.post("/complaints/<public_id>/support")
@login_required("CITIZEN")
def support(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or c["status"] not in zones.OPEN_STATUSES:
        return jsonify({"error": "That complaint is no longer open"}), 404
    if c["citizen_id"] == user["id"]:
        return jsonify({"error": "This is your own complaint"}), 400
    conn.execute("INSERT OR IGNORE INTO complaint_supports(complaint_id,user_id,created_at) VALUES(?,?,?)",
                 (c["id"], user["id"], now()))
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM complaint_supports WHERE complaint_id=?", (c["id"],)).fetchone()[0]
    return jsonify({"supporters": n})


@complaints_bp.get("/deadlines")
@login_required(*ADMINS)
def get_deadlines(conn, user):
    return jsonify({cat: deadlines.hours_for(conn, cat) for cat in CATEGORIES})


@complaints_bp.put("/deadlines")
@login_required("HIGHER_ADMIN")
def put_deadlines(conn, user):
    data = request.get_json(silent=True) or {}
    if not data or any(k not in CATEGORIES or type(v) is not int or not 1 <= v <= 2160 for k, v in data.items()):
        return jsonify({"error": "Each target must be a whole number of hours from 1 to 2160"}), 400
    for cat, hours in data.items():
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", ("sla:" + cat, str(hours)))
    audit(conn, "deadlines.update", str(data))
    conn.commit()
    return jsonify({"ok": True})


@complaints_bp.post("/complaints/<public_id>/rating")
@login_required("CITIZEN")
def rate(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_view(conn, user, c):
        return jsonify({"error": "Complaint not found"}), 404
    if c["status"] != "Resolved":
        return jsonify({"error": "Only resolved complaints can be rated"}), 400
    stars = (request.get_json(silent=True) or {}).get("stars")
    if type(stars) is not int or not 1 <= stars <= 5:
        return jsonify({"error": "Choose 1 to 5 stars"}), 400
    conn.execute("UPDATE complaints SET rating=? WHERE id=?", (stars, c["id"]))
    conn.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                 (c["id"], user["id"], "rating", "Citizen confirmed the fix: %d of 5 stars" % stars, now()))
    conn.commit()
    return jsonify({"rating": stars})


@complaints_bp.get("/notifications")
@login_required("CITIZEN", *ADMINS)
def notifications(conn, user):
    deadlines.escalate_overdue(conn)  # pages poll this every minute
    rows = conn.execute("SELECT id,title,message,complaint_id,is_read,created_at FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50", (user["id"],))
    return jsonify([dict(r) for r in rows])


@complaints_bp.post("/notifications/read")
@login_required("CITIZEN", *ADMINS)
def mark_read(conn, user):
    conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user["id"],))
    conn.commit()
    return jsonify({"ok": True})


NO_AI = "AI is not available. Check GEMINI_API_KEY."


@complaints_bp.post("/wards/<ward_id>/summary")
@login_required(*ADMINS)
def ward_summary(conn, user, ward_id):
    if user["role"] == "LOCAL_ADMIN" and ward_id not in assigned_wards(conn, user["id"]):
        return jsonify({"error": "That is not your ward"}), 403
    rows = [dict(r) for r in conn.execute(
        "SELECT public_id,category,priority,status,substr(description,1,300) AS text FROM complaints "
        "WHERE ward_id=? AND status IN ('Submitted','Under Review','In Progress','Reopened') "
        "ORDER BY id DESC LIMIT 40", (ward_id,))]
    if not rows:
        return jsonify({"text": "No open complaints in this ward."})
    text = ai.write("Summarise these newest open complaints of one ward for an officer in under 120 words: "
                    "main problems and what to handle first.", rows)
    return jsonify({"text": text}) if text else (jsonify({"error": NO_AI}), 503)


@complaints_bp.post("/complaints/<public_id>/draft")
@login_required(*ADMINS)
def draft(conn, user, public_id):
    c = _fetch(conn, public_id)
    if not c or not can_edit(conn, user, c):
        return jsonify({"error": "Complaint not found or not yours to edit"}), 404
    text = ai.write("Draft a short polite progress note to the citizen. Do not claim any work was done or "
                    "promise a date.", {"category": c["category"], "description": c["description"], "status": c["status"]})
    return jsonify({"text": text}) if text else (jsonify({"error": NO_AI}), 503)


@complaints_bp.get("/trends")
@login_required(*ADMINS)
def trends(conn, user):
    """Ward and category pairs with more reports in the last 7 days than the 7 before. Plain counting."""
    rows = conn.execute(
        "SELECT c.ward_id,w.ward_name,c.category,"
        "SUM(c.created_at >= strftime('%Y-%m-%dT%H:%M:%S','now','localtime','-7 days')) AS recent,"
        "SUM(c.created_at < strftime('%Y-%m-%dT%H:%M:%S','now','localtime','-7 days')) AS before "
        "FROM complaints c JOIN wards w ON w.ward_id=c.ward_id "
        "WHERE c.created_at >= strftime('%Y-%m-%dT%H:%M:%S','now','localtime','-14 days') "
        "GROUP BY c.ward_id,c.category").fetchall()
    mine = assigned_wards(conn, user["id"]) if user["role"] == "LOCAL_ADMIN" else None
    up = [dict(r) for r in rows if r["recent"] >= 2 and r["recent"] > r["before"]
          and (mine is None or r["ward_id"] in mine)]
    return jsonify(sorted(up, key=lambda r: r["before"] - r["recent"])[:10])