"""MHWS blank.mdf2: BaseAlpha_Emit_RoughTransparent on the current property layout.

Before 2026-12-05 the blank had the property list from before the 2026-08 title update
(four properties short).  A rebuild on vanilla Base_Equip_NoMultiBlend crashed the game
at boot whenever a blank part was in the saved loadout (live equip was fine), so the
blank stays on its old shader with the four properties MHWilds-Offline-Fixer adds.
Guards against both earlier files coming back.
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "assets", "blank_files", "mhws", "blank.mdf2")


def utf16(s):
    return s.encode("utf-16-le")


def main():
    data = open(PATH, "rb").read()
    magic, version, count = struct.unpack_from("<IHH", data, 0)
    assert magic == 4605005, magic                      # b"MDF\0"
    assert count == 1, f"{count} materials, expected 1"
    assert utf16("MaterialShader/Variation/BaseAlpha_Emit_RoughTransparent.mmtr") in data
    assert utf16("Base_Equip_NoMultiBlend") not in data, "Base_Equip blank crashes at boot"
    # the four properties the 2026-08 update added to this shader
    for prop in ("AnimEmit_Blend", "Basecolor_Mask_Max", "Basecolor_Mask_Min", "Use_Basecolor_Mask"):
        assert utf16(prop + "\0") in data, f"{prop} missing (pre-2026-08 layout)"
    # blank.mesh binds its one submesh to a material called "null"
    assert utf16("null\0") in data
    # no armour texture of the vanilla sample leaks into the blank
    assert utf16("Art/") not in data
    print("OK test_blank_mhws_mdf2")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL test_blank_mhws_mdf2:", e)
        sys.exit(1)
