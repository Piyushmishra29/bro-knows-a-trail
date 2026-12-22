"""Film look for print (#114). Numbers come from a k-means / grade analysis of the moodboard:
black point ~18, white ~222 (we keep a little more punch: 236), saturation ~0.35 of full, warmth R-B ~ +23,
grain ~9.5 (luma std in flat areas), warm brown-black shadows, cream highlights."""
import base64, io, os

import numpy as np
from PIL import Image, ImageFilter

SHADOW = np.array([36, 28, 26], np.float32)        # mean shadow tint of the references
HIGHLIGHT = np.array([242, 233, 208], np.float32)  # cream highlight, a touch brighter than the refs' 221/210/177
SAT = 0.9                                          # keep 82% of the photo's own saturation
GRAIN = 6.0                                         # luma noise, 0-255 scale, at ~300 dpi
PALETTE = {"paper": "#EFE6D2", "ink": "#241C1A", "mustard": "#F2A91E", "yellow": "#FAD644", "tomato": "#B3242B",
           "forest": "#3E4129", "slate": "#27708E", "cream": "#F4ECD8", "sand": "#DDD2B1"}

# Learned from the Pinterest moodboard (10 pins): lightness distribution (21 quantiles, Lab L) and colour balance.
# Each photo is matched to this, so it takes on the pins' tone and warmth. See learn_style in #114.
REF_L = np.array([0.0, 9.29, 14.52, 18.83, 22.18, 25.44, 28.87, 32.07, 35.41, 39.52, 44.35, 49.51, 54.66, 59.3, 62.25, 66.03, 70.78, 76.36, 82.96, 90.1, 100.0], np.float32)
REF_A = (-0.3, 10.04)
REF_B = (10.1, 17.18)
MATCH_TONE, MATCH_COLOUR = 0.6, 0.5
_M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
_W = np.array([0.95047, 1.0, 1.08883], np.float32)


def rgb2lab(c):
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ _M.T / _W
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * _W
    c = xyz @ np.linalg.inv(_M).T
    c = np.clip(c, 0, 1)
    return np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, 12.92 * c)


def match_style(a):
    """Map a photo's tones onto the pins' lightness curve and its colour balance onto theirs."""
    lab = rgb2lab(a)
    L = lab[..., 0]
    q = np.linspace(0, 1, len(REF_L))
    src = np.quantile(L[::4, ::4], q)
    tgt = REF_L.copy(); tgt[0], tgt[-1] = 7.0, 94.0            # lifted blacks, cream whites (the pins' film fade)
    g = np.arange(101, dtype=np.float32); cv = np.interp(g, src, tgt)
    for i in range(100, 60, -1):                               # a blown-out sky must not tear away from the tones beside it
        if cv[i] - cv[i - 1] > 2.5:
            cv[:i] *= (cv[i] - 2.5) / max(cv[i - 1], 1)
    Lm = np.interp(L, g, cv)
    lab[..., 0] = L + (Lm - L) * MATCH_TONE
    for i, (m, sd) in ((1, REF_A), (2, REF_B)):
        ch = lab[..., i]; cm, cs = float(ch.mean()), float(ch.std()) or 1.0
        lab[..., i] = ch + (((ch - cm) * min(sd / cs, 1.7) + m) - ch) * MATCH_COLOUR
    return lab2rgb(lab).astype(np.float32)


def grade(im, grain=GRAIN, vignette=0.16, seed=7, fade_top=0.0, fade_bottom=0.0):
    a = np.asarray(im.convert("RGB"), np.float32) / 255.0
    a = match_style(a)                                   # tone + colour learned from the pins
    luma = (a @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    a = luma + (a - luma) * SAT
    a = SHADOW / 255 + a * (HIGHLIGHT - SHADOW) / 255      # tinted black, cream white
    h, w = a.shape[:2]
    if vignette:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414
        a *= (1 - vignette * np.clip(r, 0, 1) ** 2.2)[..., None]
    if fade_top or fade_bottom:                       # dark fades baked in (CSS gradients band in WeasyPrint)
        y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        k = fade_top * np.clip(1 - y / 0.42, 0, 1) ** 1.6 + fade_bottom * np.clip((y - 0.45) / 0.55, 0, 1) ** 1.4
        a = a * (1 - k) + (SHADOW / 255) * k
    if grain:
        rng = np.random.default_rng(seed)
        n = rng.normal(0, grain / 255.0, (h, w)).astype(np.float32)
        n = np.asarray(Image.fromarray(((n + .5) * 255).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255 - .5
        a += n[..., None] * 1.6
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGB")


def to_uri(im, q=88):
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


_paper = {}


def paper_uri(cache_dir, tint=(239, 230, 210)):
    """A tileable paper texture: soft mottling + fine fibres + grain. Built once and cached on disk."""
    key = "%d-%d-%d" % tint
    if key in _paper:
        return _paper[key]
    p = os.path.join(cache_dir, f"paper-{key}.jpg")
    if not os.path.exists(p):
        rng = np.random.default_rng(3); n = 900
        mott = np.asarray(Image.fromarray((rng.random((n // 18, n // 18)) * 255).astype(np.uint8)).resize((n, n), Image.Resampling.BICUBIC), np.float32) / 255 - .5
        fib = np.asarray(Image.fromarray((rng.random((n, n)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5)), np.float32) / 255 - .5
        grain = rng.normal(0, 1, (n, n)).astype(np.float32)
        v = mott * 10 + fib * 9 + grain * 3.5
        img = np.clip(np.array(tint, np.float32)[None, None] + v[..., None] * np.array([1, .97, .9]), 0, 255).astype(np.uint8)
        os.makedirs(cache_dir, exist_ok=True)
        Image.fromarray(img, "RGB").save(p, "JPEG", quality=80)
    with open(p, "rb") as f:
        _paper[key] = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    return _paper[key]
