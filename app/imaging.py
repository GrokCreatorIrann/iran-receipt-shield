import hashlib
import io
import re

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageOps

from . import config
from .util import ApiError

Image.MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
EDITORS = re.compile(
    r"photoshop|gimp|canva|picsart|snapseed|lightroom|pixlr|facetune|paint\.net"
    r"|photopea|inshot|polish|remini|corel|illustrator|affinity|procreate|ibispaint|pixellab",
    re.I,
)


def phash(gray):
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].flatten()
    bits = low > np.median(low[1:])
    value = 0
    for b in bits:
        value = (value << 1) | int(b)
    return f"{value:016x}"


def dhash(gray):
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    diff = small[:, 1:] > small[:, :-1]
    value = 0
    for b in diff.flatten():
        value = (value << 1) | int(b)
    return f"{value:016x}"


def hamming(a, b):
    if not a or not b:
        return 64
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _ela_score(img, fmt):
    if fmt != "JPEG":
        return 0.0
    try:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90)
        buf.seek(0)
        resaved = Image.open(buf).convert("RGB")
        diff = np.asarray(ImageChops.difference(img, resaved), dtype=np.float32)
        p99 = float(np.percentile(diff, 99.5))
        mean = float(np.mean(diff))
        return round(max(0.0, p99 - mean), 2)
    except Exception:
        return 0.0


def _sharpness(gray):
    try:
        return round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
    except Exception:
        return 0.0


def inspect(data):
    if not data:
        raise ApiError(400, "empty_image", "image is empty")
    if len(data) > config.MAX_IMAGE_BYTES:
        raise ApiError(413, "image_too_large", "image exceeds maximum allowed size")
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.verify()
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise ApiError(400, "invalid_image", "file is not a valid image")
    if fmt not in ALLOWED_FORMATS:
        raise ApiError(415, "unsupported_image_type", "only jpg, png and webp are accepted")
    w, h = img.size
    if min(w, h) < 300:
        raise ApiError(400, "image_too_small", "image is too small to read")

    meta = [v for v in img.info.values() if isinstance(v, str)]
    try:
        exif = img.getexif()
        for tag in (305, 271, 272, 315):
            val = exif.get(tag)
            if val:
                meta.append(str(val))
    except Exception:
        pass
    edited = bool(EDITORS.search(" ".join(meta)))

    img = ImageOps.exif_transpose(img).convert("RGB")
    ela = _ela_score(img, fmt)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    gray = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "phash": phash(gray),
        "dhash": dhash(gray),
        "png": buf.getvalue(),
        "edited": edited,
        "ela_score": ela,
        "sharpness": _sharpness(gray),
        "format": fmt,
        "size": (w, h),
    }
