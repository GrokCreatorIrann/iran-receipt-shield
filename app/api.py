import hmac
import json
import random
import secrets
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from functools import wraps

from flask import Blueprint, g, jsonify, request

from . import banks, config, db, meta, ocr, pipeline, profiles, webhooks
from .util import ApiError, digits_only, hash_key, new_id, now

bp = Blueprint("api", __name__)
_hits = defaultdict(deque)
_executor = ThreadPoolExecutor(max_workers=4)


def _rate_limit(key):
    t = time.monotonic()
    q = _hits[key]
    while q and t - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MIN:
        raise ApiError(429, "rate_limited", "too many requests")
    q.append(t)


def auth(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        key = request.headers.get("X-API-Key", "")
        if not key:
            raise ApiError(401, "missing_api_key", "X-API-Key header is required")
        with db.conn() as c:
            m = c.execute(
                "SELECT * FROM merchants WHERE api_key_hash=? AND active=1", (hash_key(key),)
            ).fetchone()
        if not m:
            raise ApiError(401, "invalid_api_key", "invalid api key")
        _rate_limit(m["id"])
        g.merchant = dict(m)
        return fn(*a, **k)

    return wrapper


def admin(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        token = request.headers.get("X-Admin-Token", "")
        if not config.ADMIN_TOKEN or not hmac.compare_digest(token, config.ADMIN_TOKEN):
            raise ApiError(401, "invalid_admin_token", "invalid admin token")
        return fn(*a, **k)

    return wrapper


def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "json object body is required")
    return data


def _inv_json(inv, card, receipt=None, max_attempts=None):
    cap = max_attempts if max_attempts is not None else config.MAX_ATTEMPTS
    d = {
        "invoice_id": inv["id"],
        "status": inv["status"],
        "amount": inv["base_amount"],
        "pay_amount": inv["unique_amount"],
        "pay_amount_rial": inv["unique_amount"] * 10,
        "user_id": inv["external_user_id"],
        "card_id": inv["card_id"],
        "card_last4": card["last4"],
        "card_number": card.get("card_number"),
        "sheba": card.get("sheba"),
        "bank": card.get("bank"),
        "bank_code": card.get("bank_code"),
        "holder_name": card.get("holder_name"),
        "created_at": inv["created_at"],
        "expires_at": inv["expires_at"],
        "upload_deadline": inv["reserved_until"],
        "attempts": inv["attempts"],
        "attempts_left": max(0, cap - inv["attempts"]) if inv["status"] == "pending" else 0,
    }
    if receipt:
        d["last_receipt"] = {
            "receipt_id": receipt["id"],
            "decision": receipt["decision"],
            "reasons": json.loads(receipt["reasons"]),
            "checks": json.loads(receipt["checks"]),
            "trust_score": receipt.get("trust_score"),
            "tracking_no": receipt["tracking_no"],
            "rrn": receipt.get("rrn"),
            "bank_code": receipt.get("bank_code"),
            "transfer_type": receipt.get("transfer_type"),
            "receipt_status": receipt.get("receipt_status"),
            "paid_at": receipt["paid_at"],
        }
    return d


@bp.get("/health")
def health():
    return jsonify({"ok": True, "ocr": ocr.available(), "meta": meta.as_dict()})


@bp.get("/meta")
def project_meta():
    return jsonify(meta.as_dict())


@bp.get("/v1/banks")
def list_supported_banks():
    items = banks.list_banks()
    return jsonify({"count": len(items), "banks": items})


@bp.post("/v1/banks/identify")
def identify_bank():
    data = _json()
    card = data.get("card_number") or ""
    sheba = data.get("sheba") or ""
    text = data.get("text") or ""
    out = {}
    if card:
        d = digits_only(card)
        b = banks.identify_by_card(d)
        out["card"] = {
            "digits": d,
            "luhn_valid": banks.validate_luhn(d) if len(d) == 16 else None,
            "bank": banks.format_bank(b, "bin") if b else None,
        }
    if sheba:
        s = banks.normalize_sheba(sheba)
        b = banks.identify_by_sheba(s)
        out["sheba"] = {
            "normalized": s,
            "valid": banks.validate_sheba(s),
            "bank": banks.format_bank(b, "sheba") if b else None,
        }
    if text:
        b = banks.identify_by_text(text)
        out["text"] = {"bank": banks.format_bank(b, "keyword") if b else None}
    return jsonify(out)


@bp.post("/admin/merchants")
@admin
def admin_create_merchant():
    data = _json()
    name = str(data.get("name", "")).strip()
    if not name:
        raise ApiError(400, "invalid_name", "name is required")
    url = data.get("webhook_url")
    if url:
        webhooks.validate_url(url)
    api_key = "rs_live_" + secrets.token_urlsafe(24)
    secret = secrets.token_hex(24)
    mid = new_id("mer")
    with db.tx() as c:
        c.execute(
            "INSERT INTO merchants(id, name, api_key_hash, webhook_url, webhook_secret, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (mid, name, hash_key(api_key), url, secret, now()),
        )
        if isinstance(data.get("settings"), dict):
            profiles.save(c, mid, data["settings"])
        db.audit(c, "admin", "create_merchant", mid)
    return jsonify({"merchant_id": mid, "api_key": api_key, "webhook_secret": secret}), 201


@bp.get("/admin/merchants")
@admin
def admin_list_merchants():
    with db.conn() as c:
        rows = c.execute("SELECT id, name, webhook_url, active, created_at FROM merchants").fetchall()
    return jsonify({"merchants": [dict(r) for r in rows]})


@bp.get("/v1/settings")
@auth
def get_settings():
    with db.conn() as c:
        st = profiles.load(c, g.merchant["id"])
    return jsonify({"settings": st, "presets": list(profiles.STRICTNESS_PRESETS.keys())})


@bp.put("/v1/settings")
@auth
def update_settings():
    data = _json()
    with db.tx() as c:
        st = profiles.save(c, g.merchant["id"], data)
        db.audit(c, g.merchant["id"], "update_settings", ",".join(sorted(data.keys())))
    return jsonify({"settings": st})


@bp.post("/v1/settings/reset")
@auth
def reset_settings():
    with db.tx() as c:
        st = profiles.reset(c, g.merchant["id"])
        db.audit(c, g.merchant["id"], "reset_settings", "")
    return jsonify({"settings": st})


@bp.put("/v1/webhook-config")
@auth
def webhook_config():
    data = _json()
    url = data.get("url")
    if url:
        webhooks.validate_url(url)
    secret = None
    with db.tx() as c:
        c.execute("UPDATE merchants SET webhook_url=? WHERE id=?", (url or None, g.merchant["id"]))
        if data.get("regenerate_secret"):
            secret = secrets.token_hex(24)
            c.execute("UPDATE merchants SET webhook_secret=? WHERE id=?", (secret, g.merchant["id"]))
    out = {"webhook_url": url or None}
    if secret:
        out["webhook_secret"] = secret
    return jsonify(out)


@bp.post("/v1/webhook-test")
@auth
def webhook_test():
    code = webhooks.send_ping(g.merchant)
    return jsonify({"status_code": code})


@bp.post("/v1/cards")
@auth
def add_card():
    data = _json()
    card_number = digits_only(data.get("card_number") or "")
    last4 = str(data.get("last4", "")).strip()
    if card_number:
        if len(card_number) != 16 or not banks.validate_luhn(card_number):
            raise ApiError(400, "invalid_card_number", "card_number must be a valid 16-digit Iranian card")
        last4 = card_number[-4:]
    if not (len(last4) == 4 and last4.isdigit()):
        raise ApiError(400, "invalid_last4", "last4 must be exactly 4 digits or provide a valid 16-digit card_number")

    sheba = None
    if data.get("sheba"):
        sheba = banks.normalize_sheba(data["sheba"])
        if not banks.validate_sheba(sheba):
            raise ApiError(400, "invalid_sheba", "sheba must be a valid Iranian IBAN (IR + 24 digits)")

    detected = (
        banks.identify_by_card(card_number)
        or (banks.identify_by_sheba(sheba) if sheba else None)
        or banks.resolve_bank_name(data.get("bank_code") or data.get("bank"))
    )
    bank_code = detected["code"] if detected else None
    bank_label = data.get("bank") or (detected["fa"] if detected else None)
    priority = data.get("priority", 0)
    if not isinstance(priority, int) or isinstance(priority, bool):
        raise ApiError(400, "invalid_priority", "priority must be an integer")

    cid = new_id("crd")
    with db.tx() as c:
        c.execute(
            "INSERT INTO cards(id, merchant_id, last4, card_number, sheba, bank, bank_code, holder_name, priority, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                cid, g.merchant["id"], last4, card_number or None, sheba,
                bank_label, bank_code, data.get("holder_name"), priority, now(),
            ),
        )
    return jsonify(
        {
            "card_id": cid,
            "last4": last4,
            "card_number": card_number or None,
            "sheba": sheba,
            "bank": bank_label,
            "bank_code": bank_code,
        }
    ), 201


