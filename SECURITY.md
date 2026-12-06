# Security Policy

## Reporting a vulnerability

Please report security issues privately instead of opening a public issue — contact the author via the channel listed in the README (`@GrokCreator`). Include steps to reproduce and the affected version. Please allow reasonable time for a fix before public disclosure.

## Deployment checklist

- Set a long, random `RS_ADMIN_TOKEN` and rotate it if it ever leaks.
- Run the API behind HTTPS only (Nginx + Certbot, see `GUIDE_0_TO_100.md`).
- Verify webhook signatures (HMAC) on your bot before acting on a delivery.
- Keep `data/` out of git and out of public web roots; receipts are sensitive personal data.
- Keep Tesseract, Pillow, OpenCV and Flask up to date; run `pip install -U -r requirements.txt` on a schedule.
- Do not log or store full card numbers or Sheba numbers outside the database.

## Scope

This service performs heuristic OCR and image-forensics checks. It is **not** an official bank verification and must not be presented as proof of payment on its own. High-value or disputed orders should always be reconciled manually.
