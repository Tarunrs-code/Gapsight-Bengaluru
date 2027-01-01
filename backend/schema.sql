PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS wards (
    ward_id TEXT PRIMARY KEY,
    ward_no INTEGER NOT NULL,
    ward_name TEXT NOT NULL,
    area_sq_km REAL,
    lat REAL, lng REAL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('CITIZEN','LOCAL_ADMIN','HIGHER_ADMIN')),
    phone TEXT,
    ward_id TEXT REFERENCES wards(ward_id),
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

-- Which wards a local (ward-level) officer is responsible for.
CREATE TABLE IF NOT EXISTS ward_assignments (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ward_id TEXT NOT NULL REFERENCES wards(ward_id),
    PRIMARY KEY (user_id, ward_id)
);

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL UNIQUE,
    citizen_id INTEGER NOT NULL REFERENCES users(id),
    ward_id TEXT NOT NULL REFERENCES wards(ward_id),
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    location_text TEXT,
    lat REAL, lng REAL,
    photo TEXT,
    suggested_priority TEXT NOT NULL CHECK(suggested_priority IN ('HIGH','MEDIUM','LOW')),
    priority TEXT NOT NULL CHECK(priority IN ('HIGH','MEDIUM','LOW')),
    status TEXT NOT NULL DEFAULT 'Submitted'
        CHECK(status IN ('Submitted','Under Review','In Progress','Resolved','Rejected','Reopened')),
    escalated INTEGER NOT NULL DEFAULT 0,
    escalated_at TEXT,
    escalation_reason TEXT,
    resolution_note TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    due_at TEXT,
    after_photo TEXT,
    rating INTEGER CHECK(rating BETWEEN 1 AND 5)
);

-- Citizens who said "Me too" on someone else's complaint.
CREATE TABLE IF NOT EXISTS complaint_supports (
    complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (complaint_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_complaints_ward ON complaints(ward_id, status);
CREATE INDEX IF NOT EXISTS idx_complaints_citizen ON complaints(citizen_id);

CREATE TABLE IF NOT EXISTS complaint_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    actor_id INTEGER REFERENCES users(id),
    kind TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    complaint_id INTEGER,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER,
    action TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);