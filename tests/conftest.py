import io
import os
import pathlib
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="irs_test_")
os.environ["RS_DATA_DIR"] = _tmp
os.environ["RS_ADMIN_TOKEN"] = "admintest"
os.environ["RS_RUN_JOBS"] = "0"
os.environ["RS_ALLOW_PRIVATE_WEBHOOKS"] = "1"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest
from PIL import Image

from app import create_app, db, ocr
from app.jalali import epoch_to_jalali_parts
from app.util import now


@pytest.fixture
def client():
    app = create_app(testing=True)
    db.reset()
    yield app.test_client()


@pytest.fixture
def merchant(client):
    r = client.post(
        "/admin/merchants",
        json={"name": "shop", "webhook_url": "http://localhost:9/hook"},
        headers={"X-Admin-Token": "admintest"},
    )
    assert r.status_code == 201
    data = r.get_json()
    headers = {"X-API-Key": data["api_key"]}
    r = client.post("/v1/cards", json={"last4": "1234", "bank": "ملی"}, headers=headers)
    assert r.status_code == 201
    return {"headers": headers, "secret": data["webhook_secret"], "id": data["merchant_id"]}


@pytest.fixture
def fake_ocr(monkeypatch):
    state = {"lines": [], "conf": 90.0}

    def read(png):
        return {"lines": list(state["lines"]), "conf": state["conf"]}

    monkeypatch.setattr(ocr, "read", read)
    return state


def make_png(seed):
    rng = np.random.RandomState(seed)
    arr = rng.randint(0, 255, (500, 400, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, "PNG")
    return buf.getvalue()


def to_fa(s):
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def receipt_lines(
    amount,
    tracking="123456789012",
    dest="1234",
    seconds_ago=10,
    unit="تومان",
    persian=True,
    bank_line="رسید انتقال وجه بانک سامان",
    status_line="تراکنش موفق",
):
    jy, jm, jd, hh, mi, ss = epoch_to_jalali_parts(now() - seconds_ago)
    lines = [
        bank_line,
        status_line,
        f"مبلغ {amount:,} {unit}",
        f"شماره پیگیری {tracking}" if tracking else "بدون شماره",
        f"تاریخ {jy}/{jm:02d}/{jd:02d} - {hh:02d}:{mi:02d}:{ss:02d}",
        f"کارت مقصد 6037-99**-****-{dest}",
    ]
    return [to_fa(l) for l in lines] if persian else lines


def new_invoice(client, merchant, amount=50000, **extra):
    r = client.post("/v1/invoice", json={"amount": amount, "user_id": "u1", **extra}, headers=merchant["headers"])
    assert r.status_code in (200, 201), r.get_json()
    return r.get_json()


def upload(client, merchant, invoice_id, seed=1):
    return client.post(
        "/v1/receipt",
        data={"invoice_id": invoice_id, "image": (io.BytesIO(make_png(seed)), "r.png")},
        headers=merchant["headers"],
        content_type="multipart/form-data",
    )
