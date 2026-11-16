"""Local web panel: type commands, see the email, copy it with formatting."""

from __future__ import annotations

from flask import Flask, jsonify, request, send_from_directory

from .composer import compose
from .render import to_html, to_text
from .snippets import Shop, load_shop
from .triage import classify, load_rules


def create_app(shop: Shop | None = None) -> Flask:
    app = Flask(__name__, static_folder="static")
    app.config["SHOP"] = shop or load_shop()
    app.config["RULES"] = load_rules()
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/snippets")
    def snippets():
        shop: Shop = app.config["SHOP"]
        rows = [
            {"name": s.name, "kind": s.kind, "summary": s.summary, "colours": s.colours}
            for s in shop.snippets.values()
            if s.kind != "footer"
        ]
        return jsonify(shop=shop.settings.get("shop", {}), snippets=rows)

    @app.post("/api/compose")
    def compose_view():
        shop: Shop = app.config["SHOP"]
        data = request.get_json(silent=True) or {}
        email = compose(str(data.get("line", "")), shop, custom=str(data.get("custom", "")))
        req = email.request
        return jsonify(
            html=to_html(email, shop.settings["style"]),
            text=to_text(email),
            warnings=email.warnings,
            notes=email.notes,
            parsed={
                "commands": req.commands,
                "colour": req.colour,
                "lead_time": req.lead_time,
                "amount": req.amount,
            },
        )

    @app.post("/api/triage")
    def triage_view():
        data = request.get_json(silent=True) or {}
        result = classify(str(data.get("message", "")), app.config["SHOP"], app.config["RULES"])
        return jsonify(
            category=result.category,
            label=result.label,
            action=result.action,
            confidence=result.confidence,
            reply_allowed=result.reply_allowed,
            commands=result.commands,
            reasons=result.reasons,
        )

    return app
