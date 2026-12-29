"""lilToon material -> maps and parameters of MHWI's dual MatCap materials (no bpy).

Target: Anforthy's ``PL_Mt_ClothDual`` / ``SkinDual`` / ``HairDual`` (MHWI-MatCap,
GPL-3.0-or-later), whose vector layout, UV frame and colours this follows: ``_Color``
and ``_MatCapColor`` go into the parameters as the .mat stores them, without Unity's
sRGB-to-linear step, and their maps stay untinted.

Images are uint8, top row first.
"""

import re

import numpy as np

KINDS = ("Cloth", "Skin", "Hair")
IDENTITY = (1.0, 1.0, 0.0, 0.0)
MAX_SIDE = 4096
CONST_SIDE = 8

#: surfaceCoef[0], alphaCoef[0], alphaCoef[2]
SOLID_CODES = (0, 128, 4)          # also binary alpha: the map is already thresholded
BLEND_CODES = (11, 0, 5)

_HAIR = re.compile(r"(?<!c)hair|bangs|ahoge|ponytail|twin.?tail|fringe|maegami|髪|头发|頭髮|前发|侧发|后发|发束|马尾|刘海|瀏海|发$", re.I)
_HAIR_ACC = re.compile(r"hair[ ._-]?(?:pin|clip|band|tie|acc|ring|bow|ribbon|ornament|deco)|髪(?:飾|留)|发(?:饰|夹|卡|带|绳|簪)|髮(?:飾|夾|帶)", re.I)
_SKIN = re.compile(r"(?<![a-z])(body|face|skin|head|eyes?|mouth|teeth|tongue|brows?|lash(es)?)(?![a-z])"
                   r"|素体|肌|顔|脸|眼|瞳", re.I)

#: lilToon features with no counterpart here: switch -> name shown to the user
_UNSUPPORTED = (("_UseRim", "Rim"), ("_UseBacklight", "Backlight"), ("_UseGlitter", "Glitter"),
                ("_UseShadow", "Shadow colours"), ("_UseAnisotropy", "Anisotropy"))


def mesh_role(obj):
    """Use the source model as a hint for isolated hair prefabs with generic node names."""
    path, _, node = obj.get("mtk_unity_mesh", "").partition("|")
    node = node or obj.name
    asset = path.replace("\\", "/").rsplit("/", 1)[-1]
    if _HAIR.search(asset) and not _HAIR_ACC.search(asset):
        if re.search(r"(^|[_. -])(pin|acc|clip|hat|bow|deco|ribbon|band|tie|ornament)([_. -]|$)", node, re.I):
            return "Hairpin " + node
        if not _SKIN.search(node):
            return "Hair " + node
    return node


def guess_kind(name, owners=()):
    """A generic material such as 'White' may only be used by hair meshes."""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name)
    if _HAIR_ACC.search(words):
        return "Cloth"
    if _HAIR.search(words):
        return "Hair"
    if _SKIN.search(words):
        return "Skin"
    if owners and all(_HAIR.search(o) and not _HAIR_ACC.search(o) for o in owners):
        return "Hair"
    return "Cloth"


# ── colour ──────────────────────────────────────────────────────────────────

def _lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def linear_color(c):
    """Unity's GammaToLinearSpace on a colour property (above 1: a plain 2.2 power)."""
    return [float(_lin(v)) if v <= 1 else float(v ** 2.2) for v in c]


_TO_LIN = _lin(np.arange(256) / 255.0).astype(np.float32)
_x = np.arange(65536) / 65535.0
_TO_SRGB = np.round(255 * np.where(_x <= 0.0031308, _x * 12.92, 1.055 * _x ** (1 / 2.4) - 0.055)).astype(np.uint8)
del _x


def _srgb8(lin):
    return _TO_SRGB[(np.clip(lin, 0, 1) * 65535 + 0.5).astype(np.uint16)]


def _u8(v):
    return (np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)


def meta_flag(path, key, default):
    try:
        with open(str(path) + ".meta", encoding="utf-8-sig", errors="ignore") as f:
            m = re.search(r"(?m)^\s*" + key + r":\s*(-?\d+)", f.read(131072))
    except OSError:
        return default
    return bool(int(m[1])) if m else default


