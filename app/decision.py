from . import config
from .banks import normalize_sheba
from .util import normalize_text


def amount_matches(amounts, expected, default_unit="toman"):
    for value, unit in amounts:
        if unit == "toman" and value == expected:
            return True
        if unit == "rial" and value == expected * 10:
            return True
        if unit is None:
            if value in (expected, expected * 10):
                return True
            if default_unit == "rial" and value == expected:
                return True
    return False


def _score(checks, hard, soft, review):
    score = 100
    score -= len(hard) * 45
    score -= len(soft) * 25
    score -= len(review) * 12
    for v in checks.values():
        if v == "suspicious":
            score -= 10
        elif v == "missing":
            score -= 5
    score = max(0, min(100, score))
    if score >= 85:
        risk = "low"
    elif score >= 60:
        risk = "medium"
    elif score >= 35:
        risk = "high"
    else:
        risk = "critical"
    return score, risk


def decide(fields, ctx):
    inv = ctx["invoice"]
    card = ctx["card"]
    conf = ctx["conf"]
    t = ctx["now"]
    st = ctx.get("settings") or {}

    ocr_min = st.get("ocr_min_conf", config.OCR_MIN_CONF)
    ocr_high = st.get("ocr_high_conf", config.OCR_HIGH_CONF)
    grace_before = st.get("time_grace_before", config.TIME_GRACE_BEFORE)
    grace_after = st.get("time_grace_after", config.TIME_GRACE_AFTER)
    req_dest = st.get("require_dest", config.REQUIRE_DEST)
    req_sheba = st.get("require_sheba", False)
    req_success = st.get("require_success_status", False)
    rej_failed = st.get("reject_failed_status", True)
    check_holder = st.get("check_holder_name", False)
    enable_ela = st.get("enable_ela", True)
    ela_thr = st.get("ela_threshold", config.ELA_THRESHOLD)
    allowed_banks = st.get("allowed_banks") or []
    blocked_banks = st.get("blocked_banks") or []
    allowed_types = st.get("allowed_transfer_types") or []
    default_unit = st.get("default_unit", "toman")

    checks, hard, soft, review = {}, [], [], []

    ela_score = float(ctx.get("ela_score") or 0.0)
    if ctx["dup_sha"]:
        checks["image"] = "fail"
        hard.append("duplicate_image")
    elif ctx["edited"]:
        checks["image"] = "suspicious"
        review.append("editing_software_metadata")
    elif enable_ela and ela_score >= ela_thr:
        checks["image"] = "suspicious"
        review.append("ela_tampering_suspected")
    elif ctx["similar"] and not fields["tracking_no"]:
        checks["image"] = "suspicious"
        review.append("similar_image")
    else:
        checks["image"] = "pass"

    if conf < ocr_min:
        checks["ocr"] = "low_confidence"
        review.append("low_ocr_confidence")
    else:
        checks["ocr"] = "pass"

    r_status = fields.get("status", "unknown")
    if r_status == "failed" and rej_failed:
        checks["status"] = "fail"
        hard.append("transaction_failed")
    elif r_status == "pending":
        checks["status"] = "suspicious"
        review.append("transaction_pending")
    elif req_success and r_status != "success":
        checks["status"] = "missing"
        review.append("success_status_not_found")
    else:
        checks["status"] = "pass"

    if not fields["amounts"]:
        checks["amount"] = "missing"
        review.append("amount_not_found")
    elif amount_matches(fields["amounts"], inv["unique_amount"], default_unit):
        checks["amount"] = "pass"
    else:
        checks["amount"] = "fail"
        soft.append("amount_mismatch")

    if not fields["tracking_no"]:
        checks["tracking"] = "missing"
        review.append("tracking_not_found")
    elif ctx["dup_tracking"]:
        checks["tracking"] = "fail"
        hard.append("duplicate_tracking")
    else:
        checks["tracking"] = "pass"

    paid_at = fields["paid_at"]
    if paid_at is None:
        checks["datetime"] = "missing"
        review.append("datetime_not_found")
    elif paid_at > t + 120:
        checks["datetime"] = "fail"
        soft.append("datetime_in_future")
    elif paid_at < inv["created_at"] - grace_before or paid_at > inv["expires_at"] + grace_after:
        checks["datetime"] = "fail"
        soft.append("datetime_out_of_window")
    else:
        checks["datetime"] = "pass"

    dests = fields.get("dest_last4") or []
    explicit_dests = fields.get("dest_explicit_last4") or []
    card_last4 = card["last4"]
    if card_last4 in explicit_dests or card_last4 in dests:
        checks["destination"] = "pass"
    elif dests:
        checks["destination"] = "fail"
        soft.append("destination_mismatch")
    elif req_dest:
        checks["destination"] = "missing"
        review.append("destination_not_found")
    else:
        checks["destination"] = "skipped"

    card_sheba = normalize_sheba(card.get("sheba") or "")
    found_shebas = [s["sheba"] for s in (fields.get("shebas") or []) if s.get("valid")]
    if card_sheba and (req_sheba or found_shebas):
        if card_sheba in found_shebas:
            checks["sheba"] = "pass"
        elif found_shebas:
            checks["sheba"] = "fail"
            soft.append("sheba_mismatch")
        elif req_sheba:
            checks["sheba"] = "missing"
            review.append("sheba_not_found")

    bank_info = fields.get("bank")
    bank_code = bank_info["code"] if bank_info else None
    if bank_code and blocked_banks and bank_code in blocked_banks:
        checks["bank"] = "fail"
        hard.append("blocked_bank")
    elif allowed_banks:
        if bank_code in allowed_banks:
            checks["bank"] = "pass"
        elif bank_code:
            checks["bank"] = "fail"
            soft.append("bank_not_allowed")
        else:
            checks["bank"] = "missing"
            review.append("bank_not_detected")

    ttype = fields.get("transfer_type", "unknown")
    if allowed_types:
        if ttype in allowed_types:
            checks["transfer_type"] = "pass"
        elif ttype != "unknown":
            checks["transfer_type"] = "fail"
            soft.append("transfer_type_not_allowed")
        else:
            checks["transfer_type"] = "missing"
            review.append("transfer_type_unknown")

    if check_holder and card.get("holder_name"):
        expected_holder = normalize_text(card["holder_name"]).lower()
        found_holder = normalize_text(fields.get("holder_name") or "").lower()
        if found_holder and (expected_holder in found_holder or found_holder in expected_holder):
            checks["holder"] = "pass"
        elif found_holder:
            checks["holder"] = "suspicious"
            review.append("holder_name_mismatch")
        else:
            checks["holder"] = "missing"
            review.append("holder_name_not_found")

    confident = conf >= ocr_high
    if hard or (soft and confident):
        decision = "rejected"
    elif soft or review:
        decision = "review"
    else:
        decision = "approved"

    trust_score, risk_level = _score(checks, hard, soft, review)
    return {
        "decision": decision,
        "reasons": hard + soft + review,
        "checks": checks,
        "trust_score": trust_score,
        "risk_level": risk_level,
    }


def mark_duplicate(result, which):
    reason = "duplicate_image" if which == "image" else "duplicate_tracking"
    result = dict(result)
    result["decision"] = "rejected"
    result["trust_score"] = min(result.get("trust_score", 20), 15)
    result["risk_level"] = "critical"
    result["checks"] = dict(result["checks"])
    result["checks"]["image" if which == "image" else "tracking"] = "fail"
    if reason not in result["reasons"]:
        result["reasons"] = [reason] + list(result["reasons"])
    return result
