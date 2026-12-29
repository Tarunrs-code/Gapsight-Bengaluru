import re
import time
from collections import defaultdict, deque
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import connect, now

auth_bp = Blueprint("auth", __name__)
ROLE_HOME = {"CITIZEN": "/citizen", "LOCAL_ADMIN": "/ward", "HIGHER_ADMIN": "/city"}
ROLE_LABEL = {"CITIZEN": "Citizen", "LOCAL_ADMIN": "Ward officer", "HIGHER_ADMIN": "City administrator"}
_attempts = defaultdict(deque)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def db():
    return connect(current_app.config["DATABASE_PATH"])


def audit(conn, action, detail=""):
    conn.execute("INSERT INTO audit_log(actor_id,action,detail,created_at) VALUES(?,?,?,?)",
                 (session.get("user_id"), action, detail, now()))


def current_user(conn=None):
    uid = session.get("user_id")
    if not uid:
        return None
    own = conn is None
    conn = conn or db()
    try:
        row = conn.execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
        return row
    finally:
        if own:
            conn.close()


def assigned_wards(conn, user_id):
    return {r["ward_id"] for r in conn.execute("SELECT ward_id FROM ward_assignments WHERE user_id=?", (user_id,))}


def login_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            conn = db()
            try:
                user = current_user(conn)
                if not user:
                    return jsonify({"error": "Please sign in"}), 401
                if roles and user["role"] not in roles:
                    return jsonify({"error": "You do not have permission for this action"}), 403
                return fn(conn, user, *a, **kw)
            finally:
                conn.close()
        return wrapper
    return deco


def public_user(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"],
            "role_label": ROLE_LABEL[u["role"]], "ward_id": u["ward_id"], "home": ROLE_HOME[u["role"]]}


@auth_bp.post("/login")
def login():
    p = request.get_json(silent=True) or {}
    email = str(p.get("email", "")).strip().lower()
    password = str(p.get("password", ""))
    portal = str(p.get("portal") or "").upper()  # which of the 3 logins was used
    key = (request.remote_addr, email)
    q = _attempts[key]
    cutoff = time.time() - current_app.config["LOGIN_WINDOW_SECONDS"]
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= current_app.config["LOGIN_MAX_ATTEMPTS"]:
        return jsonify({"error": "Too many attempts. Try again in a few minutes."}), 429
    conn = db()
    try:
        u = conn.execute("SELECT * FROM users WHERE email=? AND active=1", (email,)).fetchone()
        if not u or not check_password_hash(u["password_hash"], password):
            q.append(time.time())
            return jsonify({"error": "Incorrect email or password"}), 401
        if portal and portal != u["role"]:
            return jsonify({"error": "This account belongs to the %s login. Use the matching tab." % ROLE_LABEL[u["role"]]}), 403
        q.clear()
        session.clear()
        session["user_id"] = u["id"]
        session.permanent = False
        audit(conn, "login", email)
        conn.commit()
        return jsonify(public_user(u))
    finally:
        conn.close()


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@auth_bp.get("/me")
def me():
    u = current_user()
    if not u:
        return jsonify({"authenticated": False})
    data = public_user(u)
    data["authenticated"] = True
    if u["role"] == "LOCAL_ADMIN":
        conn = db()
        try:
            data["wards"] = sorted(assigned_wards(conn, u["id"]))
        finally:
            conn.close()
    return jsonify(data)


@auth_bp.post("/register")
def register():
    """Citizen self-registration. Officer accounts are created only by the city admin."""
    p = request.get_json(silent=True) or {}
    name = str(p.get("name", "")).strip()[:100]
    email = str(p.get("email", "")).strip().lower()
    password = str(p.get("password", ""))
    ward_id = str(p.get("ward_id", "")).strip() or None
    phone = str(p.get("phone", "")).strip()[:20]
    if len(name) < 2:
        return jsonify({"error": "Please enter your name"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Enter a valid email address"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    conn = db()
    try:
        if ward_id and not conn.execute("SELECT 1 FROM wards WHERE ward_id=?", (ward_id,)).fetchone():
            return jsonify({"error": "Choose a valid ward"}), 400
        if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            return jsonify({"error": "An account with this email already exists"}), 409
        cur = conn.execute(
            "INSERT INTO users(name,email,password_hash,role,phone,ward_id,created_at) VALUES(?,?,?,?,?,?,?)",
            (name, email, generate_password_hash(password), "CITIZEN", phone, ward_id, now()))
        audit(conn, "register", email)
        conn.commit()
        session.clear()
        session["user_id"] = cur.lastrowid
        u = conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        return jsonify(public_user(u)), 201
    finally:
        conn.close()
