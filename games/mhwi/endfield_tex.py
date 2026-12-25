"""Endfield character textures -> MHWI slots (BML / NM / RMT / EMI): pairing and maths.

MHWI has no shader to edit, so what Endfield computes from its masks is baked
into the maps instead.  Skin, hair and iris reuse the BML as their EMI, so a
shadow baked into the BML shows in both the lit and the self-lit part.

Source meaning (material JSON property -> channels):
  _BaseMap           D    rgb colour; a = opacity only on transparent / alpha-tested
                          materials, skin: shadow mask, iris: scattering mask
  _MetallicGlossMap  P    r metallic (hair: tangent blend), g specular (hair: highlight),
                          b shadow mask, a smoothness.  Some files are named _M.
  _BumpMap           N    x = r * a, y = g, OpenGL green; b is empty
  _SplitNormalMap    HN   rg diffuse normal, ba highlight normal
  _EmissionMap       E

Arrays are (h, w, 4) float32 in 0..1, top row first, stored values (no colour
decoding).  Free of bpy: the caller passes the image loader.
"""

import json
import os
import re
from collections import namedtuple

import numpy as np

IMAGE_EXTS = (".png", ".tga")

#: m_Shader.m_PathID -> kind
SHADERS = {
    4484747192473637154: "skin",
    -8095970123935614097: "hair",
    -7822190029627442914: "cloth",
    -1706220712117210762: "eye",
}

SLOTS = ("AlbedoMap", "NormalMap", "RMTMap", "EmissiveMap")
ABBREV = {"AlbedoMap": "BML", "NormalMap": "NM", "RMTMap": "RMT", "EmissiveMap": "EMI"}

#: Side of a map that is one constant value.
CONST_SIZE = 64

_LUMA = np.array([0.2126729, 0.7151522, 0.0721750], dtype=np.float32)
_CLEARCOAT_MIN_ROUGH = 0.0884
_LUT_ROWS = 256                 # rows per step of the shadow LUT lookup

Options = namedtuple("Options", "shadow hair_highlight flip_g")
Options.__new__.__defaults__ = (0.5, 0.1, True)


# ── Material JSON ─────────────────────────────────────────────────────────────

class Material:
    """One Endfield material: from its JSON, or guessed from file names."""

    def __init__(self, name, kind, textures, floats=None, colors=None, st=None, guessed=False):
        self.name, self.kind = name, kind
        self.textures = textures            # property -> texture name (no extension)
        self.floats = floats or {}
        self.colors = colors or {}
        self.st = st or {}                  # property -> (sx, sy, ox, oy)
        self.guessed = guessed

    def on(self, key, default=0.0):
        return self.floats.get(key, default) > 0.5

    def color(self, key):
        return tuple(self.colors.get(key, (1.0, 1.0, 1.0, 1.0)))

    @property
    def transparent(self):
        return any(self.on(k) for k in ("_SurfaceType", "_AlphaClip", "_EnableAlphaTest"))


def _xy(d, default):
    d = d or {}
    return tuple(float(d.get(u, d.get(l, default))) for u, l in (("X", "x"), ("Y", "y")))


def read_material(path):
    """A Material from either export form: dict properties with texture names in
    place, or [{Key, Value}] lists with the names in ``<name>.slots.json``."""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    props = data["m_SavedProperties"]

    def table(key):
        v = props.get(key) or {}
        return {e["Key"]: e["Value"] for e in v} if isinstance(v, list) else v

    names = {}
    side = os.path.splitext(path)[0] + ".slots.json"
    if os.path.isfile(side):
        with open(side, encoding="utf-8-sig") as f:
            names = {s["slot"]: s.get("texture") for s in json.load(f).get("slots", [])}
    textures, st = {}, {}
    for key, env in table("m_TexEnvs").items():
        tex = env.get("m_Texture") or {}
        name = None if tex.get("IsNull") else (tex.get("Name") or names.get(key))
        if name:
            textures[key] = name
        st[key] = _xy(env.get("m_Scale"), 1.0) + _xy(env.get("m_Offset"), 0.0)
    colors = {k: tuple(float(c[ch]) for ch in "rgba") for k, c in table("m_Colors").items()}
    shader = (data.get("m_Shader") or {}).get("m_PathID")
    return Material(data.get("m_Name") or os.path.splitext(os.path.basename(path))[0],
                    SHADERS.get(shader), textures,
                    {k: float(v) for k, v in table("m_Floats").items()}, colors, st)


