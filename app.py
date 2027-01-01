import os

from flask import Flask, jsonify, redirect, render_template, request

from config import Config
from backend.db import init_db
from backend.routes.auth import ROLE_HOME, auth_bp, current_user
from backend.routes.city import city_bp
from backend.routes.extras import extras_bp
from backend.routes.complaints import complaints_bp
from backend.services.geo import WardIndex

PAGES = {"/citizen": "CITIZEN", "/ward": "LOCAL_ADMIN", "/city": "HIGHER_ADMIN"}


def create_app(config=None):
    app = Flask(__name__, template_folder="frontend/templates", static_folder="frontend/static")
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    init_db(app.config)
    app.wards = WardIndex(app.config["WARDS_FILE"])
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(complaints_bp, url_prefix="/api")
    app.register_blueprint(city_bp, url_prefix="/api")

    app.register_blueprint(extras_bp, url_prefix="/api")

    @app.before_request
    def same_origin():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
                return jsonify({"error": "Cross-origin request rejected"}), 403

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        if request.path in PAGES or request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
        return resp

    @app.get("/")
    def login_page():
        u = current_user()
        return redirect(ROLE_HOME[u["role"]]) if u else render_template("login.html")

    @app.get("/register")
    def register_page():
        return render_template("register.html")

    @app.get("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html")

    for path, role in PAGES.items():
        def view(path=path, role=role):
            u = current_user()
            if not u:
                return redirect("/")
            if u["role"] != role:
                return redirect(ROLE_HOME[u["role"]])
            return render_template({"CITIZEN": "citizen.html", "LOCAL_ADMIN": "ward.html", "HIGHER_ADMIN": "city.html"}[role])
        app.add_url_rule(path, endpoint="page" + path.strip("/"), view_func=view)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.errorhandler(404)
    def nf(e):
        return (jsonify({"error": "Not found"}), 404) if request.path.startswith("/api/") else (redirect("/"))

    @app.errorhandler(413)
    def big(e):
        return jsonify({"error": "File too large (max 8 MB)"}), 413

    return app


# if __name__ == "__main__":
#     app = create_app()
#     app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("GAPSIGHT_DEBUG") == "1")
app = create_app()
if __name__ == "__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT", 5000)), debug=False)