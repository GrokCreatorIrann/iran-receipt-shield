import re

from .util import digits_only, normalize_text

IRAN_BANKS = [
    {"code": "blu", "fa": "بلوبانک", "en": "Blu Bank", "category": "neobank", "bins": ["62198619", "62198618"], "sheba_codes": [], "keywords": ["بلوبانک", "بلو بانک", "blubank", "blu bank", "blu"]},
    {"code": "saman", "fa": "بانک سامان", "en": "Saman Bank", "category": "private", "bins": ["621986"], "sheba_codes": ["056"], "keywords": ["بانک سامان", "موبایلت", "سامان", "saman"]},
    {"code": "melli", "fa": "بانک ملی ایران", "en": "Bank Melli Iran", "category": "state", "bins": ["603799", "170019"], "sheba_codes": ["017"], "keywords": ["بانک ملی", "بام ملی", "سامانه بام", "ملی ایران", "melli", "bmi"]},
    {"code": "mellat", "fa": "بانک ملت", "en": "Bank Mellat", "category": "private", "bins": ["610433", "991975"], "sheba_codes": ["012"], "keywords": ["بانک ملت", "همراه بانک ملت", "مگابانک", "به پرداخت", "mellat"]},
    {"code": "saderat", "fa": "بانک صادرات ایران", "en": "Bank Saderat Iran", "category": "private", "bins": ["603769", "903769"], "sheba_codes": ["019"], "keywords": ["بانک صادرات", "همراه بانک صادرات", "صاپ", "سپهر", "saderat", "bsi"]},
    {"code": "tejarat", "fa": "بانک تجارت", "en": "Tejarat Bank", "category": "private", "bins": ["627353", "585983"], "sheba_codes": ["018"], "keywords": ["بانک تجارت", "همراه بانک تجارت", "باجت", "تجارت", "tejarat"]},
    {"code": "sepah", "fa": "بانک سپه", "en": "Bank Sepah", "category": "state", "bins": ["589210", "627381", "639599", "505801", "636949", "639370"], "sheba_codes": ["015"], "keywords": ["بانک سپه", "امیدبانک", "انصار", "قوامین", "کوثر", "حکمت ایرانیان", "مهر اقتصاد", "sepah"]},
    {"code": "keshavarzi", "fa": "بانک کشاورزی", "en": "Bank Keshavarzi", "category": "state", "bins": ["603770", "639217"], "sheba_codes": ["016"], "keywords": ["بانک کشاورزی", "کشاورزی", "keshavarzi", "bki"]},
    {"code": "maskan", "fa": "بانک مسکن", "en": "Bank Maskan", "category": "state", "bins": ["628023"], "sheba_codes": ["014"], "keywords": ["بانک مسکن", "مسکن", "maskan"]},
    {"code": "refah", "fa": "بانک رفاه کارگران", "en": "Refah Bank", "category": "state", "bins": ["589463"], "sheba_codes": ["013"], "keywords": ["بانک رفاه", "رفاه کارگران", "رفاه", "refah"]},
    {"code": "wepod", "fa": "ویپاد", "en": "Wepod", "category": "neobank", "bins": ["50222915", "63934715"], "sheba_codes": [], "keywords": ["ویپاد", "wepod"]},
    {"code": "pasargad", "fa": "بانک پاسارگاد", "en": "Bank Pasargad", "category": "private", "bins": ["502229", "639347"], "sheba_codes": ["057"], "keywords": ["بانک پاسارگاد", "پاسارگاد", "پات", "pasargad", "bpi"]},
    {"code": "parsian", "fa": "بانک پارسیان", "en": "Parsian Bank", "category": "private", "bins": ["622106", "639194", "627884"], "sheba_codes": ["054"], "keywords": ["بانک پارسیان", "پارسیان", "پککو", "parsian"]},
    {"code": "enbank", "fa": "بانک اقتصاد نوین", "en": "Eghtesad Novin Bank", "category": "private", "bins": ["627412"], "sheba_codes": ["055"], "keywords": ["اقتصاد نوین", "همراه نوین", "eghtesad novin", "enbank"]},
    {"code": "karafarin", "fa": "بانک کارآفرین", "en": "Karafarin Bank", "category": "private", "bins": ["627488", "502910"], "sheba_codes": ["053"], "keywords": ["بانک کارآفرین", "کارآفرین", "کارافرین", "karafarin"]},
    {"code": "sina", "fa": "بانک سینا", "en": "Sina Bank", "category": "private", "bins": ["639346"], "sheba_codes": ["059"], "keywords": ["بانک سینا", "سیناموبایل", "sina bank"]},
    {"code": "shahr", "fa": "بانک شهر", "en": "Shahr Bank", "category": "private", "bins": ["502806", "504706"], "sheba_codes": ["061"], "keywords": ["بانک شهر", "همراه شهر", "شهر پلاس", "shahr"]},
    {"code": "day", "fa": "بانک دی", "en": "Bank Day", "category": "private", "bins": ["502938"], "sheba_codes": ["066"], "keywords": ["بانک دی", "دی جت", "day bank"]},
    {"code": "abank", "fa": "آبانک", "en": "Abank", "category": "neobank", "bins": [], "sheba_codes": [], "keywords": ["آبانک", "ابانک", "abank"]},
    {"code": "ayandeh", "fa": "بانک آینده", "en": "Ayandeh Bank", "category": "private", "bins": ["636214"], "sheba_codes": ["062"], "keywords": ["بانک آینده", "بانک اینده", "کیلید", "آینده", "ayandeh"]},
    {"code": "sarmayeh", "fa": "بانک سرمایه", "en": "Sarmayeh Bank", "category": "private", "bins": ["639607"], "sheba_codes": ["058"], "keywords": ["بانک سرمایه", "سرمایه", "sarmayeh"]},
    {"code": "postbank", "fa": "پست بانک ایران", "en": "Post Bank of Iran", "category": "state", "bins": ["627760"], "sheba_codes": ["021"], "keywords": ["پست بانک", "post bank", "postbank"]},
    {"code": "ttbank", "fa": "بانک توسعه تعاون", "en": "Tosee Taavon Bank", "category": "state", "bins": ["502908"], "sheba_codes": ["022"], "keywords": ["توسعه تعاون", "ttbank"]},
    {"code": "edbi", "fa": "بانک توسعه صادرات", "en": "Export Development Bank", "category": "state", "bins": ["627648", "207177"], "sheba_codes": ["020"], "keywords": ["توسعه صادرات", "edbi"]},
    {"code": "bim", "fa": "بانک صنعت و معدن", "en": "Bank of Industry and Mine", "category": "state", "bins": ["627961"], "sheba_codes": ["011"], "keywords": ["صنعت و معدن", "bim"]},
    {"code": "gardeshgari", "fa": "بانک گردشگری", "en": "Tourism Bank", "category": "private", "bins": ["505416"], "sheba_codes": ["064"], "keywords": ["بانک گردشگری", "گردشگری", "توبانک", "tourism bank", "gardeshgari"]},
    {"code": "iranzamin", "fa": "بانک ایران زمین", "en": "Iran Zamin Bank", "category": "private", "bins": ["505785"], "sheba_codes": ["069"], "keywords": ["ایران زمین", "فرازبانک", "iranzamin"]},
    {"code": "bankino", "fa": "بانکی نو", "en": "Bankino", "category": "neobank", "bins": [], "sheba_codes": [], "keywords": ["بانکی نو", "بانکینو", "bankino"]},
    {"code": "khavarmianeh", "fa": "بانک خاورمیانه", "en": "Middle East Bank", "category": "private", "bins": ["585947"], "sheba_codes": ["078"], "keywords": ["خاورمیانه", "middle east bank"]},
    {"code": "mehriran", "fa": "بانک قرض الحسنه مهر ایران", "en": "Mehr Iran Bank", "category": "qarz", "bins": ["606373"], "sheba_codes": ["060"], "keywords": ["مهر ایران", "کیوبانک", "قرض الحسنه مهر", "mehr iran"]},
    {"code": "resalat", "fa": "بانک قرض الحسنه رسالت", "en": "Resalat Bank", "category": "qarz", "bins": ["504172"], "sheba_codes": ["070"], "keywords": ["بانک رسالت", "ام رسالت", "رسالت", "resalat"]},
    {"code": "iranvenezuela", "fa": "بانک ایران ونزوئلا", "en": "Iran-Venezuela Bank", "category": "joint", "bins": ["581874"], "sheba_codes": ["095"], "keywords": ["ایران ونزوئلا", "venezuela"]},
    {"code": "melal", "fa": "موسسه اعتباری ملل", "en": "Melal Credit Institution", "category": "credit", "bins": ["606256"], "sheba_codes": ["075"], "keywords": ["موسسه ملل", "اعتباری ملل", "ملل", "melal"]},
    {"code": "noor", "fa": "موسسه اعتباری نور", "en": "Noor Credit Institution", "category": "credit", "bins": ["507677"], "sheba_codes": ["080"], "keywords": ["موسسه نور", "اعتباری نور"]},
    {"code": "caspian", "fa": "موسسه اعتباری کاسپین", "en": "Caspian Credit Institution", "category": "credit", "bins": ["505809"], "sheba_codes": ["073"], "keywords": ["کاسپین", "caspian"]},
    {"code": "ap", "fa": "آسان پرداخت (آپ)", "en": "Asan Pardakht", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["آسان پرداخت", "اسان پرداخت", "اپلیکیشن آپ", "asan pardakht"]},
    {"code": "top", "fa": "تاپ", "en": "TOP", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["اپلیکیشن تاپ", "سوپراپلیکیشن تاپ", "تجارت الکترونیک پارسیان"]},
    {"code": "724", "fa": "۷۲۴", "en": "724", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["هفت بیست و چهار", "اپلیکیشن 724", "پرداخت الکترونیک سامان"]},
    {"code": "sekeh", "fa": "سکه", "en": "Sekeh", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["اپلیکیشن سکه", "به پرداخت ملت"]},
    {"code": "hamrahcard", "fa": "همراه کارت", "en": "Hamrah Card", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["همراه کارت", "hamrahcard"]},
    {"code": "digipay", "fa": "دیجی پی", "en": "DigiPay", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["دیجی پی", "digipay"]},
    {"code": "snapppay", "fa": "اسنپ پی", "en": "SnappPay", "category": "psp", "bins": [], "sheba_codes": [], "keywords": ["اسنپ پی", "snapppay"]},
    {"code": "shaparak", "fa": "شاپرک", "en": "Shaparak", "category": "gateway", "bins": [], "sheba_codes": [], "keywords": ["شاپرک", "زرین پال", "زیبال", "پی پینگ", "سداد", "shaparak", "zarinpal", "zibal"]},
]

