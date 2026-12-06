from app import parser
from app.jalali import epoch_to_jalali_parts, gregorian_to_jalali, jalali_to_epoch, jalali_to_gregorian


def test_jalali_known_dates():
    assert jalali_to_gregorian(1405, 9, 15) == (2026, 12, 6)
    assert gregorian_to_jalali(2026, 12, 6) == (1405, 9, 15)
    assert jalali_to_gregorian(1403, 1, 1) == (2024, 3, 20)
    assert jalali_to_gregorian(1399, 12, 30) == (2021, 3, 20)


def test_epoch_roundtrip():
    e = jalali_to_epoch(1405, 9, 15, 15, 30, 12)
    assert epoch_to_jalali_parts(e) == (1405, 9, 15, 15, 30, 12)


def test_persian_digits_and_toman():
    f = parser.parse(["بلوبانک", "تراکنش موفق", "مبلغ: ۵۰٬۰۰۷ تومان", "شماره پیگیری: ۱۲۳۴۵۶۷۸۹۰۱۲"])
    assert f["amounts"] == [(50007, "toman")]
    assert f["tracking_no"] == "123456789012"
    assert f["bank"]["code"] == "blu"
    assert f["status"] == "success"


def test_rial_and_failed_status():
    f = parser.parse(["بانک تجارت", "تراکنش ناموفق", "مبلغ 500,070 ریال"])
    assert f["amounts"] == [(500070, "rial")]
    assert f["bank"]["code"] == "tejarat"
    assert f["status"] == "failed"


def test_persian_month_date_and_paya():
    f = parser.parse([
        "رسید انتقال پایا بانک صادرات",
        "تاریخ ۱۵ آذر ۱۴۰۵ ساعت ۱۴:۲۰:۰۰",
        "شبا مقصد IR820540102680020817909002",
        "مبلغ ۲,۵۰۰,۰۰۰ ریال",
    ])
    assert f["transfer_type"] == "paya"
    assert f["paid_at"] == jalali_to_epoch(1405, 9, 15, 14, 20, 0)
    assert f["shebas"][0]["valid"] is True
    assert f["shebas"][0]["bank"]["code"] == "parsian"


def test_dest_and_source_separation():
    f = parser.parse([
        "کارت مبدا 6219-86**-****-9876",
        "کارت مقصد 6037-99**-****-1234",
        "به نام علی رضایی",
    ])
    assert f["dest_explicit_last4"] == ["1234"]
    assert f["source_last4"] == ["9876"]
    assert f["holder_name"] == "علی رضایی"


def test_fee_ignored_and_empty():
    f = parser.parse(["کارمزد 1,200 ریال", "مبلغ 50,000 تومان"])
    assert f["amounts"] == [(50000, "toman")]
    e = parser.parse([])
    assert e["amounts"] == [] and e["tracking_no"] is None and e["paid_at"] is None
