import io

from conftest import make_png, new_invoice, receipt_lines, upload


def test_health_and_meta(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["meta"]["author"] == "@Camaeal"
    assert body["meta"]["channel"] == "@GrokCreator"
    assert body["meta"]["bot_maker"] == "@GrokCreatorBot"


def test_banks_endpoints(client):
    r = client.get("/v1/banks")
    assert r.status_code == 200
    assert r.get_json()["count"] >= 35
    r2 = client.post("/v1/banks/identify", json={"card_number": "6219861912345678", "sheba": "IR820540102680020817909002"})
    assert r2.status_code == 200
    data = r2.get_json()
    assert data["card"]["bank"]["code"] == "blu"
    assert data["sheba"]["valid"] is True
    assert data["sheba"]["bank"]["code"] == "parsian"


def test_dynamic_settings_and_presets(client, merchant):
    h = merchant["headers"]
    r = client.get("/v1/settings", headers=h)
    assert r.status_code == 200
    assert r.get_json()["settings"]["strict_mode"] == "balanced"

    r = client.put(
        "/v1/settings",
        json={"strict_mode": "strict", "allowed_banks": ["saman", "blu", "melli"], "max_attempts": 5},
        headers=h,
    )
    assert r.status_code == 200
    st = r.get_json()["settings"]
    assert st["strict_mode"] == "strict"
    assert st["allowed_banks"] == ["saman", "blu", "melli"]
    assert st["max_attempts"] == 5

    r = client.post("/v1/settings/reset", headers=h)
    assert r.status_code == 200
    assert r.get_json()["settings"]["strict_mode"] == "balanced"


def test_happy_path_approved_with_trust_score(client, merchant, fake_ocr):
    inv = new_invoice(client, merchant)
    fake_ocr["lines"] = receipt_lines(inv["pay_amount"])
    r = upload(client, merchant, inv["invoice_id"])
    body = r.get_json()
    assert r.status_code == 200, body
    assert body["decision"] == "approved"
    assert body["trust_score"] == 100
    assert body["risk_level"] == "low"
    assert body["bank"]["code"] == "saman"
    assert body["receipt_status"] == "success"


def test_failed_transaction_auto_rejected(client, merchant, fake_ocr):
    inv = new_invoice(client, merchant)
    fake_ocr["lines"] = receipt_lines(inv["pay_amount"], status_line="تراکنش ناموفق")
    body = upload(client, merchant, inv["invoice_id"]).get_json()
    assert body["decision"] == "rejected"
    assert "transaction_failed" in body["reasons"]


def test_blocked_bank_rejected(client, merchant, fake_ocr):
    client.put("/v1/settings", json={"blocked_banks": ["tejarat"]}, headers=merchant["headers"])
    inv = new_invoice(client, merchant)
    fake_ocr["lines"] = receipt_lines(inv["pay_amount"], bank_line="رسید بانک تجارت")
    body = upload(client, merchant, inv["invoice_id"]).get_json()
    assert body["decision"] == "rejected"
    assert "blocked_bank" in body["reasons"]


def test_stateless_scan_endpoint(client, merchant, fake_ocr):
    fake_ocr["lines"] = receipt_lines(250000, bank_line="رسید بلوبانک")
    r = client.post(
        "/v1/scan",
        data={
            "expected_amount": "250000",
            "expected_dest_last4": "1234",
            "expected_bank": "blu",
            "image": (io.BytesIO(make_png(7)), "scan.png"),
        },
        headers=merchant["headers"],
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    body = r.get_json()
    assert body["matched"] is True
    assert body["parsed"]["bank"]["code"] == "blu"
    assert "ela_score" in body["forensics"]


def test_duplicate_tracking_rejected(client, merchant, fake_ocr):
    a = new_invoice(client, merchant)
    fake_ocr["lines"] = receipt_lines(a["pay_amount"], tracking="555000111222")
    assert upload(client, merchant, a["invoice_id"], seed=1).get_json()["decision"] == "approved"
    b = new_invoice(client, merchant)
    fake_ocr["lines"] = receipt_lines(b["pay_amount"], tracking="555000111222")
    res = upload(client, merchant, b["invoice_id"], seed=2).get_json()
    assert res["decision"] == "rejected"
    assert "duplicate_tracking" in res["reasons"]
