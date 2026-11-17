"""Local web panel: type commands, see the email, copy it with formatting."""

from __future__ import annotations

from flask import Flask, jsonify, request, send_from_directory

from .composer import compose
from .desk import Desk, demo_inbox
from .mailgen import Generator, OrderCases
from .render import to_html, to_text
from .snippets import Shop, load_shop
from .triage import classify, load_rules


def create_app(shop: Shop | None = None) -> Flask:
    app = Flask(__name__, static_folder="static")
    app.config["SHOP"] = shop or load_shop()
    app.config["RULES"] = load_rules()
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    app.config["DESK"] = Desk(app.config["SHOP"], app.config["RULES"])

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/inbox")
    def inbox_page():
        return send_from_directory(app.static_folder, "inbox.html")

    @app.get("/api/inbox")
    def inbox():
        """Demo messages first, then fictional generated ones (same seed, same inbox)."""
        seed = request.args.get("seed", default=1, type=int)
        count = max(0, min(request.args.get("n", default=20, type=int), 200))
        if app.config["SHOP"].settings.get("shop", {}).get("language", "en") != "en":
            count = 0  # the generator writes for the English demo catalogue
        rows = [{"id": m["id"], "source": "demo", "text": m["text"]} for m in demo_inbox()]
        gen, cases = Generator(seed), OrderCases(seed)
        for i in range(count):
            text = cases.make().text if i % 2 else gen.any().text
            rows.append({"id": f"gen-{seed}-{i + 1}", "source": "generated", "text": text})
        desk: Desk = app.config["DESK"]
        for row in rows:
            result = desk.process(row["text"])
            row["category"] = result.triage.category
            row["label"] = result.triage.label
            row["ready"] = bool(result.draft_text)
            row["flags"] = len(result.blocked)
            row["preview"] = " ".join(row["text"].split())[:90]
        return jsonify(messages=rows)

    @app.post("/api/process")
    def process_view():
        data = request.get_json(silent=True) or {}
        result = app.config["DESK"].process(str(data.get("message", "")))
        return jsonify(result.to_dict())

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
