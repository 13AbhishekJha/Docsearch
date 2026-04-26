"""
app/api/responses.py  —  Standard JSON response helpers.

Keeps all route handlers free of response-formatting boilerplate.
"""
from flask import jsonify


def ok(data: dict, status: int = 200):
    return jsonify(data), status


def created(data: dict):
    return jsonify(data), 201


def no_content():
    return "", 204


def error(message: str, status: int, **extra):
    body = {"error": message, **extra}
    return jsonify(body), status


def validation_error(errors: list[str]):
    return jsonify({"error": "Validation failed", "details": errors}), 422


def not_found(resource: str, id: str):
    return jsonify({"error": f"{resource} not found", "id": id}), 404


def rate_limited(reset_at: int):
    resp = jsonify({"error": "Rate limit exceeded", "reset_at": reset_at})
    resp.status_code = 429
    resp.headers["X-RateLimit-Remaining"] = "0"
    resp.headers["X-RateLimit-Reset"]      = str(reset_at)
    return resp
