import re

from .banks import (
    format_bank,
    identify_by_card,
    identify_by_sheba,
    identify_by_text,
    normalize_sheba,
    validate_luhn,
    validate_sheba,
)
from .jalali import PERSIAN_MONTHS, gregorian_to_epoch, jalali_to_epoch
from .util import digits_only, normalize_text

KW_AMOUNT = re.compile(r"مبلغ|مقدار|جمع کل|پرداختی|واریزی|amount|total", re.I)
KW_FEE = re.compile(r"کارمزد|موجودی|مانده|تخفیف|fee|balance", re.I)
KW_TRACK = re.compile(r"پیگیری|رهگیری|کد پیگیری|شماره پیگیری|شناسه پیگیری|شماره تراکنش|tracking|trace", re.I)
KW_RRN = re.compile(r"مرجع|ارجاع|شماره مرجع|شماره ارجاع|rrn|reference|\bref\b", re.I)
KW_DEST = re.compile(r"مقصد|گیرنده|به کارت|به حساب|به شبا|واریز به|دریافت کننده|destination|to card", re.I)
KW_SRC = re.compile(r"مبدا|فرستنده|از کارت|از حساب|برداشت از|پرداخت کننده|source|from card", re.I)
KW_HOLDER = re.compile(r"(?:به نام|نام دارنده|دارنده کارت|نام گیرنده|نام مقصد|صاحب حساب)\s*[:\-]?\s*(.+)", re.I)

RIAL = re.compile(r"ریال|rial|\brls\b|\birr\b", re.I)
TOMAN = re.compile(r"تومان|تومن|toman|\btmn\b", re.I)

STATUS_FAIL = re.compile(
    r"ناموفق|تراکنش ناموفق|خطا در|رد شده|لغو شده|برگشت خورد|عدم موفقیت|موجودی کافی نیست|failed|declined|error",
    re.I,
)
STATUS_PENDING = re.compile(r"در حال بررسی|در صف|در انتظار|صف پایا|منتظر تایید|pending|processing", re.I)
STATUS_SUCCESS = re.compile(
    r"موفق|تراکنش موفق|انتقال موفق|پرداخت موفق|انجام شد|واریز شد|تایید شد|با موفقیت|successful|success",
    re.I,
)

TRANSFER_PATTERNS = [
    ("satna", re.compile(r"ساتنا|satna", re.I)),
    ("paya", re.compile(r"پایا|paya|چرخه پایا", re.I)),
    ("pol", re.compile(r"انتقال پل|سامانه پل|سرویس پل|\bpol\b", re.I)),
    ("bill", re.compile(r"پرداخت قبض|شناسه قبض|شناسه پرداخت", re.I)),
    ("gateway", re.compile(r"شاپرک|درگاه پرداخت|خرید اینترنتی|پذیرنده|پایانه", re.I)),
    ("internal", re.compile(r"انتقال داخلی|حساب به حساب|سپرده به سپرده", re.I)),
    ("card_to_card", re.compile(r"کارت به کارت|شتاب|انتقال وجه کارت|card to card", re.I)),
]

NUM = re.compile(r"\d{1,3}(?:[,.]\d{3})+|\d+")
DATE_J = re.compile(r"(?<!\d)(1[34]\d{2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)")
DATE_J_SHORT = re.compile(r"(?<!\d)(0\d)\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)")
DATE_J_REV = re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(1[34]\d{2})(?!\d)")
DATE_J_TEXT = re.compile(
    r"(?<!\d)(\d{1,2})\s+(" + "|".join(PERSIAN_MONTHS.keys()) + r")\s+(1[34]\d{2})(?!\d)"
)
DATE_G = re.compile(r"(?<!\d)(20\d{2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)")
TIME = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!\d)")

SHEBA_RX = re.compile(r"(?:IR|ir)[\s\-]?\d{2}(?:[\s\-]?\d{4}){5}[\s\-]?\d{2}")

CARD_PATTERNS = [
    re.compile(r"(?<!\d)(\d{4})[\s\-]*([\d*•xX#]{4})[\s\-]*([\d*•xX#]{4})[\s\-]*(\d{4})(?!\d)"),
    re.compile(r"(?<!\d)(\d{4,6})[*•xX#]{4,8}(\d{4})(?!\d)"),
    re.compile(r"[*•xX#]{2,}[\s\-]*(\d{4})(?!\d)"),
]
CARD_PLAIN_SPACED = re.compile(r"(?<!\d)(\d{4})[\s\-](\d{4})[\s\-](\d{4})[\s\-](\d{4})(?!\d)")


