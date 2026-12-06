import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault("RS_RUN_JOBS", "0")

from app import db, jobs, webhooks

db.init()
expired = jobs.sweep_once()
sent = webhooks.dispatch_once(limit=50)
cleaned = jobs.cleanup_once()
print(f"expired={expired} webhooks={sent} cleaned={cleaned}")
