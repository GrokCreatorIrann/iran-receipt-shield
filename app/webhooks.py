import ipaddress
import json
import secrets
import socket
import time
from urllib.parse import urlparse

import requests

from . import config, db, meta
from .util import ApiError, now, sign


def validate_url(url):
    p = urlparse(url or "")
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ApiError(400, "invalid_webhook_url", "webhook url must start with https://")
    if config.ALLOW_PRIVATE_WEBHOOKS:
        return url
    if p.scheme != "https":
        raise ApiError(400, "invalid_webhook_url", "webhook url must use https")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or 443, proto=socket.IPPROTO_TCP)
    except OSError:
        raise ApiError(400, "invalid_webhook_url", "webhook host cannot be resolved")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ApiError(400, "invalid_webhook_url", "webhook host must be public")
    return url


def build_event(event, invoice, extra=None):
    payload = {
        "event": event,
        "event_id": "evt_" + secrets.token_hex(8),
        "created_at": now(),
        "invoice_id": invoice["id"],
        "status": invoice["status"],
        "amount": invoice["base_amount"],
        "pay_amount": invoice["unique_amount"],
        "user_id": invoice["external_user_id"],
    }
    if extra:
        payload.update(extra)
    return payload


def notify_telegram(settings, text):
    token = (settings or {}).get("telegram_bot_token")
    chat_id = (settings or {}).get("telegram_admin_chat_id")
    if not token or not chat_id:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            timeout=6,
        )
        return 200 <= r.status_code < 300
    except Exception:
        return False


def enqueue(c, merchant_id, invoice_id, payload):
    row = c.execute("SELECT webhook_url FROM merchants WHERE id=?", (merchant_id,)).fetchone()
    if not row or not row["webhook_url"]:
        return
    t = now()
    c.execute(
        "INSERT INTO webhook_logs(merchant_id, invoice_id, payload, next_retry_at, created_at)"
        " VALUES (?,?,?,?,?)",
        (merchant_id, invoice_id, json.dumps(payload, ensure_ascii=False, separators=(",", ":")), t, t),
    )


def _post(url, body, headers):
    r = requests.post(url, data=body, headers=headers, timeout=8, allow_redirects=False)
    return r.status_code


def _send(url, secret, body):
    ts = str(now())
    headers = {
        "Content-Type": "application/json",
        "X-Timestamp": ts,
        "X-Signature": sign(secret, ts, body),
        "User-Agent": f"{meta.PROJECT_NAME}/{meta.VERSION}",
    }
    return _post(url, body, headers)


def send_ping(merchant):
    if not merchant["webhook_url"]:
        raise ApiError(400, "no_webhook", "set a webhook url first")
    body = json.dumps({"event": "ping", "created_at": now()}, separators=(",", ":")).encode()
    try:
        return _send(merchant["webhook_url"], merchant["webhook_secret"], body)
    except requests.RequestException as e:
        raise ApiError(502, "webhook_unreachable", str(e)[:200])


def dispatch_once(limit=20):
    t = now()
    with db.conn() as c:
        due = c.execute(
            "SELECT id FROM webhook_logs WHERE status='pending' AND next_retry_at<=? ORDER BY id LIMIT ?",
            (t, limit),
        ).fetchall()
    sent = 0
    for row in due:
        with db.conn() as c:
            claimed = c.execute(
                "UPDATE webhook_logs SET next_retry_at=? WHERE id=? AND status='pending' AND next_retry_at<=?",
                (t + 60, row["id"], t),
            ).rowcount
            if not claimed:
                continue
            log = c.execute("SELECT * FROM webhook_logs WHERE id=?", (row["id"],)).fetchone()
            m = c.execute("SELECT * FROM merchants WHERE id=?", (log["merchant_id"],)).fetchone()
        code, err = None, None
        try:
            if not m or not m["webhook_url"]:
                raise RuntimeError("no webhook url")
            if not config.ALLOW_PRIVATE_WEBHOOKS:
                validate_url(m["webhook_url"])
            code = _send(m["webhook_url"], m["webhook_secret"], log["payload"].encode())
            ok = 200 <= code < 300
            if not ok:
                err = f"http {code}"
        except Exception as e:
            ok, err = False, str(e)[:200]
        attempts = log["attempts"] + 1
        with db.conn() as c:
            if ok:
                c.execute(
                    "UPDATE webhook_logs SET status='delivered', status_code=?, attempts=?, last_error=NULL WHERE id=?",
                    (code, attempts, log["id"]),
                )
            elif attempts >= len(config.WEBHOOK_RETRY_SECONDS):
                c.execute(
                    "UPDATE webhook_logs SET status='failed', status_code=?, attempts=?, last_error=? WHERE id=?",
                    (code, attempts, err, log["id"]),
                )
            else:
                delay = config.WEBHOOK_RETRY_SECONDS[attempts - 1]
                c.execute(
                    "UPDATE webhook_logs SET status_code=?, attempts=?, last_error=?, next_retry_at=? WHERE id=?",
                    (code, attempts, err, now() + delay, log["id"]),
                )
        sent += 1
    return sent


def loop():
    while True:
        try:
            dispatch_once()
        except Exception:
            pass
        time.sleep(2)
