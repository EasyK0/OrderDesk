"""Local web panel: type commands, see the email, copy it with formatting."""

from __future__ import annotations

from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory

from .composer import compose
from .desk import Desk, demo_inbox
from .library import LibraryError, describe, put_replies, put_snippet, remove_snippet
from .mailgen import Generator, OrderCases
from .render import to_html, to_text
from .sales import NotReady, SalesBook
from .snippets import Shop, data_dir, load_shop
from .triage import classify, load_rules

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _local(netloc: str) -> bool:
    """True for 127.0.0.1, localhost or ::1, with or without a port."""
    try:
        return urlsplit("//" + netloc).hostname in LOCAL_HOSTS
    except ValueError:
        return False


def _body() -> dict:
    """The JSON object that was sent; anything else counts as empty."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def create_app(shop: Shop | None = None, root=None) -> Flask:
    """`root` is the shop folder that edits from the panel are saved to (default: the loaded one)."""
    app = Flask(__name__, static_folder="static")
    app.config["ROOT"] = root if root is not None else (data_dir() if shop is None else None)
    app.config["SHOP"] = shop or load_shop()
    app.config["RULES"] = load_rules()
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    app.config["SALES"] = SalesBook()
    app.config["DESK"] = Desk(app.config["SHOP"], app.config["RULES"], book=app.config["SALES"])

    @app.before_request
    def local_only():
        """The panel runs on this computer only. A web page must not reach it through a DNS
        name that points at 127.0.0.1 (DNS rebinding) or post to it from another site."""
        if not _local(request.host):
            abort(403)
        origin = request.headers.get("Origin")
        if origin and origin != "null" and not _local(urlsplit(origin).netloc):
            abort(403)
        if origin == "null" and request.method not in ("GET", "HEAD", "OPTIONS"):
            abort(403)

    @app.after_request
    def no_framing(response):
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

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

    @app.get("/api/sales")
    def sales_list():
        return jsonify(documents=app.config["SALES"].list())

    @app.post("/api/sales")
    def sales_create():
        """Enter a checked order in the simulated sales system."""
        message = str(_body().get("message", ""))
        desk: Desk = app.config["DESK"]
        result = desk.process(message)
        if not result.card:
            return jsonify(error="This message is not an order."), 409
        try:
            doc = app.config["SALES"].create(message, result.card, desk.shop, desk.reader.catalog)
        except NotReady as exc:
            return jsonify(error=str(exc)), 409
        return jsonify(doc.to_dict())

    @app.get("/api/reminders")
    def reminders():
        """Unpaid transfer orders with a reminder draft, as of `at` (YYYY-MM-DDTHH:MM, default: now)."""
        from datetime import datetime

        desk: Desk = app.config["DESK"]
        try:
            at = datetime.fromisoformat(request.args["at"]) if request.args.get("at") else None
            if at and at.tzinfo:
                at = at.astimezone().replace(tzinfo=None)  # the book keeps local time
            orders = desk.reminders(at)
        except (ValueError, OverflowError, OSError):  # not a date, or one no clock can show
            return jsonify(error="at must be YYYY-MM-DDTHH:MM"), 400
        hours = desk.shop.settings.get("rules", {}).get("unpaid_hours", 24)
        return jsonify(hours=hours, orders=orders)

    @app.post("/api/process")
    def process_view():
        data = _body()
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

    @app.get("/library")
    def library_page():
        return send_from_directory(app.static_folder, "library.html")

    @app.get("/api/library")
    def library():
        return jsonify(describe(app.config["SHOP"], app.config["RULES"]))

    @app.post("/api/snippets")
    def snippet_save():
        data = _body()
        try:
            put_snippet(
                app.config["SHOP"],
                str(data.get("name", "")),
                str(data.get("kind", "text")),
                str(data.get("summary", "")),
                str(data.get("body", "")),
                app.config["ROOT"],
            )
        except LibraryError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(describe(app.config["SHOP"], app.config["RULES"]))

    @app.delete("/api/snippets/<name>")
    def snippet_delete(name: str):
        try:
            catalog = app.config["DESK"].reader.catalog
            remove_snippet(app.config["SHOP"], name, app.config["ROOT"], app.config["RULES"], catalog)
        except LibraryError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(describe(app.config["SHOP"], app.config["RULES"]))

    @app.put("/api/replies")
    def replies_save():
        data = _body()
        if not {"proposals", "replies"} <= data.keys():  # saving replaces both, so nothing sent is a mistake
            return jsonify(error="Send both proposals and replies."), 400
        try:
            put_replies(
                app.config["SHOP"],
                dict(data.get("proposals", {})),
                dict(data.get("replies", {})),
                app.config["ROOT"],
            )
        except (LibraryError, TypeError, ValueError) as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(describe(app.config["SHOP"], app.config["RULES"]))

    @app.post("/api/compose")
    def compose_view():
        shop: Shop = app.config["SHOP"]
        data = _body()
        email = compose(
            str(data.get("line", "")),
            shop,
            custom=str(data.get("custom", "")),
            closing=str(data.get("closing", "")),
        )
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
        message = str(_body().get("message", ""))
        result = classify(message, app.config["SHOP"], app.config["RULES"])
        unread = app.config["DESK"].unread.find(message, result.category) if result.commands else []
        if unread:  # a standard reply would leave this unanswered
            result.commands, result.confidence = [], "low"
            result.reasons += [f'also says "{sentence}"' for sentence in unread]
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
