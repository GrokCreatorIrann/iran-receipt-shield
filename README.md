# IranReceiptShield

**Self-hosted API that verifies Iranian bank transfer receipts for Telegram bots: Persian OCR, unique-amount invoices, duplicate and tamper checks (ELA / pHash), signed webhooks.**

> IranReceiptShield یک سرویس API است که رسید کارت‌به‌کارت را برای ربات‌های تلگرام خودکار بررسی می‌کند. ربات فاکتور با مبلغ یکتا می‌سازد، کاربر رسید می‌فرستد، سرویس با OCR فارسی مبلغ، شماره پیگیری، زمان و کارت مقصد را می‌خواند و رسید تکراری یا دستکاری‌شده را رد می‌کند. نتیجه (`approved` / `rejected` / `review`) با وب‌هوک امضادار برمی‌گردد. SDK برای Python، PHP، Node.js و Go دارد و روی VPS، Docker و cPanel اجرا می‌شود.

- **Author:** `@Camaeal`
- **Channel:** `@GrokCreator`
- **Bot maker:** `@GrokCreatorBot`
- **Version:** 2.5.0 · **Stack:** Python 3.10–3.12, Flask, Tesseract OCR, SQLite
- **Topics:** `telegram-bot` `ocr` `persian` `iran` `fraud-detection` `receipt` `payment-verification` `flask` `python` `tesseract`

For the full step-by-step setup guide in Persian (0 to 100: VPS, Docker, cPanel, Telegram bots), see [`GUIDE_0_TO_100.md`](./GUIDE_0_TO_100.md).

## How it works

```
Telegram bot                    IranReceiptShield                    User
     │  POST /v1/invoice               │                               │
     │  (unique pay_amount) ──────────►│                               │
     │◄─ invoice + card ───────────────│                               │
     │  "Pay 1,234,567 تومان to ..." ─────────────────────────────────►│
     │                                 │  user sends receipt photo     │
     │  POST /v1/receipt ─────────────►│◄──────────────────────────────│
     │  OCR → parse → ELA/pHash → decide                             │
     │◄─ approved / rejected / review ─│                               │
     │  signed webhook (HMAC) ────────►│  bot delivers the order       │
```

1. **Unique-amount invoice** — every invoice gets a slightly different payable amount, so a receipt can only match one order.
2. **Persian OCR** — Tesseract (`fas+eng`) reads amount, tracking code, RRN, date/time and destination card from the receipt image.
3. **Anti-fraud** — duplicate detection with SHA-256 + DCT pHash + dHash, tamper analysis with ELA, editor-metadata detection, and a Trust Score (0–100).
4. **Decision** — `approved`, `rejected`, or `review` (manual check). The result is returned to the API caller and delivered to your bot by a signed webhook.

## Features

- 40+ Iranian banks, neobanks, credit institutions and payment apps (Melli, Sepah and merged banks, Mellat, Saderat, Tejarat, Keshavarzi, Maskan, Refah, Saman, BluBank, Pasargad, Vipad, Parsian, Eghtesad Novin, Karafarin, Sina, Shahr, Day, Ayandeh, Abank, Sarmaye, Post Bank, Tosee Taavon, Tosee Saderat, Sanat va Madan, Gardeshgari, Iran Zamin, Khavarmianeh, Bankino, Mehr Iran, Resalat, Iran-Venezuela, Mellal, Noor, Caspian, AP, TAP, 724, Seke, Hamrah Card, DigiPay, SnappPay, Shaparak).
- Card validation with **Luhn** (16-digit cards) and Sheba validation with **ISO 7064 Mod-97-10** (`IR...`).
- Automatic bank detection from card BIN (6- and 8-digit), Sheba bank code, and receipt text.
- Dark-mode receipts (BluBank, Mobilet, …), Jalali dates in numeric/text form, and smart Rial/Toman conversion.
- Source/destination card separation, account-holder name, tracking code, RRN, transaction type (card-to-card, Paya, Satna, Pol, internal, gateway, bill) and status (successful / failed / pending).
- Per-merchant settings (0–100) via `/v1/settings`, without restart.
- Two modes: invoiced (`/v1/invoice` + `/v1/receipt`) and instant scan without an invoice (`/v1/scan`).

## Quick start (Docker)

```bash
git clone https://github.com/<your-username>/iran-receipt-shield.git
cd iran-receipt-shield
cp .env.example .env   # set a strong RS_ADMIN_TOKEN
docker compose up -d --build
curl http://127.0.0.1:8000/health
# {"ok": true, "ocr": true, "meta": {"project": "IranReceiptShield", "version": "2.5.0", ...}}
```

Without Docker:

```bash
sudo apt install -y python3 python3-venv tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng libgl1
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export RS_ADMIN_TOKEN="change-me-strong-token"
gunicorn -w 2 --threads 4 -b 0.0.0.0:8000 run:app
```

## API at a glance

Auth: merchant calls use the `X-API-Key` header; admin calls use `X-Admin-Token`.

