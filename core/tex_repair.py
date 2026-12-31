"""Repairs for the texture files a mod ships (docs/pre_export_check_plan.md §5.1).

Three problems, each fixed in place under the mod root, product to product --
no backups (user's call: the inputs are converted files, not source art, and
extra files are only more to clean up):

``rewrite_version``
    A texture built for another game (``.tex.28`` where MHWS wants
    ``.tex.241106027``, or a header whose version disagrees with its suffix).
    Only the container changes: every mip is read and re-wrapped, pixels
    untouched (``mdf_port_tex.rewrite_tex_container``).  The wrongly versioned
    file itself is left alone -- it is the user's, not ours.
``legalize``
    A side that is not a power of two or is under 8 px, R8G8B8A8, or mips past
    the 8 px level: resized with ``tex_size.legal_size`` (nearest power of two
    within 15%, otherwise up, never under 8), re-encoded in the file's own
    format (BC7 for R8G8B8A8); extra mips alone are cut losslessly.
``convert_foreign``
    A file under a ``.tex`` name that is really a DDS (re-wrapped, lossless)
    or an image (PNG/JPG/BMP/TIFF/TGA, converted as the slot it is bound to wants
    it, so sRGB and linear land right).  Anything else is only reported.
"""

import glob
import os
import shutil
import struct
import tempfile

from . import tex_file
from .dxgi_format import DXGI_FORMAT_NAMES

_MAGICS = (
    (b"TEX\x00", "TEX"),
    (b"DDS ", "DDS"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"\xff\xd8\xff", "JPG"),
    (b"BM", "BMP"),
    (b"II*\x00", "TIFF"),
    (b"MM\x00*", "TIFF"),
)
# TGA has no leading magic; a version-2 file ends with this (Photoshop, GIMP
# and Blender all write it).  A version-1 TGA is indistinguishable from noise.
_TGA_FOOTER = b"TRUEVISION-XFILE.\x00"
_EXT = {"DDS": ".dds", "PNG": ".png", "JPG": ".jpg", "BMP": ".bmp", "TIFF": ".tif",
        "TGA": ".tga"}
CONVERTIBLE = set(_EXT)