def index_textures(folder):
    """{lower-case stem: path} of the images directly in *folder*."""
    out = {}
    for f in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in IMAGE_EXTS:
            out.setdefault(stem.lower(), os.path.join(folder, f))
    return out


def find_material_dir(folder):
    """The ``Material`` subfolder holding material JSON, or ''."""
    if folder and os.path.isdir(folder):
        for f in os.listdir(folder):
            path = os.path.join(folder, f)
            if f.lower() in ("material", "materials") and os.path.isdir(path):
                return path
    return ""


_SUFFIX = re.compile(r"^(.+)_(D|N|HN|P|E)$", re.I)
_SUFFIX_PROP = {"D": "_BaseMap", "N": "_BumpMap", "HN": "_SplitNormalMap",
                "P": "_MetallicGlossMap", "E": "_EmissionMap"}


def guess_materials(index):
    """Materials from file names alone (``T_actor_chen_cloth_01_D`` ...)."""
    groups = {}
    for stem in index:
        m = _SUFFIX.match(stem)
        if m and not stem.startswith("t_actor_common_"):
            groups.setdefault(m.group(1), {})[_SUFFIX_PROP[m.group(2).upper()]] = stem
    out = []
    for prefix, textures in sorted(groups.items()):
        if "_BaseMap" not in textures:
            continue
        part = _raw_part(prefix)
        kind = ("skin" if re.match(r"(body|face)", part) else
                "hair" if part.startswith("hair") else
                "eye" if re.match(r"(iris|eye)", part) else "cloth")
        floats = {"_UseEmission": 1.0, "_Smoothness": 0.25 if kind == "skin" else 0.5}
        if kind in ("cloth", "hair"):
            # Whether D.a is opacity is not knowable from names; an opaque
            # MHWI material ignores the BML's alpha, so keeping it is safe.
            floats["_SurfaceType"] = 1.0
        out.append(Material(prefix, kind, textures, floats, guessed=True))
    return out


# ── Naming ────────────────────────────────────────────────────────────────────

def _raw_part(name):
    """'M_actor_chen_cloth_01' -> 'cloth_01'."""
    part = re.sub(r"^[MT]_(actor_)?", "", name, flags=re.I)
    m = re.search(r"(?:^|_)((?:body|face|hairt?|iris|eyebrow|eye|brow|cloth|fur|tail|skill)_.*)$",
                  part, re.I)
    return (m.group(1) if m else part).lower()


def part_name(name):
    """Output name of a material: 'cloth', 'cloth2', 'hair' (also hairt), 'iris'."""
    part = _raw_part(name)
    m = re.match(r"^(.*?)_(\d+)$", part)
    if not m:
        return part
    base, num = {"hairt": "hair", "eye": "iris"}.get(m.group(1), m.group(1)), int(m.group(2))
    return base if num == 1 else "%s%d" % (base, num)


# ── Planning ──────────────────────────────────────────────────────────────────

class Entry:
    """A material that gets files, or that is told whose files to use."""

    def __init__(self, material, name):
        self.material, self.name = material, name
        self.also = []          # materials that use exactly these files
        self.files = {}         # slot -> output stem ('cloth_BML'); EMI may name a BML
        self.missing = []       # textures the material names but the folder lacks
        self.transparent = material.transparent


Plan = namedtuple("Plan", "entries recipes skipped")
#: skipped: [(material name, reason)], reason one of
#: 'unsupported' 'fur' 'no_base' 'missing_base' 'unreadable'


def _kind(mat):
    # Brows run the eye shader without a matcap, on the face's own texture.
    if mat.kind == "eye" and not mat.on("_UseMatcap") and not mat.guessed:
        return "brow"
    return mat.kind


