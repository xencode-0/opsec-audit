"""Local web interface. Answers are scored in memory and never written to disk."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Any

from flask import Flask, Response, jsonify, render_template, request

from . import __version__
from .catalog import Catalog, load_catalog
from .reports import FORMATS
from .scoring import AnswerError, Assessment, assess

MAX_BODY_BYTES = 64 * 1024
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def _assess_request(catalog: Catalog) -> Assessment:
    payload: Any = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise AnswerError("Send a JSON object with 'answers' and 'profile'")
    return assess(catalog, payload.get("answers", {}), payload.get("profile", "everyday"))


def create_app(catalog: Catalog | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    catalog = catalog or load_catalog()

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(AnswerError)
    def handle_answer_error(error: AnswerError) -> tuple[Response, int]:
        return jsonify(error=str(error)), 400

    @app.errorhandler(413)
    def handle_too_large(_: Exception) -> tuple[Response, int]:
        return jsonify(error="The request is too large"), 413

    @app.get("/")
    def index() -> str:
        return render_template("index.html", version=__version__)

    @app.get("/api/checklist")
    def checklist() -> Response:
        return jsonify(
            version=catalog.version,
            profiles=[asdict(p) for p in catalog.profiles.values()],
            categories=[asdict(c) for c in catalog.categories.values()],
            questions=[
                {"id": q.id, "category": q.category, "text": q.text, "why": q.why, "critical": q.weight == 5}
                for q in catalog.questions.values()
            ],
        )

    @app.post("/api/assess")
    def assess_answers() -> Response:
        return jsonify(_assess_request(catalog).to_dict())

    @app.post("/api/report/<name>")
    def report(name: str) -> Response | tuple[Response, int]:
        report_format = FORMATS.get(name)
        if report_format is None:
            return jsonify(error="Unknown report format"), 404
        today = date.today()
        body = report_format.render(_assess_request(catalog), today)
        filename = f"opsec-report-{today.isoformat()}.{report_format.extension}"
        return Response(
            body,
            mimetype=report_format.mimetype,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app