def sniff(path):
    """What a file really is, by its first bytes (or a TGA's footer), or None."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
            for magic, kind in _MAGICS:
                if head.startswith(magic):
                    return kind
            fh.seek(0, os.SEEK_END)
            if fh.tell() >= 18 + len(_TGA_FOOTER):
                fh.seek(-len(_TGA_FOOTER), os.SEEK_END)
                if fh.read() == _TGA_FOOTER:
                    return "TGA"
    except OSError:
        return None
    return None


def header_version(path):
    """The version a .tex header records, or None if it is not a .tex."""
    try:
        with open(path, "rb") as fh:
            magic, version = struct.unpack("<II", fh.read(8))
    except (OSError, struct.error):
        return None
    return version if magic == tex_file.TEX_MAGIC else None


def other_versions(disk_path, version):
    """``[(version, path)]`` of the same texture under other version suffixes."""
    suffix = f".{version}"
    if not disk_path.endswith(suffix):
        return []
    base = disk_path[:-len(suffix)]
    out = []
    for p in glob.glob(glob.escape(base) + ".*"):
        tail = p[len(base) + 1:]
        if tail.isdigit() and int(tail) != version:
            out.append((int(tail), p))
    return sorted(out)


def rewrite_version(src, version, out):
    from .mdf_port_tex import rewrite_tex_container
    tmp = out + ".mtk_tmp"
    rewrite_tex_container(src, version, tmp)
    os.replace(tmp, out)
    return out


def _dxgi_name(path):
    with open(path, "rb") as fh:
        fields = tex_file._HEADER_STRUCT.unpack(fh.read(tex_file._HEADER_STRUCT.size))
    return DXGI_FORMAT_NAMES.get(fields[7])


#: R8G8B8A8 -> the block format a rebuild writes instead, keeping the colour
#: space the author picked.
_RGBA8_REPLACEMENT = {28: 'BC7_UNORM', 29: 'BC7_UNORM_SRGB'}


def problems(path):
    """The pre-export file verdicts of one .tex (``pre_export_check.classify_tex_info``)."""
    from .pre_export_check import classify_tex_info
    return classify_tex_info(tex_file.read_tex_info(path))


def legalize(path, version):
    """Rebuild *path* in place so the game takes it: sides snapped to powers
    of two and at least 8 px (``tex_size.legal_size``), R8G8B8A8 replaced by
    BC7 in the same colour space, mips cut at the level whose shorter side is
    8 px.  Returns the verdicts it fixed.

    A file whose only problem is extra mips is cut losslessly; anything else
    is decoded and re-encoded once.
    """
    from . import pre_export_check as pc
    from .tex_size import legal_size, vanilla_mip_count
    info = tex_file.read_tex_info(path)
    found = pc.classify_tex_info(info)
    if not found or pc.TEXF_UNREADABLE in found:
        return found
    w, h, _mips, dxgi = info
    tmp_out = path + ".mtk_tmp"
    if found == [pc.TEXF_MIPS]:
        dds = tex_file.read_tex_to_dds(path, all_mips=True)
        dds.mips = dds.mips[:vanilla_mip_count(w, h)]
        dds.mip_count = len(dds.mips)
        with open(tmp_out, "wb") as fh:
            fh.write(tex_file.build_tex_from_dds(dds, version))
        os.replace(tmp_out, path)
        return found

    from .mdf_port_tex import decode_tex_to_png
    from . import texconv_native
    fmt = _RGBA8_REPLACEMENT.get(dxgi) or _dxgi_name(path)
    if not fmt:
        raise ValueError(f"cannot read {path}")
    tmp = tempfile.mkdtemp(prefix="mtk_texfix_")
    try:
        png = decode_tex_to_png(path, tmp)
        target = legal_size(w, h)
        dds = texconv_native.convert_to_dds(png, fmt, tmp, generate_mips=True,
                                            size=None if target == (w, h) else target)
        tex_file.write_tex_from_dds(dds, version, tmp_out)
        os.replace(tmp_out, path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return found


def resize_pow2(path, version):
    """Older name of ``legalize``; returns the new ``(width, height)``."""
    legalize(path, version)
    return tex_file.read_tex_size(path)


def convert_foreign(path, kind, slot_type, version, srgb_slots=None):
    """Turn a DDS or an image sitting under a .tex name into a real .tex for
    *slot_type*, then ``legalize`` it: a renamed source rarely has legal sides,
    and a DDS may be R8G8B8A8 or carry a full mip chain.  ``srgb_slots`` is the
    game's set of colour slots, the shared one when None."""
    from .mdf_tex_processor_base import _import_tex_utils, SRGB_SLOT_TYPES
    from .slot_resolver import write_slot_tex, resolve_dds_format
    if kind not in CONVERTIBLE:
        raise ValueError(f"not convertible: {kind}")
    tmp = tempfile.mkdtemp(prefix="mtk_texfix_")
    try:
        # A '.tex' anywhere in the name makes write_slot_tex copy it raw; stage
        # it under its real extension first.
        staged = os.path.join(tmp, "source" + _EXT[kind])
        shutil.copyfile(path, staged)
        out = path + ".mtk_tmp"
        if kind == "DDS":
            tex_file.write_tex_from_dds(staged, version, out)
        else:
            image_to_dds, dds_to_tex = _import_tex_utils()
            write_slot_tex(staged, out, tmp,
                           dds_fmt=resolve_dds_format(slot_type, srgb_slots or SRGB_SLOT_TYPES),
                           generate_mipmaps=True, image_to_dds=image_to_dds,
                           dds_to_tex=lambda p, o: dds_to_tex(p, version, o))
        os.replace(out, path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # A DDS is wrapped as it is, so its size, format and mips are whatever the
    # author's tool made; an image's size is too.
    legalize(path, version)
    return path
