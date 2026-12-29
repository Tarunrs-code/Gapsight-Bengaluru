"""Zone logic: a ward's colour comes from the weighted count of its OPEN complaints.

GREEN  : score <  orange_threshold
ORANGE : orange_threshold <= score < red_threshold   -> handled by the ward (local) officer
RED    : score >= red_threshold                      -> escalated to the city (higher) admin

Score = 3 x HIGH + 2 x MEDIUM + 1 x LOW open complaints. Thresholds are editable.
"""
from backend.db import now

OPEN_STATUSES = ("Submitted", "Under Review", "In Progress", "Reopened")
WEIGHTS = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
_OPEN_SQL = "(" + ",".join("'%s'" % s for s in OPEN_STATUSES) + ")"


def get_thresholds(db):
    rows = {r["key"]: r["value"] for r in db.execute("SELECT key,value FROM settings")}
    return float(rows["orange_threshold"]), float(rows["red_threshold"])


def zone_for(score, orange, red):
    if score >= red:
        return "RED"
    if score >= orange:
        return "ORANGE"
    return "GREEN"


def ward_scores(db, ward_id=None):
    """Return {ward_id: dict(score, open, escalated_open, total)} for every ward."""
    sql = """SELECT ward_id,
        SUM(CASE WHEN status IN %s THEN (CASE priority WHEN 'HIGH' THEN 3 WHEN 'MEDIUM' THEN 2 ELSE 1 END) ELSE 0 END) AS score,
        SUM(CASE WHEN status IN %s THEN 1 ELSE 0 END) AS open_count,
        SUM(CASE WHEN status IN %s AND escalated=1 THEN 1 ELSE 0 END) AS escalated_open,
        COUNT(*) AS total,
        SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) AS resolved
        FROM complaints {where} GROUP BY ward_id""" % (_OPEN_SQL, _OPEN_SQL, _OPEN_SQL)
    if ward_id:
        rows = db.execute(sql.format(where="WHERE ward_id=?"), (ward_id,)).fetchall()
    else:
        rows = db.execute(sql.format(where="")).fetchall()
    return {r["ward_id"]: {"score": r["score"] or 0, "open": r["open_count"] or 0,
                           "escalated_open": r["escalated_open"] or 0,
                           "total": r["total"], "resolved": r["resolved"] or 0} for r in rows}


def ward_zone(db, ward_id):
    orange, red = get_thresholds(db)
    s = ward_scores(db, ward_id).get(ward_id, {"score": 0})
    return zone_for(s["score"], orange, red), s["score"]


def notify(db, user_id, title, message, complaint_id=None):
    db.execute("INSERT INTO notifications(user_id,title,message,complaint_id,created_at) VALUES(?,?,?,?,?)",
               (user_id, title, message, complaint_id, now()))


def refresh_ward(db, ward_id):
    """Auto-escalate every open complaint of a ward that has turned RED.

    Called after any change that can move a ward's score. Escalation is sticky:
    once escalated, a complaint stays with the city admin until resolved or
    explicitly returned to the ward officer.
    Returns the number of complaints newly escalated.
    """
    zone, score = ward_zone(db, ward_id)
    if zone != "RED":
        return 0
    rows = db.execute(
        "SELECT id,public_id FROM complaints WHERE ward_id=? AND escalated=0 AND status IN %s" % _OPEN_SQL,
        (ward_id,)).fetchall()
    if not rows:
        return 0
    ts = now()
    reason = "Ward turned RED (score %d) - automatically escalated to city administration" % score
    for r in rows:
        db.execute("UPDATE complaints SET escalated=1, escalated_at=?, escalation_reason=?, updated_at=? WHERE id=?",
                   (ts, reason, ts, r["id"]))
        db.execute("INSERT INTO complaint_events(complaint_id,actor_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                   (r["id"], None, "escalated", reason, ts))
    ward = db.execute("SELECT ward_name FROM wards WHERE ward_id=?", (ward_id,)).fetchone()
    targets = [u["id"] for u in db.execute("SELECT id FROM users WHERE role='HIGHER_ADMIN' AND active=1")]
    targets += [u["user_id"] for u in db.execute("SELECT user_id FROM ward_assignments WHERE ward_id=?", (ward_id,))]
    for uid in set(targets):
        notify(db, uid, "Ward turned RED",
               "%s (%s): %d open complaint(s) escalated to city administration." % (ward["ward_name"], ward_id, len(rows)))
    return len(rows)


def refresh_all(db):
    for ward_id in ward_scores(db):
        refresh_ward(db, ward_id)