def plan(materials, index):
    """Which files to write and which material uses them.

    Materials with the same shader kind and base map are one set: they share
    every map except those whose own inputs differ (another emission map, clear
    coat, parallax, tint).
    """
    entries, skipped, sets = [], [], {}
    for mat in sorted(materials, key=lambda m: ("hairt" in m.name.lower(), m.name.lower())):
        base = mat.textures.get("_BaseMap")
        if mat.kind is None:
            skipped.append((mat.name, "unsupported"))
        elif mat.on("_UseCharacterFur"):
            skipped.append((mat.name, "fur"))
        elif not base:
            skipped.append((mat.name, "no_base"))
        elif base.lower() not in index:
            skipped.append((mat.name, "missing_base"))
        else:
            sets.setdefault((_kind(mat), base.lower()), []).append(mat)

    skins = {}
    recipes, by_recipe, taken = {}, {}, set()
    order = sorted(sets, key=lambda k: k[0] == "brow")      # skin sets before brows
    for key in order:
        kind, base = key
        mats = sets[key]
        if kind == "brow" and base in skins:
            skins[base].also.extend(m.name for m in mats)
            continue
        alpha = any(m.transparent for m in mats) and kind in ("cloth", "hair")
        for mat in mats:
            slots, shadow, missing = _recipes(mat, "skin" if kind == "brow" else kind, index, alpha)
            name = part_name(mat.name)
            files, fresh = {}, {}
            for slot, recipe in slots.items():
                if recipe == "BML":
                    continue
                sig = (key, slot, json.dumps(recipe, sort_keys=True))
                if sig in by_recipe:
                    files[slot] = by_recipe[sig]
                else:
                    fresh[slot] = (sig, recipe)
            if fresh:
                if name in taken:                    # hairt with its own textures, a second body
                    name = _raw_part(mat.name)
                if name in taken:
                    name = mat.name.lower()
                taken.add(name)
                for slot, (sig, recipe) in fresh.items():
                    stem = "%s_%s" % (name, ABBREV[slot])
                    files[slot] = by_recipe[sig] = stem
                    recipes[stem] = dict(recipe, slot=slot)
                    if slot == "AlbedoMap":
                        # Not in the signature: siblings that only differ in
                        # shadow colour keep sharing the first one's map.
                        recipes[stem]["shadow"] = shadow
            if slots.get("EmissiveMap") == "BML":
                files["EmissiveMap"] = files["AlbedoMap"]
            twin = None if fresh else next((e for e in entries if e.files == files), None)
            if twin is not None:
                twin.also.append(mat.name)
                twin.transparent = twin.transparent or mat.transparent
                continue
            entry = Entry(mat, name)
            entry.files, entry.missing = files, missing
            entries.append(entry)
            if kind == "skin":
                skins.setdefault(base, entry)
    entries.sort(key=lambda e: e.name)
    return Plan(entries, recipes, skipped)


