import contextlib
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS merchants(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  api_key_hash TEXT NOT NULL UNIQUE,
  webhook_url TEXT,
  webhook_secret TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS merchant_settings(
  merchant_id TEXT PRIMARY KEY REFERENCES merchants(id),
  settings_json TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cards(
  id TEXT PRIMARY KEY,
  merchant_id TEXT NOT NULL REFERENCES merchants(id),
  last4 TEXT NOT NULL,
  card_number TEXT,
  sheba TEXT,
  bank TEXT,
  bank_code TEXT,
  holder_name TEXT,
  priority INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices(
  id TEXT PRIMARY KEY,
  merchant_id TEXT NOT NULL REFERENCES merchants(id),
  card_id TEXT NOT NULL REFERENCES cards(id),
  external_user_id TEXT,
  base_amount INTEGER NOT NULL,
  unique_amount INTEGER NOT NULL,
  status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  idem_key TEXT,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  reserved_until INTEGER NOT NULL,
  closed_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_inv_idem ON invoices(merchant_id, idem_key) WHERE idem_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_inv_card_amount ON invoices(card_id, unique_amount, status);
CREATE INDEX IF NOT EXISTS ix_inv_status ON invoices(status, expires_at);
CREATE TABLE IF NOT EXISTS receipts(
  id TEXT PRIMARY KEY,
  invoice_id TEXT NOT NULL REFERENCES invoices(id),
  card_id TEXT NOT NULL,
  image_path TEXT,
  image_sha256 TEXT NOT NULL,
  image_phash TEXT NOT NULL,
  image_dhash TEXT,
  ocr_raw TEXT,
  ocr_conf REAL,
  amount_raw INTEGER,
  amount_unit TEXT,
  tracking_no TEXT,
  rrn TEXT,
  paid_at INTEGER,
  dest_last4 TEXT,
  source_last4 TEXT,
  sheba TEXT,
  bank_code TEXT,
  transfer_type TEXT,
  receipt_status TEXT,
  trust_score INTEGER,
  ela_score REAL,
  decision TEXT NOT NULL,
  reasons TEXT NOT NULL,
  checks TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_rcpt_tracking ON receipts(card_id, tracking_no)
  WHERE tracking_no IS NOT NULL AND decision IN ('approved','review');
CREATE UNIQUE INDEX IF NOT EXISTS ux_rcpt_sha ON receipts(image_sha256)
  WHERE decision IN ('approved','review');
CREATE INDEX IF NOT EXISTS ix_rcpt_invoice ON receipts(invoice_id);
CREATE INDEX IF NOT EXISTS ix_rcpt_phash ON receipts(image_phash);
CREATE TABLE IF NOT EXISTS webhook_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  merchant_id TEXT NOT NULL,
  invoice_id TEXT,
  payload TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  status_code INTEGER,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_retry_at INTEGER NOT NULL,
  last_error TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wh_due ON webhook_logs(status, next_retry_at);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor TEXT,
  action TEXT,
  payload TEXT,
  created_at INTEGER NOT NULL
);
"""

_MIGRATIONS = [
    ("cards", "card_number", "TEXT"),
    ("cards", "sheba", "TEXT"),
    ("cards", "bank_code", "TEXT"),
    ("cards", "priority", "INTEGER NOT NULL DEFAULT 0"),
    ("receipts", "image_dhash", "TEXT"),
    ("receipts", "rrn", "TEXT"),
    ("receipts", "source_last4", "TEXT"),
    ("receipts", "sheba", "TEXT"),
    ("receipts", "bank_code", "TEXT"),
    ("receipts", "transfer_type", "TEXT"),
    ("receipts", "receipt_status", "TEXT"),
    ("receipts", "trust_score", "INTEGER"),
    ("receipts", "ela_score", "REAL"),
]


def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=15000")
    return c


@contextlib.contextmanager
def conn():
    c = connect()
    try:
        yield c
    finally:
        c.close()


@contextlib.contextmanager
def tx():
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")
    finally:
        c.close()


def _migrate(c):
    for table, col, ddl in _MIGRATIONS:
        cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        _migrate(c)


def reset():
    with conn() as c:
        for t in ("webhook_logs", "receipts", "invoices", "cards", "merchant_settings", "merchants", "audit_log"):
            c.execute(f"DELETE FROM {t}")


def audit(c, actor, action, payload=""):
    import time

    c.execute(
        "INSERT INTO audit_log(actor, action, payload, created_at) VALUES (?,?,?,?)",
        (actor, action, str(payload)[:2000], int(time.time())),
    )