@bp.get("/v1/cards")
@auth
def list_cards():
    with db.conn() as c:
        rows = c.execute(
            "SELECT id AS card_id, last4, card_number, sheba, bank, bank_code, holder_name, priority, active"
            " FROM cards WHERE merchant_id=? ORDER BY priority DESC, created_at ASC",
            (g.merchant["id"],),
        ).fetchall()
    return jsonify({"cards": [dict(r) for r in rows]})


@bp.delete("/v1/cards/<card_id>")
@auth
def deactivate_card(card_id):
    with db.tx() as c:
        n = c.execute(
            "UPDATE cards SET active=0 WHERE id=? AND merchant_id=?", (card_id, g.merchant["id"])
        ).rowcount
    if not n:
        raise ApiError(404, "card_not_found", "card not found")
    return jsonify({"card_id": card_id, "active": 0})


@bp.post("/v1/invoice")
@auth
def create_invoice():
    data = _json()
    mid = g.merchant["id"]
    with db.conn() as c:
        st = profiles.load(c, mid)

    amount = data.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or not (
        st["min_amount"] <= amount <= st["max_amount"]
    ):
        raise ApiError(
            400,
            "invalid_amount",
            f"amount must be an integer between {st['min_amount']} and {st['max_amount']}",
        )
    ttl = data.get("ttl", st["invoice_ttl"])
    if not isinstance(ttl, int) or isinstance(ttl, bool) or not (300 <= ttl <= 86400):
        raise ApiError(400, "invalid_ttl", "ttl must be between 300 and 86400 seconds")
    user_id = data.get("user_id")
    user_id = str(user_id)[:64] if user_id is not None else None
    idem = request.headers.get("Idempotency-Key")
    if idem and len(idem) > 128:
        raise ApiError(400, "invalid_idempotency_key", "Idempotency-Key is too long")

    with db.tx() as c:
        if idem:
            row = c.execute(
                "SELECT * FROM invoices WHERE merchant_id=? AND idem_key=?", (mid, idem)
            ).fetchone()
            if row:
                card = c.execute("SELECT * FROM cards WHERE id=?", (row["card_id"],)).fetchone()
                return jsonify(_inv_json(dict(row), dict(card), max_attempts=st["max_attempts"])), 200

        t = now()
        if data.get("card_id"):
            cards = c.execute(
                "SELECT * FROM cards WHERE id=? AND merchant_id=? AND active=1", (data["card_id"], mid)
            ).fetchall()
            if not cards:
                raise ApiError(404, "card_not_found", "card not found")
        else:
            cards = c.execute(
                "SELECT cards.*, (SELECT COUNT(*) FROM invoices i WHERE i.card_id=cards.id"
                " AND i.status IN ('pending','review') AND i.reserved_until>?) AS open_count"
                " FROM cards WHERE merchant_id=? AND active=1 ORDER BY priority DESC, open_count ASC, created_at ASC",
                (t, mid),
            ).fetchall()
            if not cards:
                raise ApiError(409, "no_card", "add a card first with POST /v1/cards")

        chosen, unique = None, None
        for card in cards:
            used = {
                r[0]
                for r in c.execute(
                    "SELECT unique_amount FROM invoices WHERE card_id=? AND status IN ('pending','review')"
                    " AND reserved_until>?",
                    (card["id"], t),
                )
            }
            free = [a for a in range(amount + 1, amount + st["unique_range"] + 1) if a not in used]
            if free:
                chosen, unique = dict(card), random.choice(free)
                break
        if not chosen:
            raise ApiError(409, "card_busy", "no free amount on this card, add another card or retry later")

        inv = {
            "id": new_id("inv"),
            "merchant_id": mid,
            "card_id": chosen["id"],
            "external_user_id": user_id,
            "base_amount": amount,
            "unique_amount": unique,
            "status": "pending",
            "attempts": 0,
            "created_at": t,
            "expires_at": t + ttl,
            "reserved_until": t + ttl + st["upload_grace"],
        }
        c.execute(
            "INSERT INTO invoices(id, merchant_id, card_id, external_user_id, base_amount, unique_amount,"
            " status, idem_key, created_at, expires_at, reserved_until) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                inv["id"], mid, chosen["id"], user_id, amount, unique, "pending", idem, t,
                inv["expires_at"], inv["reserved_until"],
            ),
        )
    return jsonify(_inv_json(inv, chosen, max_attempts=st["max_attempts"])), 201


