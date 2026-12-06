# آموزش کامل ۰ تا ۱۰۰ راه‌اندازی و اتصال IranReceiptShield

- **نویسنده:** `@Camaeal`
- **چنل:** `@GrokCreator`
- **رباتساز:** `@GrokCreatorBot`

این راهنما تمام مراحل از صفر تا اجرای نهایی روی **سرور مجازی (VPS / Ubuntu)**، **Docker**، **هاست اشتراکی cPanel** و اتصال به **ربات‌های تلگرام (PHP, Python, Node.js, Go)** را به صورت کامل و عملی پوشش می‌دهد.

---

## بخش ۱: پیش‌نیازها

برای استخراج دقیق متن فارسی از عکس رسیدها، موتور **Tesseract OCR** همراه با بسته زبان فارسی (`fas`) و انگلیسی (`eng`) نیاز است.

- نسخه پایتون پیشنهادی: `Python 3.10` تا `3.12`
- حداقل رم پیشنهادی: `1GB` (برای پردازش همزمان چند رسید `2GB` عالی است)

---

## بخش ۲: راه‌اندازی روی سرور لینوکس (Ubuntu / Debian VPS)

### گام ۱: نصب پیش‌نیازهای سیستم و OCR فارسی
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng libgl1
```

بررسی نصب درست تسرکت و زبان فارسی:
```bash
tesseract --list-langs
```
در خروجی باید `fas` و `eng` وجود داشته باشد.

### گام ۲: آپلود پروژه و ساخت محیط مجازی
```bash
mkdir -p /opt/iran-receipt-shield
cd /opt/iran-receipt-shield
# فایل‌های پروژه را در این مسیر قرار دهید یا unzip کنید
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### گام ۳: تست اولیه اجرا
```bash
export RS_ADMIN_TOKEN="my_super_secret_admin_token_2026"
export RS_DATA_DIR="/opt/iran-receipt-shield/data"
gunicorn -w 2 --threads 4 -b 0.0.0.0:8000 run:app
```
سپس در ترمینال دیگر تست بگیرید:
```bash
curl http://127.0.0.1:8000/health
```
خروجی باید `{"ok": true, "ocr": true, ...}` باشد.

