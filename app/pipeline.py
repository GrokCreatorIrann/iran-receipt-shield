import json
import os
import sqlite3
from dataclasses import dataclass

from . import banks, config, db, decision, imaging, ocr, parser, profiles, webhooks
from .util import ApiError, new_id, now


@dataclass
class Prepared:
    merchant: dict
    invoice: dict
    card: dict
    info: dict
    settings: dict


def _public(receipt, invoice_status, attempts_used, max_attempts=None, bank_obj=None):
    final = invoice_status != "pending"
    cap = max_attempts if max_attempts is not None else config.MAX_ATTEMPTS
    return {
        "receipt_id": receipt["id"],
        "invoice_id": receipt["invoice_id"],
        "decision": receipt["decision"],
        "invoice_status": invoice_status,
        "final": final,
        "attempts_left": 0 if final else max(0, cap - attempts_used),
        "reasons": json.loads(receipt["reasons"]),
        "checks": json.loads(receipt["checks"]),
        "trust_score": receipt.get("trust_score"),
        "tracking_no": receipt["tracking_no"],
        "rrn": receipt.get("rrn"),
        "paid_at": receipt["paid_at"],
        "bank": bank_obj or (banks.format_bank(banks.get_bank(receipt.get("bank_code"))) if receipt.get("bank_code") else None),
        "transfer_type": receipt.get("transfer_type"),
        "receipt_status": receipt.get("receipt_status"),
        "sheba": receipt.get("sheba"),
        "ela_score": receipt.get("ela_score"),
    }


def prepare(merchant, invoice_id, raw):
    with db.conn() as c:
        inv = c.execute(
            "SELECT * FROM invoices WHERE id=? AND merchant_id=?", (invoice_id, merchant["id"])
        ).fetchone()
        if not inv:
            raise ApiError(404, "invoice_not_found", "invoice not found")
        inv = dict(inv)
        card = dict(c.execute("SELECT * FROM cards WHERE id=?", (inv["card_id"],)).fetchone())
        settings = profiles.load(c, merchant["id"])
    info = imaging.inspect(raw)
    with db.conn() as c:
        same = c.execute(
            "SELECT * FROM receipts WHERE image_sha256=? AND invoice_id=? AND decision IN ('approved','review')",
            (info["sha256"], inv["id"]),
        ).fetchone()
    if same:
        return None, _public(dict(same), inv["status"], inv["attempts"], settings["max_attempts"])
    if inv["status"] != "pending":
        raise ApiError(409, f"invoice_{inv['status']}", f"invoice is already {inv['status']}")
    if now() > inv["reserved_until"]:
        raise ApiError(409, "invoice_expired", "invoice is expired")
    return Prepared(merchant, inv, card, info, settings), None


def _notify_if_configured(settings, inv, result, fields):
    if not settings.get("telegram_bot_token") or not settings.get("telegram_admin_chat_id"):
        return
    if result["decision"] not in (settings.get("telegram_notify_events") or []):
        return
    bank_fa = (fields.get("bank") or {}).get("fa") or "نامشخص"
    msg = (
        f"<b>IranReceiptShield</b>\n"
        f"فاکتور: <code>{inv['id']}</code>\n"
        f"وضعیت: <b>{result['decision']}</b> (امتیاز: {result.get('trust_score', 0)}/100)\n"
        f"مبلغ: {inv['unique_amount']:,} تومان\n"
        f"بانک: {bank_fa}\n"
        f"پیگیری: <code>{fields.get('tracking_no') or '-'}</code>"
    )
    webhooks.notify_telegram(settings, msg)


