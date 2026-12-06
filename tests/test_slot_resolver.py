"""core.slot_resolver — DXGI format choice and source image -> .tex."""

import os
import tempfile

import _harness

TMP = tempfile.mkdtemp(prefix="mtk_test_resolver_")

SRGB = {'BaseDielectricMap', 'EmissiveMap'}


def _mkfile(name, data=b'src'):
    p = os.path.join(TMP, name)
    with open(p, 'wb') as f:
        f.write(data)
    return p


class Recorder:
    """Stands in for the texconv / tex-writer pair, recording how they are called."""

    def __init__(self):
        self.dds_calls, self.tex_calls = [], []

    def image_to_dds(self, pairs, out_dir, mips, mip_quality):
        self.dds_calls.append((pairs, out_dir, mips, mip_quality))
        stem = os.path.splitext(os.path.basename(pairs[0][0]))[0]
        with open(os.path.join(out_dir, stem + '.dds'), 'wb') as f:
            f.write(b'dds')

    def dds_to_tex(self, paths, out):
        self.tex_calls.append((list(paths), out))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'wb') as f:
            f.write(b'tex')


class Silent(Recorder):
    """texconv that produces nothing — must not yield a .tex."""

    def image_to_dds(self, pairs, out_dir, mips, mip_quality):
        self.dds_calls.append(pairs)


def run():
    _harness.setup()
    sr = _harness.load_standalone("mtk.core.slot_resolver", "core/slot_resolver.py")

    # One decision bit — colour or not. No slot resolves to BC5 for any game:
    # RE Engine packs normals into four channels, and MHWI's MRL3 shader ignores
    # B in an NM, so BC7 is the safer same-size choice there too.
    assert sr.resolve_dds_format('BaseDielectricMap', SRGB) == 'BC7_UNORM_SRGB'
    assert sr.resolve_dds_format('EmissiveMap',       SRGB) == 'BC7_UNORM_SRGB'
    assert sr.resolve_dds_format('NormalMap',         SRGB) == 'BC7_UNORM'
    assert sr.resolve_dds_format('RMTMap',            SRGB) == 'BC7_UNORM'
    print("  resolve_dds_format          OK")

    out = os.path.join(TMP, 'out', 'nested')   # must be created for us

    # .tex source: raw copy, no conversion
    r = Recorder()
    src, dst = _mkfile('packed.tex', b'TEXDATA'), os.path.join(out, 'a.tex')
    ret = sr.write_slot_tex(src, dst, TMP, dds_fmt='BC7_UNORM', generate_mipmaps=True,
                            image_to_dds=r.image_to_dds, dds_to_tex=r.dds_to_tex)
    assert r.dds_calls == [] and r.tex_calls == []
    assert open(dst, 'rb').read() == b'TEXDATA' and ret == src
    print("  .tex passthrough            OK (dest dir auto-created)")

    # the preserved substring quirk from the old processor
    r = Recorder()
    odd, dst = _mkfile('foo.texture.png', b'PNGDATA'), os.path.join(out, 'odd.tex')
    sr.write_slot_tex(odd, dst, TMP, dds_fmt='BC7_UNORM', generate_mipmaps=False,
                      image_to_dds=r.image_to_dds, dds_to_tex=r.dds_to_tex)
    assert r.dds_calls == [] and open(dst, 'rb').read() == b'PNGDATA'
    print("  '.tex' substring quirk      OK (preserved on purpose)")

    # .dds source goes straight to the tex writer
    r = Recorder()
    src, dst = _mkfile('already.dds'), os.path.join(out, 'b.tex')
    ret = sr.write_slot_tex(src, dst, TMP, dds_fmt='BC7_UNORM', generate_mipmaps=True,
                            image_to_dds=r.image_to_dds, dds_to_tex=r.dds_to_tex)
    assert r.dds_calls == [], "a .dds source must not be re-encoded"
    assert r.tex_calls == [([src], dst)] and ret == src
    print("  .dds direct                 OK (no re-encode)")

    # anything else: texconv then tex
    r = Recorder()
    src, dst = _mkfile('albedo.png'), os.path.join(out, 'c.tex')
    ret = sr.write_slot_tex(src, dst, TMP, dds_fmt='BC7_UNORM_SRGB',
                            generate_mipmaps=True,
                            image_to_dds=r.image_to_dds, dds_to_tex=r.dds_to_tex)
    assert r.dds_calls == [([(src, 'BC7_UNORM_SRGB')], TMP, True, 'FAST')], r.dds_calls
    expect = os.path.join(TMP, 'albedo.dds')
    assert r.tex_calls == [([expect], dst)] and ret == expect
    print("  png -> dds -> tex           OK (fmt + mipmaps forwarded)")

    # silent texconv failure must raise, not ship an empty texture
    r = Silent()
    try:
        sr.write_slot_tex(_mkfile('quiet.tga'), os.path.join(out, 'd.tex'), TMP,
                          dds_fmt='BC7_UNORM', generate_mipmaps=True,
                          image_to_dds=r.image_to_dds, dds_to_tex=r.dds_to_tex)
    except FileNotFoundError as e:
        assert 'texconv output not found' in str(e)
        assert r.tex_calls == [], "must not write a .tex when the DDS is missing"
        print("  missing texconv output      OK (raises, writes nothing)")
    else:
        raise AssertionError("expected FileNotFoundError")


if __name__ == "__main__":
    run()
    print("PASS")
