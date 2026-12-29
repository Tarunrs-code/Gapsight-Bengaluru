"""Create the three kinds of login (and optional DEMO complaints so the map has colour).

  python seed.py                  # city admin + 3 ward officers + 1 citizen
  python seed.py --demo           # plus ~400 synthetic complaints (flagged is_demo=1)
  python seed.py --clear-demo     # remove synthetic complaints again

Passwords come from GAPSIGHT_DEMO_PASSWORD (default below). CHANGE THEM before real use.
"""
import os, random, sys, uuid
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from config import Config
from backend.db import connect, init_db, now
from backend.services import zones
from backend.services.triage import CATEGORIES, suggest_priority

PW = os.environ.get("GAPSIGHT_DEMO_PASSWORD", "GapSight@2026")
ACCOUNTS = [
    ("City Administrator", "city@gapsight.local", "HIGHER_ADMIN"),
    ("Ward Officer - North", "north@gapsight.local", "LOCAL_ADMIN"),
    ("Ward Officer - Central", "central@gapsight.local", "LOCAL_ADMIN"),
    ("Ward Officer - South", "south@gapsight.local", "LOCAL_ADMIN"),
    ("Demo Citizen", "citizen@gapsight.local", "CITIZEN"),
    ("Demo Reporter (synthetic)", "demo-reporter@gapsight.local", "CITIZEN"),
]
SAMPLES = [
    ("Roads & potholes", "Large pothole near the junction, two wheelers are skidding"),
    ("Roads & potholes", "Road surface damaged after rain and not repaired for weeks"),
    ("Water supply", "No water for two days in our lane, tankers are the only option"),
    ("Sewage & drainage", "Sewage overflow on the main road, strong smell and mosquitoes"),
    ("Garbage & sanitation", "Garbage pile not collected for a week near the market"),
    ("Streetlights & electricity", "Streetlight not working, the whole stretch is dark at night"),
    ("Public toilets", "Public toilet is broken and locked, no alternative nearby"),
    ("Healthcare facility", "Primary health centre has no doctor on most days"),
    ("School / education", "Government school roof leak makes classrooms unusable in rain"),
    ("Footpaths & encroachment", "Footpath blocked by encroachment, pedestrians forced onto road"),
    ("Parks & public spaces", "Park benches damaged and lights not working"),
    ("Streetlights & electricity", "Exposed wire hanging from a pole near the bus stop, danger to children"),
]


def main():
    cfg = {k: getattr(Config, k) for k in dir(Config) if k.isupper()}
    init_db(cfg)
    db = connect(cfg["DATABASE_PATH"])
    if "--clear-demo" in sys.argv:
        db.execute("DELETE FROM complaints WHERE is_demo=1"); db.commit(); print("demo complaints removed"); return
    ids = {}
    for name, email, role in ACCOUNTS:
        row = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not row:
            cur = db.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                             (name, email, generate_password_hash(PW), role, now()))
            ids[email] = cur.lastrowid
        else:
            ids[email] = row["id"]
    wards = [r["ward_id"] for r in db.execute("SELECT ward_id FROM wards ORDER BY ward_no")]
    thirds = {"north@gapsight.local": wards[:81], "central@gapsight.local": wards[81:162], "south@gapsight.local": wards[162:]}
    for email, ws in thirds.items():
        if not db.execute("SELECT 1 FROM ward_assignments WHERE user_id=?", (ids[email],)).fetchone():
            db.executemany("INSERT INTO ward_assignments(user_id,ward_id) VALUES(?,?)", [(ids[email], w) for w in ws])
    if "--demo" in sys.argv:
        rnd = random.Random(7)
        cit = ids["demo-reporter@gapsight.local"]
        picked = rnd.sample(wards, 80)
        plan = [(w, rnd.randint(9, 16)) for w in picked[:10]] + [(w, rnd.randint(3, 6)) for w in picked[10:40]] + [(w, rnd.randint(1, 2)) for w in picked[40:]]
        for w, n in [(w, n) for w, n in plan for _ in range(n)]:
            cat, text = rnd.choice(SAMPLES)
            pr, _ = suggest_priority(text, cat)
            created = datetime.now() - timedelta(days=rnd.randint(0, 29), hours=rnd.randint(0, 23))
            status = rnd.choices(["Submitted", "Under Review", "In Progress", "Resolved"], [5, 2, 2, 3])[0]
            res = (created + timedelta(hours=rnd.randint(6, 120))).isoformat(timespec="seconds") if status == "Resolved" else None
            ts = created.isoformat(timespec="seconds")
            cur = db.execute("""INSERT INTO complaints(public_id,citizen_id,ward_id,category,description,suggested_priority,priority,
                status,resolved_at,is_demo,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,1,?,?)""",
                (("GS-D" + uuid.uuid4().hex[:7]).upper(), cit, w, cat, text, pr, pr, status, res, ts, ts))
            db.execute("INSERT INTO complaint_events(complaint_id,kind,to_status,note,created_at) VALUES(?,?,?,?,?)",
                       (cur.lastrowid, "created", "Submitted", "Demo complaint", ts))
        zones.refresh_all(db)
        print("demo complaints added (flagged is_demo=1)")
    db.commit()
    print("Accounts ready. Password for all demo accounts:", PW)
    for n, e, r in ACCOUNTS:
        print("  %-14s %-26s %s" % (r, e, n))


if __name__ == "__main__":
    main()