def _recipes(mat, kind, index, alpha):
    """({slot: recipe or 'BML'}, shadow colour, [missing texture names]) of one
    material.  Equal recipes share one file.  A slot left out has no map: the
    material's null stays."""
    missing = []

    def tex(key):
        name = mat.textures.get(key)
        if not name:
            return None
        path = index.get(name.lower())
        if path is None and name not in missing:
            missing.append(name)
        return path

    f = mat.floats
    d = tex("_BaseMap")
    tint = [round(c, 4) for c in mat.color("_BaseColor")[:3]]
    lut = tex("_ShadowLutTex") if mat.on("_UseShadowLutTex") else None
    bml = {"kind": kind, "D": d, "tint": tint, "alpha": alpha}
    out = {"AlbedoMap": bml}
    if kind == "eye":
        bml["scatter"] = [round(c, 4) for c in mat.color("_EyeScatteringColor")[:3]]
        if mat.on("_EyeHighLight"):
            bml["highlight"] = [round(c, 4) for c in mat.color("_EyeHighLightColor")[:3]]
        cap = tex("_MatcapTex") if mat.on("_UseMatcap") else None
        if cap:
            bml.update(cap=cap, cap_color=[round(c, 4) for c in mat.color("_MatcapColor")],
                       cap_scale=f.get("_MatcapNormalScale", 1.0),
                       cap_st=mat.st.get("_MatcapTex", (1.0, 1.0, 0.0, 0.0)))
        out["EmissiveMap"] = "BML"
        return out, None, missing

    p = tex("_MetallicGlossMap") if kind != "skin" else None
    bml["P"] = p

    normal = tex("_SplitNormalMap") if kind == "hair" else None
    split = normal is not None
    if normal is None:
        normal = tex("_BumpMap")
    if normal and mat.on("_UseBumpMap", 1.0):
        out["NormalMap"] = {"N": normal, "split": split,
                            "scale": round(f.get("_BumpScale", 1.0), 4)}

    rmt = {"P": p, "metal": kind == "cloth"}
    if p is None:
        rmt["rough"] = round(1.0 - f.get("_Smoothness", 0.5), 4)
    if mat.on("_ClearCoat"):
        named = "_ClearCoatMask" in mat.textures
        mask = tex("_ClearCoatMask")
        if mask or not named:            # a named but absent mask: leave the coat out
            rmt.update(coat=max(1.0 - f.get("_ClearCoatSmoothness", 0.0), _CLEARCOAT_MIN_ROUGH),
                       coat_mask=mask)
    out["RMTMap"] = rmt

    if kind == "cloth":
        emi = {}
        if mat.on("_UseEmission") and f.get("_EmissionBrightness", 1.0) > 0.0:
            e = tex("_EmissionMap")
            if e:
                emi["E"] = e
        if mat.on("_UseParallax"):
            h = tex("_ParallaxTex")
            if h:
                emi.update(H=h, D=d, st=mat.st.get("_ParallaxTex", (1.0, 1.0, 0.0, 0.0)),
                           glow=[round(c, 4) for c in mat.color("_ParallaxColor")[:3]],
                           opacity=mat.color("_BaseColor")[3])
        if emi:
            out["EmissiveMap"] = emi
    else:
        out["EmissiveMap"] = "BML"

    shadow = {"lut": lut, "brightness": f.get("_ShadowColorBrightness", 0.5),
              "saturation": f.get("_ShadowColorSaturation", 1.0)}
    return out, shadow, missing


# ── Colour helpers ────────────────────────────────────────────────────────────

_DECODE = np.arange(256, dtype=np.float64) / 255.0
_DECODE = np.where(_DECODE <= 0.04045, _DECODE / 12.92,
                   ((_DECODE + 0.055) / 1.055) ** 2.4).astype(np.float32)


def to_linear(srgb):
    """sRGB -> linear for 8-bit sources."""
    return _DECODE[np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)]


def to_srgb(lin):
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, lin * 12.92,
                    1.055 * np.power(lin, 1.0 / 2.4) - 0.055).astype(np.float32)


def resize(arr, h, w):
    """Each channel on its own (alpha holds data): box when shrinking by a whole
    factor, bilinear otherwise."""
    sh, sw = arr.shape[:2]
    if (sh, sw) == (h, w):
        return arr
    if sh % h == 0 and sw % w == 0:
        fy, fx = sh // h, sw // w
        return arr.reshape(h, fy, w, fx, -1).mean(axis=(1, 3)).astype(np.float32)

    def axis(src, dst):
        x = np.clip((np.arange(dst) + 0.5) * src / dst - 0.5, 0, src - 1)
        i = np.floor(x).astype(int)
        return i, np.minimum(i + 1, src - 1), (x - i).astype(np.float32)

    y0, y1, fy = axis(sh, h)
    x0, x1, fx = axis(sw, w)
    rows = arr[y0] + (arr[y1] - arr[y0]) * fy[:, None, None]
    return rows[:, x0] + (rows[:, x1] - rows[:, x0]) * fx[None, :, None]


def _sample(tex, x, y):
    """Bilinear, clamped; *x* / *y* in pixels from the top left."""
    h, w = tex.shape[:2]
    x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    top = tex[y0, x0] * (1 - fx) + tex[y0, x1] * fx
    return top * (1 - fy) + (tex[y1, x0] * (1 - fx) + tex[y1, x1] * fx) * fy