def tone(lin, hsvg):
    """lilToneCorrection."""
    h, s, v, g = hsvg
    c = np.abs(lin) ** g
    top, low = c.max(-1), c.min(-1)
    d = top - low
    safe = np.where(d > 1e-10, d, 1)
    r, gr, b = c[..., 0], c[..., 1], c[..., 2]
    hue = np.where(top == r, ((gr - b) / safe) % 6, np.where(top == gr, (b - r) / safe + 2, (r - gr) / safe + 4)) / 6
    hue = np.where(d > 1e-10, hue, 0) + h
    sat = np.clip(d / (top + 1e-10) * s, 0, 1)
    val = np.clip(top * v, 0, 1)
    k = np.stack([np.clip(np.abs((hue + o) % 1 * 6 - 3) - 1, 0, 1) for o in (0, 2 / 3, 1 / 3)], -1)
    return (val[..., None] * (1 - sat[..., None] + sat[..., None] * k)).astype(np.float32)


def _blend(dst, src, a, mode):
    """lilBlendColor: normal, add, screen, multiply."""
    a = a[..., None]
    out = (src, dst + src, dst + src - dst * src, dst * src)[mode]
    return dst + (out - dst) * a


# ── sampling ────────────────────────────────────────────────────────────────

def pow2(n):
    n = min(max(int(n), CONST_SIDE), MAX_SIDE)
    low = 1 << (n.bit_length() - 1)
    return low * 2 if 2 * n >= 3 * low and low < MAX_SIDE else low


def _axis(n, size, scale, offset, flip):
    """Source texel positions for *size* output texels along one axis, repeat wrap."""
    t = (np.arange(size) + 0.5) / size
    t = 1 - (((1 - t) * scale + offset) % 1) if flip else (t * scale + offset) % 1
    p = t * n - 0.5
    i = np.floor(p).astype(np.int64)
    return i % n, (i + 1) % n, (p - i).astype(np.float32)


def _halve(a):
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:h, :w]
    return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4


def sample(a, size, st=IDENTITY):
    """Float image *a* over UV 0-1 at *size* (width, height), Unity tiling/offset applied."""
    w, h = size
    if a.shape[:2] == (h, w) and tuple(st) == IDENTITY:
        return a
    while a.shape[0] >= 2 * h / max(abs(st[1]), 1) and a.shape[1] >= 2 * w / max(abs(st[0]), 1) \
            and min(a.shape[:2]) > 1:
        a = _halve(a)
    y0, y1, fy = _axis(a.shape[0], h, st[1], st[3], True)
    x0, x1, fx = _axis(a.shape[1], w, st[0], st[2], False)
    fy = fy.reshape((-1,) + (1,) * (a.ndim - 1))
    fx = fx.reshape((1, -1) + (1,) * (a.ndim - 2))
    rows = a[y0] * (1 - fy) + a[y1] * fy
    return rows[:, x0] * (1 - fx) + rows[:, x1] * fx


# ── one material ────────────────────────────────────────────────────────────

