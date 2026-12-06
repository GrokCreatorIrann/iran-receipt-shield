import threading

import cv2
import numpy as np
import pytesseract

from . import config

_sem = threading.BoundedSemaphore(config.OCR_WORKERS)
_lang = None


def _pick_lang():
    global _lang
    if _lang:
        return _lang
    if config.OCR_LANG:
        _lang = config.OCR_LANG
        return _lang
    have = set(pytesseract.get_languages())
    if "fas" in have:
        _lang = "fas+eng"
    elif "ara" in have:
        _lang = "ara+eng"
    else:
        _lang = "eng"
    return _lang


def available():
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _prep(png, variant):
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    if float(np.mean(img)) < 95.0:
        img = cv2.bitwise_not(img)
    h = img.shape[0]
    if h < 1200:
        scale = min(1500 / h, 3.0)
    elif h > 2400:
        scale = 2400 / h
    else:
        scale = 1.0
    if scale != 1.0:
        interp = cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=interp)
    if variant == 0:
        return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(img)
    if variant == 1:
        blurred = cv2.GaussianBlur(img, (3, 3), 0)
        return cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
        )
    _, otsu = cv2.threshold(cv2.GaussianBlur(img, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return otsu


def _run(img):
    with _sem:
        d = pytesseract.image_to_data(
            img,
            lang=_pick_lang(),
            config=config.OCR_CONFIG,
            output_type=pytesseract.Output.DICT,
            timeout=60,
        )
    lines, order, confs = {}, [], []
    for i, word in enumerate(d["text"]):
        word = word.strip()
        if not word:
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append(word)
        c = float(d["conf"][i])
        if c >= 0:
            confs.append(c)
    return [" ".join(lines[k]) for k in order], (sum(confs) / len(confs) if confs else 0.0)


def read(png):
    best = None
    for variant in (0, 1, 2):
        res = _run(_prep(png, variant))
        if best is None or res[1] > best[1]:
            best = res
        if best[1] >= config.OCR_MIN_CONF:
            break
    return {"lines": best[0], "conf": best[1]}