def shadow_lut(lin, lut_lin):
    """Shadow colour from the 1024x32 strip of 32 blue slices (green up)."""
    out = np.empty_like(lin)
    for r in range(0, lin.shape[0], _LUT_ROWS):
        c = to_srgb(lin[r:r + _LUT_ROWS]) * 31.0
        b0 = np.floor(c[..., 2])
        x, y = c[..., 0] + b0 * 32.0, 31.0 - c[..., 1]
        t = (c[..., 2] - b0)[..., None]
        out[r:r + _LUT_ROWS] = (_sample(lut_lin, x, y) * (1 - t)
                                + _sample(lut_lin, np.where(b0 < 31, x + 32.0, x), y) * t)
    return out


def shadow_param(lin, brightness, saturation):
    base = lin * brightness
    luma = (base @ _LUMA)[..., None]
    return np.clip(luma + (base - luma) * saturation, 0.0, None)


# ── Making the maps ───────────────────────────────────────────────────────────

def make(recipe, load, options=Options()):
    """The slot's (h, w, 4) map.  ``load(path)`` returns a source image."""
    return {"AlbedoMap": _bml, "NormalMap": _nm,
            "RMTMap": _rmt, "EmissiveMap": _emi}[recipe["slot"]](recipe, load, options)


def _load_all(load, *paths):
    """Each path's image (None stays None), all at the largest one's size."""
    arrs = [load(p) if p else None for p in paths]
    h, w = max((a.shape[:2] for a in arrs if a is not None), key=lambda s: s[0] * s[1])
    return [a if a is None else resize(a, h, w) for a in arrs]


def _bml(r, load, o):
    d, p = _load_all(load, r["D"], r.get("P"))
    lin = to_linear(d[..., :3]) * np.array(r["tint"], dtype=np.float32)
    if r["kind"] == "eye":
        lin = _iris(lin, d[..., 3], r, load)
    else:
        mask = d[..., 3] if r["kind"] == "skin" else (p[..., 2] if p is not None else None)
        if mask is not None and o.shadow > 0.0 and mask.min() < 1.0:
            s = r["shadow"]
            dark = (shadow_lut(lin, to_linear(load(s["lut"])[..., :3])) if s["lut"]
                    else shadow_param(lin, s["brightness"], s["saturation"]))
            lin = lin + (dark - lin) * ((1.0 - mask) * o.shadow)[..., None]
    rgb = to_srgb(lin)
    if r["kind"] == "hair" and p is not None:
        rgb = rgb + (1.0 - rgb) * (p[..., 1:2] * o.hair_highlight)       # faint screen
    alpha = d[..., 3] if r["alpha"] else np.ones(d.shape[:2], dtype=np.float32)
    return np.dstack([rgb, alpha]).astype(np.float32)


def _iris(lin, scatter, r, load):
    """Endfield's iris without its parallax, seen head-on."""
    h, w = lin.shape[:2]
    qx = (np.arange(w, dtype=np.float32) + 0.5) / w - 0.5
    qy = 0.5 - (np.arange(h, dtype=np.float32) + 0.5) / h                # up
    qx, qy = np.meshgrid(qx, qy)
    inside = (qx * qx + qy * qy < 0.25)[..., None]
    lin = lin * (1.0 + (np.array(r["scatter"], dtype=np.float32) - 1.0) * scatter[..., None])
    if "highlight" in r:
        lin = np.where(inside, lin, lin * np.array(r["highlight"], dtype=np.float32))
    if "cap" in r:
        cap = load(r["cap"])
        # Concave sphere normal: the cap shows turned by 180 degrees.
        nx, ny = -2.0 * qx, -2.0 * qy
        nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 1e-6, 1.0))
        nx, ny = nx * r["cap_scale"], ny * r["cap_scale"]
        n = np.sqrt(nx * nx + ny * ny + nz * nz)
        sx, sy, ox, oy = r["cap_st"]
        u, v = (nx / n * 0.5 + 0.5) * sx + ox, (ny / n * 0.5 + 0.5) * sy + oy
        ch, cw = cap.shape[:2]
        c = _sample(np.dstack([to_linear(cap[..., :3]), cap[..., 3]]),
                    u * cw - 0.5, (1.0 - v) * ch - 0.5)
        color = np.array(r["cap_color"], dtype=np.float32)
        lin = lin + (c[..., :3] * color[3] + c[..., 3:4] * color[:3]) * inside
    return lin


