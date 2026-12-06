import json
import re

from . import config
from .banks import get_bank
from .util import ApiError, now

STRICTNESS_PRESETS = {
    "relaxed": {
        "ocr_min_conf": 40.0,
        "ocr_high_conf": 65.0,
        "require_dest": False,
        "require_sheba": False,
        "require_success_status": False,
        "reject_failed_status": True,
        "enable_ela": False,
        "ela_threshold": 38.0,
        "phash_max_distance": 1,
        "time_grace_before": 300,
        "time_grace_after": 600,
        "check_holder_name": False,
    },
    "balanced": {
        "ocr_min_conf": 55.0,
        "ocr_high_conf": 75.0,
        "require_dest": True,
        "require_sheba": False,
        "require_success_status": False,
        "reject_failed_status": True,
        "enable_ela": True,
        "ela_threshold": 28.0,
        "phash_max_distance": 2,
        "time_grace_before": 120,
        "time_grace_after": 300,
        "check_holder_name": False,
    },
    "strict": {
        "ocr_min_conf": 65.0,
        "ocr_high_conf": 82.0,
        "require_dest": True,
        "require_sheba": False,
        "require_success_status": True,
        "reject_failed_status": True,
        "enable_ela": True,
        "ela_threshold": 22.0,
        "phash_max_distance": 4,
        "time_grace_before": 90,
        "time_grace_after": 180,
        "check_holder_name": True,
    },
    "paranoid": {
        "ocr_min_conf": 72.0,
        "ocr_high_conf": 88.0,
        "require_dest": True,
        "require_sheba": True,
        "require_success_status": True,
        "reject_failed_status": True,
        "enable_ela": True,
        "ela_threshold": 17.0,
        "phash_max_distance": 6,
        "time_grace_before": 60,
        "time_grace_after": 120,
        "check_holder_name": True,
    },
}


def defaults():
    return {
        "strict_mode": "balanced",
        "min_amount": config.MIN_AMOUNT,
        "max_amount": config.MAX_AMOUNT,
        "invoice_ttl": config.INVOICE_TTL,
        "upload_grace": config.UPLOAD_GRACE,
        "max_attempts": config.MAX_ATTEMPTS,
        "unique_range": config.UNIQUE_RANGE,
        "default_unit": "toman",
        "ocr_min_conf": config.OCR_MIN_CONF,
        "ocr_high_conf": config.OCR_HIGH_CONF,
        "time_grace_before": config.TIME_GRACE_BEFORE,
        "time_grace_after": config.TIME_GRACE_AFTER,
        "require_dest": config.REQUIRE_DEST,
        "require_sheba": False,
        "require_success_status": False,
        "reject_failed_status": True,
        "check_holder_name": False,
        "phash_max_distance": config.PHASH_MAX_DISTANCE,
        "enable_ela": True,
        "ela_threshold": config.ELA_THRESHOLD,
        "allowed_banks": [],
        "blocked_banks": [],
        "allowed_transfer_types": [],
        "custom_rules": {},
        "telegram_bot_token": None,
        "telegram_admin_chat_id": None,
        "telegram_notify_events": ["approved", "review", "rejected"],
    }


def _validate_regex(pattern, field_name):
    if not isinstance(pattern, str) or len(pattern) > 256:
        raise ApiError(400, "invalid_custom_rule", f"{field_name} must be a regex string <= 256 chars")
    try:
        re.compile(pattern)
    except re.error as e:
        raise ApiError(400, "invalid_custom_rule", f"invalid regex in {field_name}: {e}")


