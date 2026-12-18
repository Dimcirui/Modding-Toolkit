"""The part of Pillow's ``Image`` the vendored lilToon converter uses, in numpy.

Blender ships no Pillow, and the converter (``core/liltoon/vendor/``) is kept
byte-identical to its upstream in REE-lilToon, which imports ``from PIL import
Image``.  Upstream falls back to ``Image = None`` without Pillow; the host
assigns this module's ``Image`` to the vendored modules instead
(``core.liltoon.vendor.install_image``).

Only what the converter calls exists: ``open``, ``new``, ``fromarray``,
``convert("RGB" | "RGBA" | "L")``, ``resize(size, BILINEAR | BICUBIC |
LANCZOS)``, ``size``, ``mode``, ``save`` (PNG) and ``numpy.asarray(img)``.
The arithmetic follows Pillow's C code (Convert.c, Resample.c) so the
converter's output matches what it writes under real Pillow;
``tests/test_liltoon_pil_shim.py`` compares the two.

Reading a file is the host's business: ``set_loader(fn)`` with
``fn(path) -> (uint8 array HxWx{1,3,4}, mode)``.  ``bpy_loader`` is the one
Blender uses; the default raises, so a missing loader cannot pass silently.
"""

import math
import os
import struct
import zlib

import numpy as np

NEAREST, LANCZOS, BILINEAR, BICUBIC = 0, 1, 2, 3   # Pillow's numbering

_CHANNELS = {"L": 1, "RGB": 3, "RGBA": 4}


def _no_loader(path):
    raise RuntimeError("pil_shim: no image loader set (set_loader)")


_loader = _no_loader


def set_loader(fn):
    global _loader
    _loader = fn


# ── conversions (Convert.c) ─────────────────────────────────────────────────

def _to_l(rgb):
    # L24: R*19595 + G*38470 + B*7471, rounded (ITU-R 601-2 luma)
    r, g, b = (rgb[..., i].astype(np.uint32) for i in range(3))
    return ((r * 19595 + g * 38470 + b * 7471 + 0x8000) >> 16).astype(np.uint8)


def _premultiply(a):
    """RGBA -> RGBa (rgba2rgbA): colour x alpha / 255 with Pillow's MULDIV255."""
    out = a.copy()
    alpha = a[..., 3].astype(np.uint32)
    for c in range(3):
        t = a[..., c].astype(np.uint32) * alpha + 128
        out[..., c] = ((t >> 8) + t) >> 8
    return out