def _strip_datetime(line):
    for rx in (DATE_J, DATE_J_REV, DATE_J_TEXT, DATE_G, TIME):
        line = rx.sub(" ", line)
    return line


def _numbers(line):
    out = []
    for m in NUM.finditer(_strip_datetime(line)):
        digits = re.sub(r"[,.]", "", m.group())
        if 3 <= len(digits) <= 12 and int(digits) >= 100:
            out.append(int(digits))
    return out


def _amounts(lines, custom_rules=None):
    kw = KW_AMOUNT
    if custom_rules and custom_rules.get("amount_keyword"):
        kw = re.compile(f"(?:{KW_AMOUNT.pattern})|(?:{custom_rules['amount_keyword']})", re.I)
    out = []
    for i, line in enumerate(lines):
        if not kw.search(line) or KW_FEE.search(line):
            continue
        region = line
        nums = _numbers(line)
        if not nums and i + 1 < len(lines) and not KW_FEE.search(lines[i + 1]):
            region = line + " " + lines[i + 1]
            nums = _numbers(lines[i + 1])
        has_rial, has_toman = bool(RIAL.search(region)), bool(TOMAN.search(region))
        unit = "rial" if has_rial and not has_toman else "toman" if has_toman and not has_rial else None
        for n in nums:
            if (n, unit) not in out:
                out.append((n, unit))
    if not out:
        for line in lines:
            if KW_FEE.search(line):
                continue
            has_rial, has_toman = bool(RIAL.search(line)), bool(TOMAN.search(line))
            if has_rial or has_toman:
                unit = "rial" if has_rial and not has_toman else "toman" if has_toman and not has_rial else None
                for n in _numbers(line):
                    if (n, unit) not in out:
                        out.append((n, unit))
    return out


def _extract_code(lines, kw_rx, val_rx=r"(?<!\d)\d{5,24}(?!\d)"):
    pat = re.compile(val_rx)
    for i, line in enumerate(lines):
        if not kw_rx.search(line):
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        for cand in (line, nxt):
            m = pat.search(_strip_datetime(cand))
            if m:
                return m.group(1) if m.lastindex else m.group(0)
    return None


def _tracking_and_rrn(lines, custom_rules=None):
    kw_track = KW_TRACK
    if custom_rules and custom_rules.get("tracking_keyword"):
        kw_track = re.compile(f"(?:{KW_TRACK.pattern})|(?:{custom_rules['tracking_keyword']})", re.I)
    val_rx = (custom_rules or {}).get("tracking_pattern") or r"(?<!\d)\d{5,24}(?!\d)"
    track = _extract_code(lines, kw_track, val_rx)
    rrn = _extract_code(lines, KW_RRN, val_rx)
    if not track and rrn:
        track = rrn
    return track, rrn


def _shebas(lines):
    found = []
    for line in lines:
        for m in SHEBA_RX.finditer(line):
            s = normalize_sheba(m.group(0))
            if s and all(x["sheba"] != s for x in found):
                b = identify_by_sheba(s)
                found.append(
                    {
                        "sheba": s,
                        "valid": validate_sheba(s),
                        "bank": format_bank(b, "sheba") if b else None,
                    }
                )
    return found


def _cards(lines, custom_rules=None):
    cards = []
    seen = set()
    extra_rx = re.compile(custom_rules["dest_pattern"]) if custom_rules and custom_rules.get("dest_pattern") else None

    for idx, line in enumerate(lines):
        prev = lines[idx - 1] if idx > 0 else ""
        role = "unknown"
        if KW_DEST.search(line):
            role = "destination"
        elif KW_SRC.search(line):
            role = "source"
        elif KW_DEST.search(prev) and not KW_SRC.search(prev):
            role = "destination"
        elif KW_SRC.search(prev) and not KW_DEST.search(prev):
            role = "source"

        patterns = list(CARD_PATTERNS) + [CARD_PLAIN_SPACED]
        if extra_rx:
            patterns.append(extra_rx)

        for rx in patterns:
            for m in rx.finditer(line):
                raw = m.group(0)
                if raw.isdigit():
                    continue
                last4 = m.group(m.lastindex) if m.lastindex else raw[-4:]
                if not (len(last4) == 4 and last4.isdigit()):
                    continue
                clean_digits = digits_only(raw)
                bin_prefix = None
                if len(clean_digits) >= 6:
                    bin_prefix = clean_digits[:8] if len(clean_digits) >= 8 and identify_by_card(clean_digits[:8]) else clean_digits[:6]
                bank_obj = identify_by_card(clean_digits) if len(clean_digits) >= 6 else None
                full_valid = validate_luhn(clean_digits) if len(clean_digits) == 16 else None
                key = (last4, bin_prefix, role)
                if key in seen:
                    continue
                seen.add(key)
                cards.append(
                    {
                        "raw": raw,
                        "last4": last4,
                        "bin": bin_prefix,
                        "role": role,
                        "bank": format_bank(bank_obj, "bin") if bank_obj else None,
                        "luhn_valid": full_valid,
                    }
                )
    return cards


