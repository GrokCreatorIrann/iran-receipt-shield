# Contributing to IranReceiptShield

Contributions are welcome — bug fixes, new bank profiles, better Persian OCR parsing, SDK improvements, and documentation in English or Persian.

## How to contribute

1. Fork the repository and create a branch from `main`.
2. Install dependencies and run the tests:
   ```bash
   pip install -r requirements.txt
   python -m pytest tests -q
   ```
3. Keep changes focused: one fix or feature per pull request.
4. Add or update tests for parser / bank / API changes.
5. Do not commit secrets, API keys, real receipt images, or the `data/` directory.

## Adding a bank

Add the bank's BIN prefixes, Sheba code, and receipt keywords in `app/banks.py` / `app/profiles.py`, and add a test in `tests/test_banks.py`.

## Reporting issues

Please include: the bank/app the receipt came from, what the OCR read vs. what the receipt actually says (mask card numbers — send only the last 4 digits), and the API response / decision. Never share full card numbers, Sheba numbers, or personal data in an issue.
