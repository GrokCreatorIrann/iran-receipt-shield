from app import banks


def test_major_iranian_banks_bins():
    assert banks.identify_by_card("6037991122334455")["code"] == "melli"
    assert banks.identify_by_card("6037691122334455")["code"] == "saderat"
    assert banks.identify_by_card("6273531122334455")["code"] == "tejarat"
    assert banks.identify_by_card("6219861022334455")["code"] == "saman"
    assert banks.identify_by_card("6219861912345678")["code"] == "blu"
    assert banks.identify_by_card("6104337788990011")["code"] == "mellat"
    assert banks.identify_by_card("5892101122334455")["code"] == "sepah"
    assert banks.identify_by_card("5022291011223344")["code"] == "pasargad"
    assert banks.identify_by_card("5022291511223344")["code"] == "wepod"


def test_sheba_validation_and_bank_detection():
    valid_sheba = "IR820540102680020817909002"
    assert banks.validate_sheba(valid_sheba) is True
    assert banks.identify_by_sheba(valid_sheba)["code"] == "parsian"
    assert banks.validate_sheba("IR000540102680020817909002") is False


def test_luhn_check():
    assert banks.validate_luhn("6037-9910-0000-0001") is False
    base = "621986191234567"
    for d in range(10):
        cand = base + str(d)
        if banks.validate_luhn(cand):
            assert banks.identify_by_card(cand)["code"] == "blu"
            break
    else:
        assert False
