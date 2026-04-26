"""
app/factory.py  —  Flask application factory.

Creates the app, registers all blueprints, attaches request middleware,
wires up the async indexing queue, and initialises the database.
"""
import time

from flask import Flask, jsonify, request, g

from app.config  import Config
from app.core.db import init_db
from app.core.queue import start_worker
from app.services.document import register_queue_handlers
from app.api import documents_bp, search_bp, tenants_bp, health_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # ── Database + async queue ────────────────────────────────────────────────
    with app.app_context():
        init_db()

    register_queue_handlers()
    start_worker()

    # ── Blueprints ────────────────────────────────────────────────────────────
    PREFIX = "/api/v1"
    app.register_blueprint(documents_bp, url_prefix=PREFIX)
    app.register_blueprint(search_bp,    url_prefix=PREFIX)
    app.register_blueprint(tenants_bp,   url_prefix=PREFIX)
    app.register_blueprint(health_bp)

    # ── Request timing ────────────────────────────────────────────────────────
    @app.before_request
    def _start():
        g._t0 = time.perf_counter()

    @app.after_request
    def _finish(response):
        if hasattr(g, "_t0"):
            ms = round((time.perf_counter() - g._t0) * 1000, 2)
            response.headers["X-Response-Time-Ms"] = str(ms)
        response.headers["X-Service"] = Config.APP_NAME
        response.headers["X-Version"] = Config.VERSION
        response.headers["Access-Control-Allow-Origin"]  = "*"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, X-API-Key, Authorization"
        )
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, DELETE, OPTIONS"
        )
        return response

    # ── CORS preflight + 404 fallback ─────────────────────────────────────────
    @app.route("/<path:path>", methods=["GET", "POST", "DELETE", "OPTIONS"])
    def _catch_all(path):
        if request.method == "OPTIONS":
            return jsonify({}), 200
        return jsonify({"error": "Not found", "path": f"/{path}"}), 404

    # ── Error handlers ────────────────────────────────────────────────────────
    @app.errorhandler(400)
    def _bad_request(e):
        return jsonify({"error": "Bad request", "detail": str(e)}), 400

    @app.errorhandler(405)
    def _method_not_allowed(e):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def _internal(e):
        return jsonify({"error": "Internal server error"}), 500

    # ── Root ──────────────────────────────────────────────────────────────────
    @app.route("/", methods=["GET"])
    def _root():
        return jsonify({
            "service":  Config.APP_NAME,
            "version":  Config.VERSION,
            "health":   "/health",
            "metrics":  "/metrics",
            "endpoints": {
                "POST   /api/v1/documents":           "Index a document",
                "GET    /api/v1/documents":           "List documents",
                "GET    /api/v1/documents/{id}":      "Get document",
                "DELETE /api/v1/documents/{id}":      "Delete document",
                "GET    /api/v1/search?q={query}":    "Full-text search",
                "POST   /api/v1/tenants":             "Create tenant (admin)",
                "GET    /api/v1/tenants/{id}/stats":  "Tenant stats",
                "POST   /api/v1/auth/token":          "Get JWT token",
            }
        })

    return app