### گام ۴: دائمی‌سازی با Systemd (اجرای ۲۴ ساعته در پس‌زمینه)
فایل آماده `deploy/iran-receipt-shield.service` را کپی کنید:
```bash
sudo cp deploy/iran-receipt-shield.service /etc/systemd/system/iran-receipt-shield.service
sudo nano /etc/systemd/system/iran-receipt-shield.service
```
مقدار `RS_ADMIN_TOKEN` را به یک رمز قوی تغییر دهید و سپس سرویس را فعال کنید:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now iran-receipt-shield
sudo systemctl status iran-receipt-shield
```

### گام ۵ (پیشنهادی): اتصال دامنه و SSL با Nginx
```nginx
server {
    listen 80;
    server_name api.yourdomain.ir;

    client_max_body_size 10M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```
و فعال‌سازی HTTPS رایگان با Certbot:
```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d api.yourdomain.ir
```

---

## بخش ۳: راه‌اندازی سریع با Docker (ساده‌ترین روش روی سرور)

فایل `docker-compose.yml` را باز کنید و `RS_ADMIN_TOKEN` را تغییر دهید، سپس اجرا کنید:
```bash
docker compose up -d --build
```
برای مشاهده لاگ‌ها:
```bash
docker compose logs -f
```
تمام داده‌ها و دیتابیس در پوشه `./data` ذخیره می‌شوند.

---

## بخش ۴: راه‌اندازی روی هاست اشتراکی cPanel

این پروژه کاملاً سازگار با **CloudLinux Python Selector (Passenger WSGI)** طراحی شده است.

### گام ۱: آپلود فایل‌ها
1. وارد **File Manager** در cPanel شوید.
2. پوشه‌ای به نام `iran-receipt-shield` در ریشه هاست (`/home/USERNAME/iran-receipt-shield`) بسازید و فایل‌های پروژه را داخل آن اکسترکت کنید.

### گام ۲: ساخت اپلیکیشن پایتون
1. وارد بخش **Setup Python App** شوید و روی **Create Application** کلیک کنید.
2. تنظیمات را دقیقاً به شکل زیر وارد کنید:
   - **Python version:** `3.11` یا `3.12`
   - **Application root:** `iran-receipt-shield`
   - **Application URL:** دامنه یا ساب‌دامین (مثلاً `pay.yourdomain.ir`)
   - **Application startup file:** `passenger_wsgi.py`
   - **Application Entry point:** `application`
3. در بخش **Environment variables** این متغیرها را اضافه کنید:
   - `RS_ADMIN_TOKEN` = یک رمز قوی دلخواه
   - `RS_RUN_JOBS` = `0`
   - `RS_DATA_DIR` = `/home/USERNAME/iran-receipt-shield/data`
4. روی **Create** کلیک کنید.

### گام ۳: نصب پکیج‌ها
1. در همان صفحه اپلیکیشن، بخش **Configuration files** عبارت `requirements.txt` را اضافه کرده و روی **Run Pip Install** کلیک کنید.
2. در صورت نیاز به Tesseract روی هاست اشتراکی، از پشتیبانی هاست بخواهید `tesseract-ocr` و `tesseract-ocr-fas` را روی سرور نصب یا فعال کنند (در اکثر هاست‌های پایتون حرفه‌ای از قبل نصب است).
3. روی دکمه **Restart** کلیک کنید و آدرس `https://pay.yourdomain.ir/health` را باز کنید.

### گام ۴: تنظیم Cron Job برای منقضی‌سازی فاکتورها و ارسال وب‌هوک
چون در cPanel اجرای ترد پس‌زمینه محدود است، فایل `cpanel_cron.py` را در بخش **Cron Jobs** سی‌پنل روی هر ۵ دقیقه تنظیم کنید:
```bash
*/5 * * * * /home/USERNAME/virtualenv/iran-receipt-shield/3.11/bin/python /home/USERNAME/iran-receipt-shield/cpanel_cron.py >/dev/null 2>&1
```

---

## بخش ۵: پیکربندی اولیه API (ساخت پذیرنده، کارت و تنظیمات پویا)

### ۱. ساخت پذیرنده (ربات) و دریافت API Key
```bash
curl -X POST https://api.yourdomain.ir/admin/merchants   -H "X-Admin-Token: YOUR_ADMIN_TOKEN"   -H "Content-Type: application/json"   -d '{
    "name": "MyTelegramShopBot",
    "webhook_url": "https://bot.yourdomain.ir/receipt-webhook"
  }'
```
در پاسخ، `api_key` و `webhook_secret` به شما داده می‌شود. آن‌ها را ذخیره کنید.

### ۲. ثبت کارت بانکی / شبا مقصد
سیستم به صورت خودکار شماره کارت ۱۶ رقمی را با الگوریتم **Luhn**، شماره شبا را با **Mod-97** و نام بانک را از روی پیش‌شماره (BIN) شناسایی و ثبت می‌کند:
```bash
curl -X POST https://api.yourdomain.ir/v1/cards   -H "X-API-Key: YOUR_API_KEY"   -H "Content-Type: application/json"   -d '{
    "card_number": "62198619XXXXXXXX",
    "sheba": "IR820560000000000000000001",
    "holder_name": "علی رضایی",
    "priority": 10
  }'
```
*(همچنین می‌توانید فقط `last4` و `bank` را ارسال کنید.)*

### ۳. شخصی‌سازی پویای ۰ تا ۱۰۰ تنظیمات (بدون ریستارت)
می‌توانید برای هر ربات سطح سخت‌گیری، بانک‌های مجاز/مسدود، ELA، قوانین Regex و حتی نوتیفیکیشن تلگرام ادمین را تنظیم کنید:
```bash
curl -X PUT https://api.yourdomain.ir/v1/settings   -H "X-API-Key: YOUR_API_KEY"   -H "Content-Type: application/json"   -d '{
    "strict_mode": "strict",
    "min_amount": 10000,
    "max_amount": 50000000,
    "invoice_ttl": 1800,
    "max_attempts": 3,
    "allowed_banks": ["blu", "saman", "melli", "mellat", "saderat", "tejarat"],
    "blocked_banks": [],
    "allowed_transfer_types": ["card_to_card", "paya", "pol"],
    "enable_ela": true,
    "ela_threshold": 24.0,
    "check_holder_name": false,
    "telegram_bot_token": "123456:ABC-DEF...",
    "telegram_admin_chat_id": "123456789",
    "telegram_notify_events": ["approved", "review", "rejected"]
  }'
```
سطوح آماده (`strict_mode`):
- `relaxed`: آسان‌گیر (مناسب رسیدهای بی‌کیفیت یا عکس از صفحه مانیتور)
- `balanced`: متعادل و پیش‌فرض (پیشنهادی برای اکثر فروشگاه‌ها)
- `strict`: سخت‌گیر (بررسی وضعیت موفق، ELA دقیق‌تر و تطابق نام دارنده)
- `paranoid`: فوق‌سخت‌گیر (الزام شبا، دقت OCR بالا و حساسیت حداکثری به دستکاری)

---

## بخش ۶: دو روش استفاده در ربات تلگرام

### روش اول (پیشنهادی): سیستم فاکتور با مبلغ یکتا
1. کاربر در ربات روی «افزایش موجودی ۱۰۰,۰۰۰ تومان» می‌زند.
2. ربات `POST /v1/invoice` را با `amount: 100000` صدا می‌زند.
3. سیستم مبلغ یکتا (مثلاً `100,047 تومان`) و مشخصات کارت مقصد را برمی‌گرداند.
4. کاربر دقیقاً `100,047 تومان` واریز کرده و عکس رسید را برای ربات می‌فرستد.
5. ربات عکس را به `POST /v1/receipt` ارسال می‌کند و پاسخ `approved` / `review` / `rejected` را همراه با `trust_score` و جزئیات بانک می‌گیرد.

### روش دوم: اسکن آنی بدون فاکتور (`/v1/scan`)
اگر ربات شما از قبل سیستم فاکتور دارد و فقط می‌خواهید عکس رسید را اسکن و استخراج کنید:
```bash
curl -X POST https://api.yourdomain.ir/v1/scan   -H "X-API-Key: YOUR_API_KEY"   -F "image=@receipt.jpg"   -F "expected_amount=250000"   -F "expected_dest_last4=1234"
```
خروجی شامل تمام اطلاعات استخراج‌شده (مبلغ، کد پیگیری، RRN، بانک، شبا، تاریخ، کارت مبدا/مقصد، نوع انتقال، وضعیت، امتیاز ELA و نتیجه تطابق `matched`) است.

---

## بخش ۷: اتصال سریع به ربات‌های تلگرام

### ۱. ربات تلگرام Python (`pyTelegramBotAPI` / `aiogram`)
فایل `sdk/python/receipt_shield.py` را کنار کد ربات قرار دهید:
```python
from receipt_shield import ReceiptShield

rs = ReceiptShield("YOUR_API_KEY", "https://api.yourdomain.ir")
inv = rs.create_invoice(amount=100000, user_id=123456)
res = rs.send_receipt(inv["invoice_id"], "receipt.jpg", wait=True)
print(res["decision"], res["trust_score"], res["bank"])
```
مثال‌های کامل در پوشه `sdk/python/examples/telebot_example.py` و `sdk/python/examples/aiogram_example.py` موجود است.

### ۲. ربات تلگرام PHP (مناسب هاست cPanel)
فایل `sdk/php/ReceiptShield.php` را `require_once` کنید:
```php
require_once 'ReceiptShield.php';
$rs = new ReceiptShield('YOUR_API_KEY', 'https://api.yourdomain.ir');
$inv = $rs->createInvoice(100000, $chatId);
$res = $rs->sendReceipt($inv['invoice_id'], '/tmp/receipt.jpg', true);
```
مثال کامل وب‌هوک تلگرام در `sdk/php/examples/telegram_webhook.php` موجود است.

### ۳. ربات تلگرام Node.js (`Telegraf` / `Grammy`)
از `sdk/nodejs/receiptShield.js` استفاده کنید:
```js
const { ReceiptShield } = require("./sdk/nodejs/receiptShield");
const rs = new ReceiptShield("YOUR_API_KEY", "https://api.yourdomain.ir");
const inv = await rs.createInvoice(100000, ctx.from.id);
const res = await rs.sendReceipt(inv.invoice_id, buffer, true);
```

### ۴. ربات تلگرام Go
پکیج آماده در `sdk/go/receiptshield.go` قرار دارد.

---

## بخش ۸: امنیت و بررسی امضای وب‌هوک

تمام وب‌هوک‌های ارسالی دارای هدرهای `X-Timestamp` و `X-Signature` (HMAC-SHA256) هستند. همیشه در ربات خود با متد `ReceiptShield.verify_webhook(...)` (یا `ReceiptShield::verifyWebhook(...)` در PHP) امضا را بررسی کنید تا از جعلی نبودن درخواست مطمئن شوید.

---

## بخش ۹: عیب‌یابی سریع

| خطا | علت و راه‌حل |
|---|---|
| `ocr: false` در `/health` | پکیج `tesseract-ocr` روی سرور نصب نیست یا در `PATH` قرار ندارد. |
| `invalid_admin_token` | متغیر محیطی `RS_ADMIN_TOKEN` ست نشده یا با هدر ارسالی متفاوت است. |
| `no_card` | ابتدا حداقل یک کارت با `POST /v1/cards` ثبت کنید. |
| `card_busy` | ۹۹ فاکتور همزمان روی یک کارت با یک مبلغ پایه باز است؛ کارت دوم اضافه کنید یا `unique_range` را در `/v1/settings` افزایش دهید. |
| `image_too_small` | عکس ارسالی کمتر از ۳۰۰ پیکسل است (در تلگرام همیشه آخرین سایز `photo[-1]` را دانلود کنید). |