@bp.get("/v1/invoice/<invoice_id>")
@auth
def get_invoice(invoice_id):
    with db.conn() as c:
        inv = c.execute(
            "SELECT * FROM invoices WHERE id=? AND merchant_id=?", (invoice_id, g.merchant["id"])
        ).fetchone()
        if not inv:
            raise ApiError(404, "invoice_not_found", "invoice not found")
        card = c.execute("SELECT * FROM cards WHERE id=?", (inv["card_id"],)).fetchone()
        rcp = c.execute(
            "SELECT * FROM receipts WHERE invoice_id=? ORDER BY created_at DESC LIMIT 1", (invoice_id,)
        ).fetchone()
        st = profiles.load(c, g.merchant["id"])
    return jsonify(_inv_json(dict(inv), dict(card), dict(rcp) if rcp else None, max_attempts=st["max_attempts"]))


@bp.get("/v1/invoices")
@auth
def list_invoices():
    status = request.args.get("status")
    limit = min(max(int(request.args.get("limit", "50")), 1), 200)
    with db.conn() as c:
        if status:
            rows = c.execute(
                "SELECT * FROM invoices WHERE merchant_id=? AND status=? ORDER BY created_at DESC LIMIT ?",
                (g.merchant["id"], status, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM invoices WHERE merchant_id=? ORDER BY created_at DESC LIMIT ?",
                (g.merchant["id"], limit),
            ).fetchall()
    return jsonify({"invoices": [dict(r) for r in rows]})


def _background(prepared):
    try:
        pipeline.run(prepared)
    except Exception as e:
        inv = prepared.invoice
        code = e.code if isinstance(e, ApiError) else "internal_error"
        with db.tx() as c:
            webhooks.enqueue(
                c, inv["merchant_id"], inv["id"],
                webhooks.build_event("receipt.error", inv, {"error": code}),
            )


@bp.post("/v1/receipt")
@auth
def submit_receipt():
    invoice_id = request.form.get("invoice_id", "")
    f = request.files.get("image") or request.files.get("file")
    if not invoice_id or f is None:
        raise ApiError(400, "missing_fields", "invoice_id and image file are required")
    prepared, existing = pipeline.prepare(g.merchant, invoice_id, f.read())
    if existing:
        return jsonify(existing), 200
    mode = request.form.get("mode") or request.args.get("mode", "sync")
    if mode == "async":
        _executor.submit(_background, prepared)
        return jsonify({"status": "processing", "invoice_id": invoice_id}), 202
    return jsonify(pipeline.run(prepared)), 200


@bp.post("/v1/scan")
@auth
def scan_receipt():
    f = request.files.get("image") or request.files.get("file")
    if f is None:
        raise ApiError(400, "missing_image", "image file is required")
    expected = {}
    if request.form.get("expected_amount"):
        if not request.form["expected_amount"].isdigit():
            raise ApiError(400, "invalid_expected_amount", "expected_amount must be an integer")
        expected["amount"] = int(request.form["expected_amount"])
    if request.form.get("expected_dest_last4"):
        expected["dest_last4"] = request.form["expected_dest_last4"].strip()
    if request.form.get("expected_sheba"):
        expected["sheba"] = request.form["expected_sheba"].strip()
    if request.form.get("expected_bank"):
        expected["bank"] = request.form["expected_bank"].strip()
    return jsonify(pipeline.scan(g.merchant, f.read(), expected)), 200


@bp.post("/v1/invoice/<invoice_id>/resolve")
@auth
def resolve_invoice(invoice_id):
    data = _json()
    return jsonify(pipeline.resolve(g.merchant, invoice_id, data.get("action")))


@bp.get("/v1/stats")
@auth
def stats():
    since = now() - 30 * 86400
    mid = g.merchant["id"]
    with db.conn() as c:
        inv = c.execute(
            "SELECT status, COUNT(*) AS n FROM invoices WHERE merchant_id=? AND created_at>? GROUP BY status",
            (mid, since),
        ).fetchall()
        rc = c.execute(
            "SELECT r.decision, COUNT(*) AS n FROM receipts r JOIN invoices i ON i.id=r.invoice_id"
            " WHERE i.merchant_id=? AND r.created_at>? GROUP BY r.decision",
            (mid, since),
        ).fetchall()
        by_bank = c.execute(
            "SELECT COALESCE(r.bank_code, 'unknown') AS bank, COUNT(*) AS n"
            " FROM receipts r JOIN invoices i ON i.id=r.invoice_id"
            " WHERE i.merchant_id=? AND r.created_at>? GROUP BY bank",
            (mid, since),
        ).fetchall()
    invoices = {r["status"]: r["n"] for r in inv}
    receipts = {r["decision"]: r["n"] for r in rc}
    total = sum(receipts.values())
    return jsonify(
        {
            "period_days": 30,
            "invoices": invoices,
            "receipts": receipts,
            "banks": {r["bank"]: r["n"] for r in by_bank},
            "auto_approve_rate": round(receipts.get("approved", 0) / total, 3) if total else None,
        }
    )