def run(p):
    inv, card, info, st = p.invoice, p.card, p.info, p.settings
    try:
        o = ocr.read(info["png"])
    except Exception as e:
        raise ApiError(503, "ocr_unavailable", f"ocr failed: {str(e)[:150]}")
    fields = parser.parse(o["lines"], st.get("custom_rules"))

    phash_max = st.get("phash_max_distance", config.PHASH_MAX_DISTANCE)
    with db.conn() as c:
        dup_sha = (
            c.execute(
                "SELECT 1 FROM receipts WHERE image_sha256=? AND decision IN ('approved','review')",
                (info["sha256"],),
            ).fetchone()
            is not None
        )
        dup_track = bool(fields["tracking_no"]) and (
            c.execute(
                "SELECT 1 FROM receipts WHERE card_id=? AND tracking_no=? AND decision IN ('approved','review')",
                (card["id"], fields["tracking_no"]),
            ).fetchone()
            is not None
        )
        rows = c.execute(
            "SELECT image_phash, image_dhash FROM receipts WHERE decision IN ('approved','review') AND invoice_id!=?"
            " ORDER BY created_at DESC LIMIT 20000",
            (inv["id"],),
        ).fetchall()
    similar = any(
        imaging.hamming(r[0], info["phash"]) <= phash_max
        or (r[1] and imaging.hamming(r[1], info["dhash"]) <= phash_max)
        for r in rows
    )

    result = decision.decide(
        fields,
        {
            "invoice": inv,
            "card": card,
            "conf": o["conf"],
            "now": now(),
            "dup_sha": dup_sha,
            "dup_tracking": dup_track,
            "edited": info["edited"],
            "ela_score": info["ela_score"],
            "similar": similar,
            "settings": st,
        },
    )

    rid = new_id("rcp")
    config.IMG_DIR.mkdir(parents=True, exist_ok=True)
    path = str(config.IMG_DIR / f"{rid}.png")
    with open(path, "wb") as f:
        f.write(info["png"])

    amount = fields["amounts"][0] if fields["amounts"] else (None, None)
    bank_code = (fields.get("bank") or {}).get("code")
    first_sheba = fields["shebas"][0]["sheba"] if fields.get("shebas") else None
    max_attempts = st.get("max_attempts", config.MAX_ATTEMPTS)
    saved = False
    try:
        for attempt in (1, 2):
            try:
                with db.tx() as c:
                    cur = c.execute("SELECT status, attempts FROM invoices WHERE id=?", (inv["id"],)).fetchone()
                    if cur["status"] != "pending":
                        raise ApiError(409, f"invoice_{cur['status']}", f"invoice is already {cur['status']}")
                    t = now()
                    row = {
                        "id": rid,
                        "invoice_id": inv["id"],
                        "decision": result["decision"],
                        "reasons": json.dumps(result["reasons"]),
                        "checks": json.dumps(result["checks"]),
                        "trust_score": result["trust_score"],
                        "tracking_no": fields["tracking_no"],
                        "rrn": fields["rrn"],
                        "paid_at": fields["paid_at"],
                        "bank_code": bank_code,
                        "transfer_type": fields["transfer_type"],
                        "receipt_status": fields["status"],
                        "sheba": first_sheba,
                        "ela_score": info["ela_score"],
                    }
                    c.execute(
                        "INSERT INTO receipts(id, invoice_id, card_id, image_path, image_sha256, image_phash,"
                        " image_dhash, ocr_raw, ocr_conf, amount_raw, amount_unit, tracking_no, rrn, paid_at,"
                        " dest_last4, source_last4, sheba, bank_code, transfer_type, receipt_status,"
                        " trust_score, ela_score, decision, reasons, checks, created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            rid, inv["id"], card["id"], path, info["sha256"], info["phash"],
                            info["dhash"], "\n".join(o["lines"]), o["conf"], amount[0], amount[1],
                            fields["tracking_no"], fields["rrn"], fields["paid_at"],
                            ",".join(fields["dest_last4"]), ",".join(fields["source_last4"]),
                            first_sheba, bank_code, fields["transfer_type"], fields["status"],
                            result["trust_score"], info["ela_score"],
                            result["decision"], row["reasons"], row["checks"], t,
                        ),
                    )
                    attempts = cur["attempts"] + 1
                    status, reserved, closed = "pending", None, None
                    if result["decision"] == "approved":
                        status, reserved, closed = "approved", t, t
                    elif result["decision"] == "review":
                        status, reserved = "review", t + 86400
                    elif attempts >= max_attempts:
                        status, reserved, closed = "rejected", t, t
                    c.execute(
                        "UPDATE invoices SET attempts=?, status=?, reserved_until=COALESCE(?, reserved_until),"
                        " closed_at=COALESCE(?, closed_at) WHERE id=?",
                        (attempts, status, reserved, closed, inv["id"]),
                    )
                    updated = dict(inv, status=status)
                    public = _public(row, status, attempts, max_attempts, fields.get("bank"))
                    public["risk_level"] = result["risk_level"]
                    webhooks.enqueue(
                        c,
                        inv["merchant_id"],
                        inv["id"],
                        webhooks.build_event(
                            "receipt.processed",
                            updated,
                            {
                                "receipt_id": rid,
                                "decision": result["decision"],
                                "reasons": result["reasons"],
                                "trust_score": result["trust_score"],
                                "risk_level": result["risk_level"],
                                "tracking_no": fields["tracking_no"],
                                "bank": fields.get("bank"),
                                "transfer_type": fields["transfer_type"],
                                "final": public["final"],
                                "attempts_left": public["attempts_left"],
                            },
                        ),
                    )
                saved = True
                _notify_if_configured(st, inv, result, fields)
                return public
            except sqlite3.IntegrityError as e:
                if attempt == 2:
                    raise
                which = "image" if "image_sha256" in str(e) else "tracking"
                result = decision.mark_duplicate(result, which)
    finally:
        if not saved:
            try:
                os.remove(path)
            except OSError:
                pass


