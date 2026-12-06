import hashlib
import hmac
import os
import time

import requests

AUTHOR = "@Camaeal"
CHANNEL = "@GrokCreator"
BOT_MAKER = "@GrokCreatorBot"


class ReceiptShieldError(Exception):
    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


class ReceiptShield:
    def __init__(self, api_key, base_url="http://127.0.0.1:8000", timeout=60):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _call(self, method, path, **kw):
        headers = kw.pop("headers", {})
        headers["X-API-Key"] = self.api_key
        r = requests.request(method, self.base_url + path, headers=headers, timeout=self.timeout, **kw)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            err = data.get("error", {})
            raise ReceiptShieldError(r.status_code, err.get("code", "http_error"), err.get("message", r.text[:200]))
        return data

    def meta(self):
        return self._call("GET", "/meta")

    def list_banks(self):
        return self._call("GET", "/v1/banks")

    def identify_bank(self, card_number=None, sheba=None, text=None):
        body = {}
        if card_number:
            body["card_number"] = card_number
        if sheba:
            body["sheba"] = sheba
        if text:
            body["text"] = text
        return self._call("POST", "/v1/banks/identify", json=body)

    def get_settings(self):
        return self._call("GET", "/v1/settings")

    def update_settings(self, **settings):
        return self._call("PUT", "/v1/settings", json=settings)

    def reset_settings(self):
        return self._call("POST", "/v1/settings/reset")

    def add_card(self, last4=None, card_number=None, sheba=None, bank=None, holder_name=None, priority=0):
        body = {"priority": priority}
        if last4:
            body["last4"] = last4
        if card_number:
            body["card_number"] = card_number
        if sheba:
            body["sheba"] = sheba
        if bank:
            body["bank"] = bank
        if holder_name:
            body["holder_name"] = holder_name
        return self._call("POST", "/v1/cards", json=body)

    def list_cards(self):
        return self._call("GET", "/v1/cards")

    def create_invoice(self, amount, user_id=None, card_id=None, ttl=None, idempotency_key=None):
        body = {"amount": int(amount)}
        if user_id is not None:
            body["user_id"] = str(user_id)
        if card_id:
            body["card_id"] = card_id
        if ttl:
            body["ttl"] = ttl
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        return self._call("POST", "/v1/invoice", json=body, headers=headers)

    def send_receipt(self, invoice_id, image, wait=True):
        if isinstance(image, (str, os.PathLike)):
            with open(image, "rb") as f:
                content = f.read()
        else:
            content = image
        return self._call(
            "POST",
            "/v1/receipt",
            data={"invoice_id": invoice_id, "mode": "sync" if wait else "async"},
            files={"image": ("receipt.jpg", content)},
        )

    def scan_receipt(self, image, expected_amount=None, expected_dest_last4=None, expected_sheba=None, expected_bank=None):
        if isinstance(image, (str, os.PathLike)):
            with open(image, "rb") as f:
                content = f.read()
        else:
            content = image
        form = {}
        if expected_amount is not None:
            form["expected_amount"] = str(int(expected_amount))
        if expected_dest_last4:
            form["expected_dest_last4"] = str(expected_dest_last4)
        if expected_sheba:
            form["expected_sheba"] = str(expected_sheba)
        if expected_bank:
            form["expected_bank"] = str(expected_bank)
        return self._call("POST", "/v1/scan", data=form, files={"image": ("receipt.jpg", content)})

    def get_invoice(self, invoice_id):
        return self._call("GET", f"/v1/invoice/{invoice_id}")

    def list_invoices(self, status=None, limit=50):
        params = {"limit": limit}
        if status:
            params["status"] = status
        return self._call("GET", "/v1/invoices", params=params)

    def resolve(self, invoice_id, approve):
        return self._call(
            "POST", f"/v1/invoice/{invoice_id}/resolve", json={"action": "approve" if approve else "reject"}
        )

    def set_webhook(self, url, regenerate_secret=False):
        return self._call("PUT", "/v1/webhook-config", json={"url": url, "regenerate_secret": regenerate_secret})

    def stats(self):
        return self._call("GET", "/v1/stats")

    @staticmethod
    def verify_webhook(secret, headers, body, tolerance=300):
        ts = headers.get("X-Timestamp", "")
        sig = headers.get("X-Signature", "")
        if not ts.isdigit() or abs(time.time() - int(ts)) > tolerance:
            return False
        if isinstance(body, str):
            body = body.encode()
        expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)
