import os, secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _secret():
    key = os.environ.get("GAPSIGHT_SECRET_KEY")
    if key:
        return key
    # No key supplied: create one once and keep it, so sessions survive restarts.
    path = os.path.join(BASE_DIR, "database", ".secret_key")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    return open(path).read().strip()


class Config:
    SECRET_KEY = _secret()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("GAPSIGHT_COOKIE_SECURE", "false").lower() == "true"
    DATABASE_PATH = os.environ.get("GAPSIGHT_DB", os.path.join(BASE_DIR, "database", "gapsight.db"))
    UPLOAD_DIR = os.path.join(BASE_DIR, "data", "uploads")
    WARDS_FILE = os.path.join(BASE_DIR, "data", "bbmp_wards.geojson")
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024
    LOGIN_MAX_ATTEMPTS = 6
    LOGIN_WINDOW_SECONDS = 900
