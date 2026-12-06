import os
import threading
import time

from . import config, db, webhooks
from .util import now


def sweep_once():
    t = now()
    with db.tx() as c:
        rows = c.execute(
            "SELECT * FROM invoices WHERE status='pending' AND reserved_until < ?",
            (t,),
        ).fetchall()
        for r in rows:
            c.execute(
                "UPDATE invoices SET status='expired', closed_at=?, reserved_until=? WHERE id=?",
                (t, t, r["id"]),
            )
            inv = dict(r, status="expired")
            webhooks.enqueue(
                c, r["merchant_id"], r["id"], webhooks.build_event("invoice.expired", inv, {"final": True})
            )
    return len(rows)


def cleanup_once():
    cutoff = now() - config.RETENTION_DAYS * 86400
    with db.conn() as c:
        rows = c.execute(
            "SELECT id, image_path FROM receipts WHERE created_at < ? AND image_path IS NOT NULL", (cutoff,)
        ).fetchall()
        for r in rows:
            try:
                os.remove(r["image_path"])
            except OSError:
                pass
            c.execute("UPDATE receipts SET image_path=NULL, ocr_raw=NULL WHERE id=?", (r["id"],))
    return len(rows)


def _periodic():
    last_cleanup = 0
    while True:
        try:
            sweep_once()
            if time.time() - last_cleanup > 3600:
                cleanup_once()
                last_cleanup = time.time()
        except Exception:
            pass
        time.sleep(60)


def start():
    threading.Thread(target=webhooks.loop, daemon=True, name="webhooks").start()
    threading.Thread(target=_periodic, daemon=True, name="sweeper").start()
