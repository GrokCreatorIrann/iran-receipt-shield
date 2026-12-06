import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("RS_DATA_DIR", BASE_DIR / "data"))
DB_PATH = DATA_DIR / "rs.db"
IMG_DIR = DATA_DIR / "receipts"

ADMIN_TOKEN = os.getenv("RS_ADMIN_TOKEN", "")

INVOICE_TTL = int(os.getenv("RS_INVOICE_TTL", "1800"))
UPLOAD_GRACE = int(os.getenv("RS_UPLOAD_GRACE", "900"))
MAX_ATTEMPTS = int(os.getenv("RS_MAX_ATTEMPTS", "3"))
UNIQUE_RANGE = int(os.getenv("RS_UNIQUE_RANGE", "99"))
MIN_AMOUNT = int(os.getenv("RS_MIN_AMOUNT", "1000"))
MAX_AMOUNT = int(os.getenv("RS_MAX_AMOUNT", "500000000"))
MAX_IMAGE_BYTES = int(os.getenv("RS_MAX_IMAGE_BYTES", str(8 * 1024 * 1024)))

OCR_LANG = os.getenv("RS_OCR_LANG", "")
OCR_CONFIG = os.getenv("RS_OCR_CONFIG", "--psm 6")
OCR_MIN_CONF = float(os.getenv("RS_OCR_MIN_CONF", "55"))
OCR_HIGH_CONF = float(os.getenv("RS_OCR_HIGH_CONF", "75"))
OCR_WORKERS = int(os.getenv("RS_OCR_WORKERS", "2"))

TIME_GRACE_BEFORE = int(os.getenv("RS_TIME_GRACE_BEFORE", "120"))
TIME_GRACE_AFTER = int(os.getenv("RS_TIME_GRACE_AFTER", "300"))
REQUIRE_DEST = os.getenv("RS_REQUIRE_DEST", "1") == "1"
PHASH_MAX_DISTANCE = int(os.getenv("RS_PHASH_DISTANCE", "2"))
ELA_THRESHOLD = float(os.getenv("RS_ELA_THRESHOLD", "28.0"))

RATE_LIMIT_PER_MIN = int(os.getenv("RS_RATE_LIMIT", "120"))
ALLOW_PRIVATE_WEBHOOKS = os.getenv("RS_ALLOW_PRIVATE_WEBHOOKS", "0") == "1"
WEBHOOK_RETRY_SECONDS = [10, 60, 300, 1800, 7200]
RETENTION_DAYS = int(os.getenv("RS_RETENTION_DAYS", "60"))
RUN_JOBS = os.getenv("RS_RUN_JOBS", "1") == "1"
