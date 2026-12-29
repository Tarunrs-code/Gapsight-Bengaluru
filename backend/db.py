import json
import os
import sqlite3
from datetime import datetime


def now():
    return datetime.now().isoformat(timespec="seconds")


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


DEFAULT_SETTINGS = {
    # Weighted "open complaint points" per ward. HIGH=3, MEDIUM=2, LOW=1 points each.
    "orange_threshold": "6",
    "red_threshold": "15",
}


def init_db(app_config):
    os.makedirs(os.path.dirname(app_config["DATABASE_PATH"]), exist_ok=True)
    db = connect(app_config["DATABASE_PATH"])
    with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:
        db.executescript(f.read())
    for key, value in DEFAULT_SETTINGS.items():
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
    if db.execute("SELECT COUNT(*) FROM wards").fetchone()[0] == 0:
        with open(app_config["WARDS_FILE"], encoding="utf-8") as f:
            for feat in json.load(f)["features"]:
                p = feat["properties"]
                db.execute(
                    "INSERT INTO wards(ward_id,ward_no,ward_name,area_sq_km,lat,lng) VALUES(?,?,?,?,?,?)",
                    (p["ward_id"], p["ward_no"], p["ward_name"], p["area_sq_km"], p["lat"], p["lng"]))
    db.commit()
    db.close()
