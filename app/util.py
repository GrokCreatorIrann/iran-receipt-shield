import hashlib
import hmac
import re
import secrets
import time
from datetime import timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:
    TEHRAN = timezone(timedelta(hours=3, minutes=30))

_FA = "۰۱۲۳۴۵۶۷۸۹"
_AR = "٠١٢٣٤٥٦٧٨٩"
_DIGITS = {ord(c): str(i) for i, c in enumerate(_FA)}
_DIGITS.update({ord(c): str(i) for i, c in enumerate(_AR)})
_INVISIBLE = dict.fromkeys(map(ord, "\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"), None)


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def normalize_text(s):
    if not s:
        return ""
    s = s.translate(_DIGITS).translate(_INVISIBLE)
    s = (
        s.replace("ي", "ی")
        .replace("ك", "ک")
        .replace("ة", "ه")
        .replace("ؤ", "و")
        .replace("إ", "ا")
        .replace("أ", "ا")
        .replace("٬", ",")
        .replace("،", ",")
        .replace("٫", ".")
    )
    return re.sub(r"[ \t]+", " ", s).strip()


def digits_only(s):
    return re.sub(r"\D", "", normalize_text(s or ""))


def now():
    return int(time.time())


def new_id(prefix):
    return f"{prefix}_{secrets.token_hex(8)}"


def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()


def sign(secret, timestamp, body):
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