def _nm(r, load, o):
    n = load(r["N"])
    x = n[..., 0] * (1.0 if r["split"] else n[..., 3]) * 2.0 - 1.0
    y = n[..., 1] * 2.0 - 1.0
    if r["scale"] != 1.0:
        z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, 1.0))
        x, y = x * r["scale"], y * r["scale"]
        length = np.maximum(np.sqrt(x * x + y * y + z * z), 1e-6)
        x, y = x / length, y / length
    if o.flip_g:
        y = -y
    # B is MHWI's EFX emissive mask, not the normal's z.
    return np.dstack([x * 0.5 + 0.5, y * 0.5 + 0.5, np.zeros_like(x), np.ones_like(x)])


def _rmt(r, load, o):
    if r["P"] is None and not r.get("coat_mask"):
        out = np.zeros((CONST_SIZE, CONST_SIZE, 4), dtype=np.float32)
        out[..., 0] = min(r["rough"], r.get("coat", 1.0))
        out[..., 3] = 1.0
        return out
    p, mask = _load_all(load, r["P"], r.get("coat_mask"))
    shape = (p if p is not None else mask).shape[:2]
    rough = 1.0 - p[..., 3] if p is not None else np.full(shape, r["rough"], dtype=np.float32)
    if "coat" in r:
        coat = np.minimum(rough, r["coat"])
        rough = rough + (coat - rough) * (mask[..., 0] if mask is not None else 1.0)
    metal = p[..., 0] if p is not None and r["metal"] else np.zeros(shape, dtype=np.float32)
    return np.dstack([rough, metal, np.zeros(shape), np.ones(shape)]).astype(np.float32)


def _emi(r, load, o):
    e, d = _load_all(load, r.get("E"), r.get("D"))
    shape = (e if e is not None else d).shape[:2]
    lin = to_linear(e[..., :3]) if e is not None else np.zeros(shape + (3,), dtype=np.float32)
    if "H" in r:
        # Parallax glow at zero view offset: point sampled, clamped.
        t = load(r["H"])
        th, tw = t.shape[:2]
        sx, sy, ox, oy = r["st"]
        u = np.clip((np.arange(shape[1]) + 0.5) / shape[1] * sx + ox, 0, 1)
        v = np.clip((1.0 - (np.arange(shape[0]) + 0.5) / shape[0]) * sy + oy, 0, 1)
        col = np.clip((u * tw).astype(int), 0, tw - 1)
        row = np.clip(((1.0 - v) * th).astype(int), 0, th - 1)
        glow = t[row[:, None], col[None, :], 0] * d[..., 3] * r["opacity"] * 0.5
        lin = lin + to_linear(np.clip(np.array(r["glow"]), 0, 1)) * glow[..., None]
    return np.dstack([to_srgb(lin), np.ones(shape)]).astype(np.float32)


# ── Scanning a folder ─────────────────────────────────────────────────────────

def scan(texture_dir, material_dir=""):
    """(Plan, guessed) for a folder.  File names are used when *material_dir*
    is empty or holds no material JSON."""
    index = index_textures(texture_dir)
    materials, bad = [], []
    if material_dir and os.path.isdir(material_dir):
        for f in sorted(os.listdir(material_dir)):
            low = f.lower()
            if (not low.endswith(".json") or low.endswith(".slots.json")
                    or not low.startswith("m_") or "_lod_" in low):
                continue
            try:
                materials.append(read_material(os.path.join(material_dir, f)))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                bad.append((os.path.splitext(f)[0], "unreadable"))
    guessed = not materials
    result = plan(guess_materials(index) if guessed else materials, index)
    result.skipped.extend(bad)
    return result, guessed