class Converted:
    def __init__(self):
        self.maps = {}         # slot -> (uint8 HxWx4, is sRGB)
        self.vectors = [[0.0, 1.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [1.0] * 4, [1.0] * 4] \
            + [[1.0, 1.0, 0.0, 0.0] for _ in range(4)]
        self.base_factor = [1.0, 1.0, 1.0]
        self.emission = 0.0    # factor of the emissive map, 0 = none
        self.reflection = False
        self.detail_uv = None  # offset, scale
        self.codes = SOLID_CODES
        self.lacking = []      # lilToon features left out


class _Reader:
    def __init__(self, mat, load):
        self.f, self.c, self.t = mat["floats"], mat["colors"], mat["textures"]
        self.load = load

    def num(self, key, default=0.0):
        return float(self.f.get(key, default))

    def color(self, key, default=(1, 1, 1, 1)):
        c = [float(v) for v in self.c.get(key, default)]
        return c if len(c) == 4 else list(default)

    def asset(self, key):
        return (self.t.get(key) or {}).get("asset")

    def st(self, key):
        e = self.t.get(key) or {}
        return tuple(float(v) for v in (*e.get("scale", (1, 1)), *e.get("offset", (0, 0))))

    def masked_st(self, key):
        """ST of a map lilToon samples with the main texture's UV."""
        a, b = self.st("_MainTex"), self.st(key)
        return (a[0] * b[0], a[1] * b[1], a[2] * b[0] + b[2], a[3] * b[1] + b[3])

    def raw(self, key):
        a = self.load(self.asset(key))
        if a.ndim == 2:
            a = np.repeat(a[..., None], 3, 2)
        if a.shape[2] == 3:
            a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
        return a

    def rgba(self, key, srgb=True):
        """Linear RGB and alpha, as the shader reads them."""
        a = self.raw(key)
        if meta_flag(self.asset(key), "sRGBTexture", srgb):
            return np.dstack([_TO_LIN[a[..., :3]], a[..., 3:].astype(np.float32) / 255])
        return a.astype(np.float32) / 255

    def red(self, key, size, st=None):
        return sample(self.rgba(key)[..., 0], size, self.masked_st(key) if st is None else st)


def _side(a):
    return pow2(a.shape[1]), pow2(a.shape[0])


def _const(rgba):
    return np.full((CONST_SIDE, CONST_SIDE, 4), rgba, np.uint8)


def _layer(r, n, lin, size, out):
    """Main 2nd / 3rd over the base colour, when it is a plain UV0 layer."""
    pre = f"_Main{n}Tex"
    if r.num(f"_UseMain{n}Tex") <= 0.5:
        return lin
    odd = [pre + k for k in ("Angle", "_UVMode", "IsDecal", "IsMSDF", "IsLeftOnly", "IsRightOnly", "ShouldCopy",
                             "ShouldFlipMirror", "ShouldFlipCopy", "AlphaMode")]
    odd += [f"_Main{n}DissolveParams"] if r.color(f"_Main{n}DissolveParams", (0, 0, 0, 0))[0] else []
    if any(abs(r.num(k)) > 1e-6 for k in odd if k in r.f) or any(r.color(pre + "_ScrollRotate", (0, 0, 0, 0))) \
            or odd[-1].endswith("DissolveParams") or not 0 <= r.num(pre + "BlendMode") <= 3:
        out.lacking.append(f"Main {n}")
        return lin
    tint = r.color(f"_Color{n}")
    rgb, a = np.ones_like(lin), np.ones(lin.shape[:2], np.float32)
    if r.asset(pre):
        # layers use UV0 with their own tiling, not the main texture's
        src = sample(r.rgba(pre), size, r.st(pre))
        rgb, a = src[..., :3], src[..., 3]
    if r.asset(f"_Main{n}BlendMask"):
        a = a * r.red(f"_Main{n}BlendMask", size)
    rgb = rgb * np.array(linear_color(tint[:3]), np.float32)
    return _blend(lin, rgb, a * tint[3], int(r.num(pre + "BlendMode")))


def _base(r, shader, queue, kind, out):
    raw = r.raw("_MainTex") if r.asset("_MainTex") else None
    keys = [k for k in ("_Main2ndTex", "_Main3rdTex") if r.num("_Use" + k[1:]) > 0.5 and r.asset(k)]
    # Custom queues order draws. They must not override a shader's surface type.
    multi = "lilToonMulti" in shader
    mode = r.num("_TransparentMode") if multi else 0
    cutout = "Cutout" in shader or mode == 1
    transparent = not cutout and (mode == 2 or any(t in shader for t in (
        "Transparent", "Refraction", "Fur", "Gem", "Overlay")))
    mask_on = (transparent or cutout) and r.num("_AlphaMaskMode") in (1, 2, 3, 4)
    if raw is not None:
        size = _side(raw)
    else:
        extra = keys[:1] or (["_AlphaMask"] if mask_on and r.asset("_AlphaMask") else [])
        size = _side(r.raw(extra[0])) if extra else (CONST_SIDE, CONST_SIDE)
    st, tint = r.st("_MainTex"), r.color("_Color")
    hsvg = r.color("_MainTexHSVG", (0, 1, 1, 1))
    if raw is not None:
        px = sample(r.rgba("_MainTex"), size, st)
    else:
        px = np.ones((size[1], size[0], 4), np.float32)
    lin, alpha = px[..., :3], px[..., 3]
    if hsvg != [0, 1, 1, 1]:
        fixed = tone(lin, hsvg)
        if r.asset("_MainColorAdjustMask"):
            w = r.red("_MainColorAdjustMask", size)[..., None]
            fixed = lin + (fixed - lin) * w
        lin = fixed
    if r.num("_MainGradationStrength") > 0 and r.asset("_MainGradationTex"):
        out.lacking.append("Gradation map")
    if any(r.num(f"_UseMain{n}Tex") > 0.5 for n in ("2nd", "3rd")):
        # the layers go over the tinted colour: the tint has to be in the map
        lin = lin * np.array(tint[:3], np.float32)
        for n in ("2nd", "3rd"):
            lin = _layer(r, n, lin, size, out)
        peak = float(lin.max())
        if peak > 1:
            lin, out.base_factor = lin / peak, [peak] * 3
    else:
        out.base_factor = tint[:3]

    alpha = alpha * tint[3]
    if mask_on:
        m = r.red("_AlphaMask", size) if r.asset("_AlphaMask") else 1.0
        m = np.clip(m * r.num("_AlphaMaskScale", 1) + r.num("_AlphaMaskValue"), 0, 1)
        mode = int(r.num("_AlphaMaskMode"))
        alpha = (m * np.ones_like(alpha), alpha * m, alpha + m, alpha - m)[mode - 1]
    a8 = np.full(alpha.shape, 255, np.uint8)
    # blended hair sorts wrongly against itself in game, and clipping it leaves holes: opaque
    if cutout or (transparent and kind != "Hair"):
        cutoff = r.num("_Cutoff", 0.5)
        if transparent:
            a8 = _u8(np.where(alpha < cutoff, 0, alpha))
            if ((a8 > 0) & (a8 < 255)).any():
                out.codes = BLEND_CODES
        else:
            a8 = np.where(alpha > cutoff, 255, 0).astype(np.uint8)
    out.maps["AlbedoMap"] = np.dstack([_srgb8(lin), a8]), True


def _normal(r, tex, scale_key, st, size=None, weight=None):
    a = sample(r.raw(tex).astype(np.float32) / 127.5 - 1, size or _side(r.raw(tex)), st)
    x, y = a[..., 0], a[..., 1]
    if meta_flag(r.asset(tex), "flipGreenChannel", False):
        y = -y
    k = r.num(scale_key, 1)
    if k != 1 or weight is not None:
        z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
        k = k if weight is None else k * weight
        x, y = x * k, y * k
        length = np.maximum(np.sqrt(x * x + y * y + z * z), 1e-6)
        x, y = x / length, y / length
    # B is MHWI's EFX emissive mask, not the normal's z
    out = np.zeros(x.shape + (4,), np.uint8)
    out[..., 0], out[..., 1], out[..., 3] = _u8(x / 2 + 0.5), _u8(y / 2 + 0.5), 255
    return out, False


def _surface(r, out):
    out.reflection = r.num("_UseReflection") > 0.5
    smooth, metal = r.num("_Smoothness", 1), r.num("_Metallic")
    keys = [k for k in ("_SmoothnessTex", "_MetallicGlossMap") if r.asset(k)] if out.reflection else []
    if not out.reflection:
        out.maps["RMTMap"] = _const((255, 0, 0, 255)), False
        return
    sides = [_side(r.raw(k)) for k in keys] or [(CONST_SIDE, CONST_SIDE)]
    size = max(s[0] for s in sides), max(s[1] for s in sides)
    rmt = np.zeros((size[1], size[0], 4), np.uint8)
    rmt[..., 0] = _u8(1 - smooth * (r.red("_SmoothnessTex", size) if "_SmoothnessTex" in keys else 1.0))
    rmt[..., 1] = _u8(metal * (r.red("_MetallicGlossMap", size) if "_MetallicGlossMap" in keys else 1.0))
    rmt[..., 3] = 255
    out.maps["RMTMap"] = rmt, False


def _emission(r, out):
    on = [n for n in ("", "2nd") if r.num("_UseEmission" + n) > 0.5]
    keys = [f"_Emission{n}{k}" for n in on for k in ("Map", "BlendMask") if r.asset(f"_Emission{n}{k}")]
    if not on:
        return
    sides = [_side(r.raw(k)) for k in keys] or [(CONST_SIDE, CONST_SIDE)]
    size = max(s[0] for s in sides), max(s[1] for s in sides)
    total = np.zeros((size[1], size[0], 3), np.float32)
    for n in on:
        pre = "_Emission" + n
        color = r.color(pre + "Color")
        layer = np.full(total.shape, color[3] * r.num(pre + "Blend", 1), np.float32)
        if pre + "Map" in keys:
            m = sample(r.rgba(pre + "Map"), size, r.st(pre + "Map"))
            layer *= m[..., :3] * m[..., 3:]
        if pre + "BlendMask" in keys:
            m = sample(r.rgba(pre + "BlendMask"), size, r.masked_st(pre + "BlendMask"))
            layer *= m[..., :3] * m[..., 3:]
        total += layer * np.array(color[:3], np.float32)
        if r.num(pre + "MainStrength") or any(r.color(pre + "Map_ScrollRotate", (0, 0, 0, 0))) \
                or r.color(pre + "Blink", (0, 0, 0, 0))[0]:
            out.lacking.append("Emission animation / base colour mix")
    peak = float(total.max())
    if peak > 1e-4:
        out.emission = peak
        out.maps["EmissiveMap"] = np.dstack([_srgb8(total / peak), np.full(total.shape[:2], 255, np.uint8)]), True


def _matcap(r, j, out):
    pre = "_MatCap" + ("2nd" if j else "")
    if r.num("_UseMatCap" + ("2nd" if j else "")) <= 0.5 or not r.asset(pre + "Tex"):
        return
    mode = int(r.num(pre + "BlendMode", 1))
    if not 0 <= mode <= 3:
        out.lacking.append(pre[1:])
        return
    tint = r.color(pre + "Color")
    a = r.rgba(pre + "Tex")
    size = _side(a)
    a = sample(a, size)
    out.maps[("MatCapMap", "MatCap2ndMap")[j]] = np.dstack([_srgb8(a[..., :3]), _u8(a[..., 3])]), True
    clamp = lambda v: min(max(v, 0.0), 1.0)
    # strength, blend mode, base colour share, mask read as RGB
    out.vectors[j] = [clamp(r.num(pre + "Blend", 1)), float(mode), clamp(r.num(pre + "MainStrength")), 1.0]
    out.vectors[2 + j] = tint
    mask = pre + "BlendMask"
    if r.asset(mask):
        m = r.rgba(mask)
        m = sample(m, _side(m))
        out.maps[("MatCapMainMaskMap", "MatCap2ndMaskMap")[j]] = \
            np.dstack([_u8(m[..., :3]), np.full(m.shape[:2], 255, np.uint8)]), False
        su, sv, ou, ov = r.masked_st(mask)
        out.vectors[4 + j] = [su, sv, ou, 1 - sv - ov]       # V runs down in game
    su, sv, ou, ov = r.st(pre + "Tex")
    out.vectors[6 + j] = [su, sv, (1 - su + ou) / 2, (1 - sv - ov) / 2]
    if r.num(pre + "CustomNormal") or r.num(pre + "ShadowMask"):
        out.lacking.append("MatCap normal / shadow mask")


def convert(mat, load, kind):
    """*mat*: ``lil_sources.read_mat``; *load*: path -> uint8 image."""
    r, out = _Reader(mat, load), Converted()
    _base(r, mat["shader"] or "", mat["renderQueue"], kind, out)
    if r.num("_UseBumpMap") > 0.5 and r.asset("_BumpMap"):
        out.maps["NormalMap"] = _normal(r, "_BumpMap", "_BumpScale", r.masked_st("_BumpMap"))
    if r.num("_UseBump2ndMap") > 0.5 and r.asset("_Bump2ndMap"):
        if r.num("_Bump2ndMap_UVMode"):
            out.lacking.append("2nd normal map")
        else:
            st = r.st("_Bump2ndMap")
            mask = r.asset("_Bump2ndScaleMask")
            if mask and st == IDENTITY:
                size = _side(r.raw("_Bump2ndMap"))
                out.maps["DetailNormalMap"] = _normal(r, "_Bump2ndMap", "_Bump2ndScale", IDENTITY, size,
                                                      r.red("_Bump2ndScaleMask", size))
            else:
                out.maps["DetailNormalMap"] = _normal(r, "_Bump2ndMap", "_Bump2ndScale", IDENTITY)
                if mask:
                    out.lacking.append("2nd normal map mask")
            out.detail_uv = [st[2], 1 - st[1] - st[3], st[0], st[1]]
    _surface(r, out)
    _emission(r, out)
    for j in (0, 1):
        _matcap(r, j, out)
    out.lacking += [label for key, label in _UNSUPPORTED if r.num(key) > 0.5]
    if "Outline" in (mat["shader"] or ""):
        out.lacking.append("Outline")
    for slot, (image, srgb) in out.maps.items():
        if (image == image[:1, :1]).all():               # one colour needs no resolution
            out.maps[slot] = _const(image[0, 0]), srgb
    return out