_BY_CODE = {b["code"]: b for b in IRAN_BANKS}
_BY_BIN8 = {}
_BY_BIN6 = {}
_BY_SHEBA = {}

for _b in IRAN_BANKS:
    for _bn in _b["bins"]:
        if len(_bn) == 8:
            _BY_BIN8[_bn] = _b
        elif len(_bn) == 6:
            _BY_BIN6[_bn] = _b
    for _sc in _b["sheba_codes"]:
        _BY_SHEBA[_sc] = _b


def list_banks():
    return [
        {
            "code": b["code"],
            "fa": b["fa"],
            "en": b["en"],
            "category": b["category"],
            "bins": list(b["bins"]),
            "sheba_codes": list(b["sheba_codes"]),
        }
        for b in IRAN_BANKS
    ]


def get_bank(code):
    return _BY_CODE.get((code or "").strip().lower())


def validate_luhn(card_number):
    d = digits_only(card_number)
    if len(d) != 16:
        return False
    total = 0
    for idx, ch in enumerate(d):
        n = int(ch)
        if idx % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def identify_by_card(card_number):
    d = digits_only(card_number)
    if len(d) >= 8 and d[:8] in _BY_BIN8:
        return _BY_BIN8[d[:8]]
    if len(d) >= 6 and d[:6] in _BY_BIN6:
        return _BY_BIN6[d[:6]]
    return None