| Method & path | Purpose |
|---|---|
| `GET /health` · `GET /meta` | Health / project info |
| `GET /v1/banks` · `POST /v1/banks/identify` | Supported banks / identify a bank from card, Sheba or text |
| `POST /admin/merchants` | Create a merchant (bot) and get its API key |
| `GET /v1/settings` · `PUT /v1/settings` · `POST /v1/settings/reset` | Per-merchant thresholds and behaviour |
| `POST /v1/cards` · `GET /v1/cards` · `DELETE /v1/cards/<id>` | Destination cards / Sheba |
| `POST /v1/invoice` · `GET /v1/invoice/<id>` · `GET /v1/invoices` | Create and list unique-amount invoices |
| `POST /v1/receipt` | Submit a receipt image (`multipart/form-data`: `invoice_id` + `image`) |
| `POST /v1/scan` | Instant scan without an invoice (`expected_amount`, `expected_dest_last4`, …) |
| `POST /v1/invoice/<id>/resolve` | Manually approve / reject a `review` invoice |
| `GET /v1/stats` | Last-30-days stats and auto-approve rate |
| `PUT /v1/webhook-config` · `POST /v1/webhook-test` | Signed-webhook URL and test delivery |

Example — create an invoice (Python SDK):

```python
from receipt_shield import ReceiptShield

shield = ReceiptShield(api_key="YOUR_API_KEY", base_url="http://127.0.0.1:8000")
invoice = shield.create_invoice(amount=100000, external_user_id="123456")
print(invoice["pay_amount"])  # unique amount the user must pay, e.g. 100037
```

Example — submit a receipt:

```bash
curl -X POST http://127.0.0.1:8000/v1/receipt \
  -H "X-API-Key: YOUR_API_KEY" \
  -F invoice_id=<invoice_id> -F image=@receipt.jpg
```

## SDKs

| Language | Path | Example |
|---|---|---|
| Python | [`sdk/python/receipt_shield.py`](./sdk/python/receipt_shield.py) | [`sdk/python/examples/aiogram_example.py`](./sdk/python/examples/aiogram_example.py), [`sdk/python/examples/telebot_example.py`](./sdk/python/examples/telebot_example.py) |
| PHP | [`sdk/php/ReceiptShield.php`](./sdk/php/ReceiptShield.php) | [`sdk/php/examples/telegram_webhook.php`](./sdk/php/examples/telegram_webhook.php) |
| Node.js | [`sdk/nodejs/receiptShield.js`](./sdk/nodejs/receiptShield.js) | [`sdk/nodejs/package.json`](./sdk/nodejs/package.json) |
| Go | [`sdk/go/receiptshield.go`](./sdk/go/receiptshield.go) | — |

Any other language can call the REST API directly — it is plain JSON + `multipart/form-data`.

## Configuration

Copy `.env.example` to `.env` (or export the variables). The important ones:

| Variable | Default | Notes |
|---|---|---|
| `RS_ADMIN_TOKEN` | — (required) | Strong random token for admin endpoints |
| `RS_DATA_DIR` | `./data` | SQLite DB + stored receipt images |
| `RS_OCR_LANG` | `fas+eng` | Tesseract languages |
| `RS_INVOICE_TTL` | `1800` | Invoice lifetime, seconds |
| `RS_MAX_ATTEMPTS` | `3` | Receipt submissions per invoice |
| `RS_UNIQUE_RANGE` | `99` | Range used to make the payable amount unique |
| `RS_RATE_LIMIT` | `120` | Requests per minute per merchant |
| `RS_RETENTION_DAYS` | `60` | How long receipts are kept |

## Security

- Never commit a real `RS_ADMIN_TOKEN`, API key, or the `data/` directory (see `.gitignore`).
- Always run behind HTTPS (Nginx + Certbot — see the guide) and verify webhook signatures (HMAC) on your bot side; see [`SECURITY.md`](./SECURITY.md).
- Receipts are stored locally under `RS_DATA_DIR/receipts` and are deleted after `RS_RETENTION_DAYS`.

## Limitations — please read

This is a **heuristic verification** service, not an official bank confirmation. OCR can misread low-quality images, and image forensics can only flag likely tampering — it cannot prove a transfer happened. Always keep the `review` path for borderline cases, and reconcile high-value orders against your own bank statement. The project is not affiliated with any bank, Shaparak, or Telegram.

## Contributing

Bug reports and pull requests are welcome — see [`CONTRIBUTING.md`](./CONTRIBUTING.md). Run the tests before submitting:

```bash
pip install -r requirements.txt
python -m pytest tests -q
```

## License

MIT — see [`LICENSE`](./LICENSE).

---

## فارسی

**IranReceiptShield** سرویس API خودمیزبان برای تایید رسید کارت‌به‌کارت ایرانی در ربات‌های تلگرام است: OCR فارسی، فاکتور با مبلغ یکتا، تشخیص رسید تکراری و دستکاری‌شده (ELA / pHash) و وب‌هوک امضادار.

ربات فاکتور با مبلغ یکتا می‌سازد، کاربر رسید می‌فرستد، سرویس با OCR فارسی مبلغ، شماره پیگیری، زمان و کارت مقصد را می‌خواند و رسید تکراری یا دستکاری‌شده را رد می‌کند. نتیجه (`approved` / `rejected` / `review`) با وب‌هوک امضادار برمی‌گردد. SDK برای Python، PHP، Node.js و Go دارد و روی VPS، Docker و cPanel اجرا می‌شود.

آموزش کامل نصب و اتصال به ربات تلگرام در فایل [`GUIDE_0_TO_100.md`](./GUIDE_0_TO_100.md) است.