def _dest_and_source(cards):
    dests = []
    sources = []
    all_last4 = []
    for c in cards:
        l4 = c["last4"]
        if l4 not in all_last4:
            all_last4.append(l4)
        if c["role"] == "destination" and l4 not in dests:
            dests.append(l4)
        elif c["role"] == "source" and l4 not in sources:
            sources.append(l4)
    return all_last4, dests, sources


def _find_date(line):
    m = DATE_J.search(line)
    if m:
        return ("j", int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = DATE_J_REV.search(line)
    if m:
        return ("j", int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = DATE_J_TEXT.search(line)
    if m:
        return ("j", int(m.group(3)), PERSIAN_MONTHS[m.group(2)], int(m.group(1)))
    m = DATE_G.search(line)
    if m:
        return ("g", int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = DATE_J_SHORT.search(line)
    if m:
        return ("j", 1400 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def _find_time(text):
    m = TIME.search(text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def _paid_at(lines):
    full = "\n".join(lines)
    for line in lines:
        date = _find_date(line)
        if not date:
            continue
        t = _find_time(line) or _find_time(full)
        if not t:
            return None
        kind, y, mo, d = date
        try:
            if kind == "j":
                return jalali_to_epoch(y, mo, d, *t)
            return gregorian_to_epoch(y, mo, d, *t)
        except ValueError:
            return None
    return None


def _detect_status(full_text):
    if STATUS_FAIL.search(full_text):
        return "failed"
    if STATUS_PENDING.search(full_text):
        return "pending"
    if STATUS_SUCCESS.search(full_text):
        return "success"
    return "unknown"


def _detect_transfer_type(full_text, cards, shebas):
    for ttype, rx in TRANSFER_PATTERNS:
        if rx.search(full_text):
            return ttype
    if shebas:
        return "paya"
    if cards:
        return "card_to_card"
    return "unknown"


def _detect_bank(full_text, cards, shebas):
    by_text = identify_by_text(full_text)
    if by_text:
        return format_bank(by_text, "keyword")
    for c in cards:
        if c["role"] == "destination" and c["bank"]:
            return c["bank"]
    for s in shebas:
        if s["bank"]:
            return s["bank"]
    for c in cards:
        if c["bank"]:
            return c["bank"]
    return None


def _holder_name(lines):
    for i, line in enumerate(lines):
        m = KW_HOLDER.search(line)
        if m:
            val = m.group(1).strip(" :-")
            if val and not val.isdigit() and len(val) >= 3:
                return val[:80]
            if i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if nxt and not re.search(r"\d{4}", nxt) and len(nxt) >= 3:
                    return nxt[:80]
    return None


def parse(lines, custom_rules=None):
    norm = [normalize_text(line) for line in lines if line and line.strip()]
    full_text = "\n".join(norm)
    cards = _cards(norm, custom_rules)
    all_last4, dest_explicit, source_explicit = _dest_and_source(cards)
    shebas = _shebas(norm)
    track, rrn = _tracking_and_rrn(norm, custom_rules)
    return {
        "amounts": _amounts(norm, custom_rules),
        "tracking_no": track,
        "rrn": rrn,
        "dest_last4": all_last4,
        "dest_explicit_last4": dest_explicit,
        "source_last4": source_explicit,
        "cards": cards,
        "shebas": shebas,
        "paid_at": _paid_at(norm),
        "bank": _detect_bank(full_text, cards, shebas),
        "transfer_type": _detect_transfer_type(full_text, cards, shebas),
        "status": _detect_status(full_text),
        "holder_name": _holder_name(norm),
    }