def normalize_sheba(sheba):
    s = normalize_text(sheba or "").upper()
    s = re.sub(r"[^A-Z0-9]", "", s)
    if len(s) == 24 and s.isdigit():
        s = "IR" + s
    return s


def validate_sheba(sheba):
    s = normalize_sheba(sheba)
    if not re.fullmatch(r"IR\d{24}", s):
        return False
    rearranged = s[4:] + "1827" + s[2:4]
    return int(rearranged) % 97 == 1


def identify_by_sheba(sheba):
    s = normalize_sheba(sheba)
    if len(s) < 7 or not s.startswith("IR"):
        return None
    return _BY_SHEBA.get(s[4:7])


def identify_by_text(text):
    t = normalize_text(text or "").lower()
    if not t:
        return None
    for b in IRAN_BANKS:
        for kw in b["keywords"]:
            if normalize_text(kw).lower() in t:
                return b
    return None


def resolve_bank_name(value):
    if not value:
        return None
    v = normalize_text(str(value)).lower()
    if v in _BY_CODE:
        return _BY_CODE[v]
    by_text = identify_by_text(v)
    if by_text:
        return by_text
    for b in IRAN_BANKS:
        if v == b["fa"].lower() or v == b["en"].lower():
            return b
    return None


def format_bank(b, source=None):
    if not b:
        return None
    out = {"code": b["code"], "fa": b["fa"], "en": b["en"], "category": b["category"]}
    if source:
        out["source"] = source
    return out