def validate_patch(current, patch):
    if not isinstance(patch, dict):
        raise ApiError(400, "invalid_settings", "settings payload must be a json object")
    out = dict(current)

    if "strict_mode" in patch:
        mode = str(patch["strict_mode"]).strip().lower()
        if mode not in STRICTNESS_PRESETS:
            raise ApiError(400, "invalid_strict_mode", "strict_mode must be relaxed, balanced, strict, or paranoid")
        out["strict_mode"] = mode
        out.update(STRICTNESS_PRESETS[mode])

    int_bounds = {
        "min_amount": (100, 100_000_000),
        "max_amount": (1000, 10_000_000_000),
        "invoice_ttl": (300, 86400),
        "upload_grace": (60, 86400),
        "max_attempts": (1, 10),
        "unique_range": (9, 999),
        "time_grace_before": (0, 3600),
        "time_grace_after": (0, 3600),
        "phash_max_distance": (0, 16),
    }
    for k, (lo, hi) in int_bounds.items():
        if k in patch:
            v = patch[k]
            if not isinstance(v, int) or isinstance(v, bool) or not (lo <= v <= hi):
                raise ApiError(400, f"invalid_{k}", f"{k} must be an integer between {lo} and {hi}")
            out[k] = v

    if out["min_amount"] >= out["max_amount"]:
        raise ApiError(400, "invalid_amount_range", "min_amount must be less than max_amount")

    float_bounds = {
        "ocr_min_conf": (10.0, 95.0),
        "ocr_high_conf": (20.0, 99.0),
        "ela_threshold": (5.0, 80.0),
    }
    for k, (lo, hi) in float_bounds.items():
        if k in patch:
            v = patch[k]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not (lo <= float(v) <= hi):
                raise ApiError(400, f"invalid_{k}", f"{k} must be a number between {lo} and {hi}")
            out[k] = float(v)

    if out["ocr_min_conf"] > out["ocr_high_conf"]:
        raise ApiError(400, "invalid_ocr_conf", "ocr_min_conf must be <= ocr_high_conf")

    for k in ("require_dest", "require_sheba", "require_success_status", "reject_failed_status", "check_holder_name", "enable_ela"):
        if k in patch:
            if not isinstance(patch[k], bool):
                raise ApiError(400, f"invalid_{k}", f"{k} must be boolean")
            out[k] = patch[k]

    if "default_unit" in patch:
        u = str(patch["default_unit"]).lower()
        if u not in ("toman", "rial"):
            raise ApiError(400, "invalid_default_unit", "default_unit must be toman or rial")
        out["default_unit"] = u

    for bk in ("allowed_banks", "blocked_banks"):
        if bk in patch:
            vals = patch[bk]
            if not isinstance(vals, list):
                raise ApiError(400, f"invalid_{bk}", f"{bk} must be a list of bank codes")
            cleaned = []
            for code in vals:
                c = str(code).strip().lower()
                if not get_bank(c):
                    raise ApiError(400, "unknown_bank_code", f"unknown Iranian bank code: {c}")
                if c not in cleaned:
                    cleaned.append(c)
            out[bk] = cleaned

    valid_types = {"card_to_card", "paya", "satna", "pol", "internal", "gateway", "bill"}
    if "allowed_transfer_types" in patch:
        vals = patch["allowed_transfer_types"]
        if not isinstance(vals, list):
            raise ApiError(400, "invalid_allowed_transfer_types", "allowed_transfer_types must be a list")
        cleaned = []
        for t in vals:
            ts = str(t).strip().lower()
            if ts not in valid_types:
                raise ApiError(400, "unknown_transfer_type", f"unknown transfer type: {ts}")
            if ts not in cleaned:
                cleaned.append(ts)
        out["allowed_transfer_types"] = cleaned

    if "custom_rules" in patch:
        rules = patch["custom_rules"]
        if not isinstance(rules, dict):
            raise ApiError(400, "invalid_custom_rules", "custom_rules must be an object")
        allowed_rule_keys = {"amount_keyword", "tracking_keyword", "tracking_pattern", "dest_pattern"}
        clean_rules = {}
        for rk, rv in rules.items():
            if rk not in allowed_rule_keys:
                raise ApiError(400, "invalid_custom_rule", f"unsupported rule key: {rk}")
            if rv:
                _validate_regex(rv, rk)
                clean_rules[rk] = rv
        out["custom_rules"] = clean_rules

    if "telegram_bot_token" in patch:
        tok = patch["telegram_bot_token"]
        if tok is not None and (not isinstance(tok, str) or len(tok) > 128):
            raise ApiError(400, "invalid_telegram_bot_token", "invalid telegram_bot_token")
        out["telegram_bot_token"] = tok or None

    if "telegram_admin_chat_id" in patch:
        cid = patch["telegram_admin_chat_id"]
        out["telegram_admin_chat_id"] = str(cid)[:64] if cid not in (None, "") else None

    if "telegram_notify_events" in patch:
        ev = patch["telegram_notify_events"]
        if not isinstance(ev, list) or not all(x in ("approved", "review", "rejected", "expired") for x in ev):
            raise ApiError(400, "invalid_telegram_notify_events", "invalid telegram_notify_events")
        out["telegram_notify_events"] = list(dict.fromkeys(ev))

    return out


def load(conn, merchant_id):
    base = defaults()
    row = conn.execute(
        "SELECT settings_json FROM merchant_settings WHERE merchant_id=?", (merchant_id,)
    ).fetchone()
    if row and row["settings_json"]:
        try:
            saved = json.loads(row["settings_json"])
            if isinstance(saved, dict):
                base.update(saved)
        except ValueError:
            pass
    return base


def save(conn, merchant_id, patch):
    cur = load(conn, merchant_id)
    updated = validate_patch(cur, patch)
    blob = json.dumps(updated, ensure_ascii=False, separators=(",", ":"))
    conn.execute(
        "INSERT INTO merchant_settings(merchant_id, settings_json, updated_at) VALUES (?,?,?)"
        " ON CONFLICT(merchant_id) DO UPDATE SET settings_json=excluded.settings_json, updated_at=excluded.updated_at",
        (merchant_id, blob, now()),
    )
    return updated


def reset(conn, merchant_id):
    conn.execute("DELETE FROM merchant_settings WHERE merchant_id=?", (merchant_id,))
    return defaults()