def scan(merchant, raw, expected=None):
    expected = expected or {}
    with db.conn() as c:
        st = profiles.load(c, merchant["id"])
    info = imaging.inspect(raw)
    try:
        o = ocr.read(info["png"])
    except Exception as e:
        raise ApiError(503, "ocr_unavailable", f"ocr failed: {str(e)[:150]}")
    fields = parser.parse(o["lines"], st.get("custom_rules"))

    checks = {}
    if expected.get("amount") is not None:
        exp_amt = int(expected["amount"])
        checks["amount"] = "pass" if decision.amount_matches(fields["amounts"], exp_amt, st["default_unit"]) else "fail"
    if expected.get("dest_last4"):
        checks["destination"] = "pass" if str(expected["dest_last4"]) in fields["dest_last4"] else "fail"
    if expected.get("sheba"):
        norm_sh = banks.normalize_sheba(expected["sheba"])
        found_sh = [s["sheba"] for s in fields["shebas"] if s["valid"]]
        checks["sheba"] = "pass" if norm_sh in found_sh else "fail"
    if expected.get("bank"):
        b = banks.resolve_bank_name(expected["bank"])
        exp_code = b["code"] if b else str(expected["bank"]).lower()
        found_code = (fields.get("bank") or {}).get("code")
        checks["bank"] = "pass" if found_code == exp_code else "fail"

    return {
        "ocr_conf": round(o["conf"], 2),
        "forensics": {
            "sha256": info["sha256"],
            "phash": info["phash"],
            "dhash": info["dhash"],
            "edited_metadata": info["edited"],
            "ela_score": info["ela_score"],
            "ela_suspicious": bool(st["enable_ela"] and info["ela_score"] >= st["ela_threshold"]),
            "sharpness": info["sharpness"],
            "format": info["format"],
            "size": list(info["size"]),
        },
        "parsed": fields,
        "checks": checks,
        "matched": bool(checks) and all(v == "pass" for v in checks.values()),
    }


def resolve(merchant, invoice_id, action):
    if action not in ("approve", "reject"):
        raise ApiError(400, "invalid_action", "action must be approve or reject")
    new_decision = "approved" if action == "approve" else "rejected"
    with db.tx() as c:
        inv = c.execute(
            "SELECT * FROM invoices WHERE id=? AND merchant_id=?", (invoice_id, merchant["id"])
        ).fetchone()
        if not inv:
            raise ApiError(404, "invoice_not_found", "invoice not found")
        if inv["status"] != "review":
            raise ApiError(409, "not_in_review", f"invoice is {inv['status']}, not review")
        t = now()
        rcp = c.execute(
            "SELECT id FROM receipts WHERE invoice_id=? AND decision='review' ORDER BY created_at DESC LIMIT 1",
            (invoice_id,),
        ).fetchone()
        if rcp:
            c.execute("UPDATE receipts SET decision=? WHERE id=?", (new_decision, rcp["id"]))
        c.execute(
            "UPDATE invoices SET status=?, closed_at=?, reserved_until=? WHERE id=?",
            (new_decision, t, t, invoice_id),
        )
        updated = dict(inv, status=new_decision)
        db.audit(c, merchant["id"], "resolve", f"{invoice_id}:{action}")
        webhooks.enqueue(
            c,
            inv["merchant_id"],
            invoice_id,
            webhooks.build_event(
                "receipt.resolved",
                updated,
                {"receipt_id": rcp["id"] if rcp else None, "decision": new_decision, "final": True},
            ),
        )
    return {"invoice_id": invoice_id, "status": new_decision}