def _unpremultiply(a):
    """RGBa -> RGBA (rgbA2rgba): colour x 255 / alpha, clipped. Alpha 0 and 255 keep the
    colour as it is (after a filter with negative lobes, alpha 0 can carry colour)."""
    out = a.copy()
    alpha = a[..., 3].astype(np.uint32)
    mid = (alpha != 0) & (alpha != 255)
    for c in range(3):
        ch = a[..., c].astype(np.uint32)
        v = np.where(mid, (ch * 255) // np.where(mid, alpha, 1), ch)
        out[..., c] = np.minimum(v, 255)
    return out


# ── resampling (Resample.c) ─────────────────────────────────────────────────

def _bilinear(x):
    x = np.abs(x)
    return np.where(x < 1.0, 1.0 - x, 0.0)


def _bicubic(x, a=-0.5):
    x = np.abs(x)
    return np.where(x < 1.0, ((a + 2.0) * x - (a + 3.0)) * x * x + 1,
                    np.where(x < 2.0, (((x - 5) * x + 8) * x - 4) * a, 0.0))


def _sinc(x):
    x = np.asarray(x, np.float64)
    out = np.ones_like(x)
    nz = x != 0.0
    px = np.pi * x[nz]
    out[nz] = np.sin(px) / px
    return out


def _lanczos(x):
    return np.where((x > -3.0) & (x < 3.0), _sinc(x) * _sinc(x / 3.0), 0.0)


_FILTERS = {BILINEAR: (_bilinear, 1.0), BICUBIC: (_bicubic, 2.0), LANCZOS: (_lanczos, 3.0)}
_PRECISION_BITS = 32 - 8 - 2


def _coeffs(in_size, out_size, resample):
    """Per output pixel: first input index and fixed-point weights (precompute_coeffs +
    normalize_coeffs_8bpc)."""
    fn, support = _FILTERS[resample]
    scale = in_size / out_size
    filterscale = max(scale, 1.0)
    support *= filterscale
    ksize = int(math.ceil(support)) * 2 + 1
    starts = np.zeros(out_size, np.int64)
    weights = np.zeros((out_size, ksize), np.int64)
    ss = 1.0 / filterscale
    for xx in range(out_size):
        center = (xx + 0.5) * scale
        xmin = max(int(center - support + 0.5), 0)
        xmax = min(int(center + support + 0.5), in_size) - xmin
        w = fn((np.arange(xmax) + xmin - center + 0.5) * ss).astype(np.float64)
        total = w.sum()
        if total != 0.0:
            w = w / total
        k = np.where(w < 0, (-0.5 + w * (1 << _PRECISION_BITS)).astype(np.int64),
                     (0.5 + w * (1 << _PRECISION_BITS)).astype(np.int64))
        starts[xx] = xmin
        weights[xx, :xmax] = k
    return starts, weights


def _resample_axis(arr, out_size, resample, axis):
    """uint8 HxWxC resampled along *axis* (1 = horizontal, 0 = vertical)."""
    a = np.moveaxis(arr, axis, 0)               # resampled axis first
    in_size = a.shape[0]
    starts, weights = _coeffs(in_size, out_size, resample)
    ksize = weights.shape[1]
    idx = np.minimum(starts[:, None] + np.arange(ksize)[None, :], in_size - 1)
    out = np.empty((out_size,) + a.shape[1:], np.uint8)
    rest = int(np.prod(a.shape[1:])) or 1
    step = max(1, (1 << 24) // max(1, rest * ksize))   # bound the int64 temporaries
    for s in range(0, out_size, step):
        e = min(out_size, s + step)
        acc = np.full((e - s,) + a.shape[1:], 1 << (_PRECISION_BITS - 1), np.int64)
        for k in range(ksize):
            w = weights[s:e, k].reshape((e - s,) + (1,) * (a.ndim - 1))
            acc += a[idx[s:e, k]].astype(np.int64) * w
        out[s:e] = np.clip(acc >> _PRECISION_BITS, 0, 255)
    return np.moveaxis(out, 0, axis)


def _resize(arr, size, resample):
    w, h = size
    if resample not in _FILTERS:
        raise ValueError("pil_shim: unsupported resample %r" % (resample,))
    a = arr if arr.ndim == 3 else arr[..., None]
    if a.shape[1] != w:
        a = _resample_axis(a, w, resample, 1)
    if a.shape[0] != h:
        a = _resample_axis(a, h, resample, 0)
    return a if arr.ndim == 3 else a[..., 0]


# ── PNG out ─────────────────────────────────────────────────────────────────

def _png_bytes(arr, mode):
    h, w = arr.shape[:2]
    color_type = {"L": 0, "RGB": 2, "RGBA": 6}[mode]
    rows = np.ascontiguousarray(arr).reshape(h, -1)
    raw = np.empty((h, rows.shape[1] + 1), np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = rows

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw.tobytes(), 6))
            + chunk(b"IEND", b""))


# ── the Image object ────────────────────────────────────────────────────────

