# GapSight Bengaluru

Citizens report public-service problems in their ward. Every one of Bengaluru's 243 BBMP wards is coloured
**green / orange / red** by how many complaints are still open. Green and orange wards are handled by a
**ward officer**; when a ward turns **red** its complaints are escalated to the **city administration**.

## Run it (Windows / macOS / Linux)

```
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python seed.py --demo          # creates the 3 kinds of login + sample complaints so the map has colour
python app.py                  # open http://127.0.0.1:5000
```

`python seed.py` (without `--demo`) creates only the accounts. `python seed.py --clear-demo` removes the sample
complaints (they are flagged `is_demo=1` and labelled "demo" in the UI).

| Login tab | Email | Password |
|---|---|---|
| Citizen | citizen@gapsight.local | GapSight@2026 |
| Ward officer | north@ / central@ / south@gapsight.local | GapSight@2026 |
| City admin | city@gapsight.local | GapSight@2026 |

Change these before any real use (`GAPSIGHT_DEMO_PASSWORD` sets the seed password; the city admin can reset officer
passwords). Citizens self-register at `/register`; ward officers are created only by the city admin.

## The three logins

* **Citizen** - report an issue (category, description, ward by name / map click / "use my location", optional photo),
  follow each complaint's history, reopen a complaint that was marked resolved, see the zone map.
* **Ward officer** - queue of open complaints in their assigned wards, update status / priority with a note, escalate
  manually with a reason, see complaints already with the city admin (read-only), map of their wards.
* **City admin** - zone map of Bengaluru with the red-zone queue, all complaints (default view: escalated ones),
  analytics, create/disable ward officers and assign wards, edit the zone thresholds, export CSV.

## Zone rule (editable by the city admin)

Each **open** complaint adds points: HIGH = 3, MEDIUM = 2, LOW = 1. A ward is **orange** from 6 points and **red** from 15.
Resolved and rejected complaints stop counting. When a ward reaches red, every open complaint in it is escalated
automatically (and new ones go straight to the city admin). Escalation is sticky; the city admin can return a complaint
to the ward officer.

## Data

`data/bbmp_wards.geojson` holds 243 BBMP ward polygons derived from the DataMeet / KGIS file
(github.com/datameet/Municipal_Spatial_Data). Check its licence and boundary date before official use.
`scripts/prepare_wards.py` regenerates it.

## Honest limitations

* Complaint priority is a transparent **keyword rule**, not a trained AI model (`backend/services/triage.py` is the
  place to swap in a real classifier).
* Zones count complaints only; they do not account for population or ward size.
* Map tiles need internet (OpenStreetMap). The ward colours work without it.
* SQLite and an in-memory login limiter suit a single server; use a production database and HTTPS
  (`GAPSIGHT_COOKIE_SECURE=true`, `GAPSIGHT_SECRET_KEY=...`) for a real deployment. No email/SMS yet (in-app alerts only).
* Ward officers are assigned to wards by the city admin; BBMP's 8 administrative zones are not in the data used.

## Tests

`python -m pytest -q` - covers role gating, zone calculation, auto-escalation, privacy between citizens and between
ward officers, threshold changes and locating a complaint by coordinates.
