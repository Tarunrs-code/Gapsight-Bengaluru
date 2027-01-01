"""Target time per category. An open complaint that misses it goes to the city administration.

The city admin can change the hours in the app; these are only the starting values.
"""
from datetime import datetime, timedelta

from backend.services import zones

DEFAULT_HOURS = {
    "Roads & potholes": 168, "Water supply": 48, "Sewage & drainage": 48, "Garbage & sanitation": 48,
    "Streetlights & electricity": 72, "Healthcare facility": 72, "School / education": 168,
    "Public toilets": 72, "Parks & public spaces": 168, "Footpaths & encroachment": 168, "Other": 120,
}


def _now():
    return datetime.now().isoformat(timespec="seconds")


def hours_for(db, category):
    row = db.execute("SELECT value FROM settings WHERE key=?", ("sla:" + category,)).fetchone()
    return int(row["value"]) if row else DEFAULT_HOURS.get(category, 120)


def due_at(db, category):
    return (datetime.now() + timedelta(hours=hours_for(db, category))).isoformat(timespec="seconds")


def is_overdue(c):
    return bool(c["due_at"]) and c["status"] in zones.OPEN_STATUSES and c["due_at"] < _now()


def escalate_overdue(db):
    """There is no background scheduler: this runs whenever a signed-in page asks for data."""
    ts = _now()
    rows = db.execute(
        "SELECT id,public_id,ward_id FROM complaints WHERE escalated=0 AND due_at<? AND status IN (%s)"
        % ",".join("?" * len(zones.OPEN_STATUSES)), (ts, *zones.OPEN_STATUSES)).fetchall()
    reason = "Missed the target time - automatically escalated to city administration"
    for r in rows:
        done = db.execute("UPDATE complaints SET escalated=1,escalated_at=?,escalation_reason=?,updated_at=? "
                          "WHERE id=? AND escalated=0", (ts, reason, ts, r["id"]))
        if not done.rowcount:
            continue  # another request escalated it first
        db.execute("INSERT INTO complaint_events(complaint_id,kind,note,created_at) VALUES(?,?,?,?)",
                   (r["id"], "escalated", reason, ts))
        users = db.execute("SELECT id FROM users WHERE role='HIGHER_ADMIN' AND active=1 "
                           "UNION SELECT user_id FROM ward_assignments WHERE ward_id=?", (r["ward_id"],)).fetchall()
        for u in users:
            zones.notify(db, u["id"], "Complaint overdue", "%s was escalated: target time missed" % r["public_id"])
    if rows:
        db.commit()