class _Image:
    def __init__(self, arr, mode):
        if mode not in _CHANNELS:
            raise ValueError("pil_shim: unsupported mode %r" % (mode,))
        if arr.dtype != np.uint8:
            raise TypeError("pil_shim: uint8 only")
        self._a = arr
        self.mode = mode

    @property
    def size(self):
        return (self._a.shape[1], self._a.shape[0])

    @property
    def width(self):
        return self._a.shape[1]

    @property
    def height(self):
        return self._a.shape[0]

    def __array__(self, dtype=None, copy=None):
        a = self._a
        return a.astype(dtype) if dtype is not None else a

    def copy(self):
        return _Image(self._a.copy(), self.mode)

    def convert(self, mode):
        if mode == self.mode:
            return self.copy()
        a, src = self._a, self.mode
        if mode == "L":
            return _Image(a.copy() if src == "L" else _to_l(a), "L")
        if src == "L":
            rgb = np.repeat(a[..., None], 3, axis=2)
        else:
            rgb = a[..., :3]
        if mode == "RGB":
            return _Image(np.ascontiguousarray(rgb), "RGB")
        alpha = a[..., 3:4] if src == "RGBA" else np.full(a.shape[:2] + (1,), 255, np.uint8)
        return _Image(np.concatenate([rgb, alpha], axis=2), "RGBA")

    def resize(self, size, resample=BICUBIC):
        size = (int(size[0]), int(size[1]))
        if size == self.size:
            return self.copy()
        if resample == NEAREST:
            ys = (np.arange(size[1]) * self._a.shape[0] // size[1])
            xs = (np.arange(size[0]) * self._a.shape[1] // size[0])
            return _Image(self._a[ys][:, xs].copy(), self.mode)
        if self.mode == "RGBA":
            # Pillow resizes RGBA premultiplied (RGBa) and converts back
            return _Image(_unpremultiply(_resize(_premultiply(self._a), size, resample)), "RGBA")
        return _Image(_resize(self._a, size, resample), self.mode)

    def save(self, path, format=None):
        ext = os.path.splitext(str(path))[1].lower()
        if (format or ext.lstrip(".")).lower() != "png":
            raise ValueError("pil_shim: PNG output only, got %s" % path)
        with open(path, "wb") as f:
            f.write(_png_bytes(self._a, self.mode))


class _ImageModule:
    """Stands in for ``PIL.Image``."""
    NEAREST, LANCZOS, BILINEAR, BICUBIC = NEAREST, LANCZOS, BILINEAR, BICUBIC
    Image = _Image

    @staticmethod
    def open(path):
        arr, mode = _loader(str(path))
        if mode == "L" and arr.ndim == 3:
            arr = arr[..., 0]
        return _Image(np.ascontiguousarray(arr), mode)

    @staticmethod
    def new(mode, size, color=0):
        n = _CHANNELS[mode]
        col = (color,) * n if isinstance(color, int) else tuple(color)
        arr = np.empty((size[1], size[0], n), np.uint8)
        arr[...] = np.array(col[:n], np.uint8)
        return _Image(arr[..., 0] if mode == "L" else arr, mode)

    @staticmethod
    def fromarray(arr):
        arr = np.asarray(arr)
        if arr.dtype != np.uint8:
            raise TypeError("pil_shim.fromarray: uint8 only (got %s)" % arr.dtype)
        if arr.ndim == 2:
            return _Image(arr.copy(), "L")
        mode = {3: "RGB", 4: "RGBA"}.get(arr.shape[2])
        if mode is None:
            raise ValueError("pil_shim.fromarray: shape %r" % (arr.shape,))
        return _Image(arr.copy(), mode)


Image = _ImageModule()


# ── Blender loader ──────────────────────────────────────────────────────────

def bpy_loader(path):
    """Read *path* through Blender: (uint8 HxWx4 array, mode).

    The image is marked as data (Non-Color) before its pixels are read, so a
    16-bit or float file is not moved to scene linear; byte images read back
    their stored values either way.  The datablock is removed afterwards."""
    import bpy
    img = bpy.data.images.load(path, check_existing=False)
    try:
        img.colorspace_settings.is_data = True
        w, h = img.size
        if w == 0 or h == 0:
            raise OSError("cannot read image: %s" % path)
        buf = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(buf)
        arr = np.clip(np.round(buf.reshape(h, w, 4)[::-1] * 255.0), 0, 255).astype(np.uint8)
        mode = "RGBA" if img.channels == 4 else "RGB"
        if mode == "RGB":
            arr = np.ascontiguousarray(arr[..., :3])
        return arr, mode
    finally:
        bpy.data.images.remove(img)
