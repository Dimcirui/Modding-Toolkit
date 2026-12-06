"""导出前自动修正的纯逻辑部分。

- core.mod_root.normalize：Mod 根目录选深 / 选浅的纠正，四条规则都在真实临时目录上测
- core.pre_export_check.fix_tex_path：自动修正写回的路径——与检查用的规范化只差
  「源图扩展名不动」这一条
- core.export_autofix 的按游戏配置：各游戏提供哪些项、默认勾选位、每顶点影响数上限

设计依据：docs/pre_export_check_plan.md §3.6、§3.10。
"""

import os
import tempfile

import _harness


def mod_root():
    mr = _harness.load_standalone("mod_root", "core/mod_root.py")
    with tempfile.TemporaryDirectory() as tmp:
        mod = os.path.join(tmp, "MyMod")
        stm = os.path.join(mod, "natives", "STM", "Art", "Model")
        os.makedirs(stm)
        N = lambda p: mr.normalize(p, use_cache=False)

        assert N(mod) == (mod, mr.OK), "本来就对的目录不动"
        assert N(os.path.join(mod, "natives")) == (mod, mr.OK)
        assert N(os.path.join(mod, "NATIVES".lower().upper())) == (mod, mr.OK)
        print("  规则 1：选中 natives 本身       OK -> 取上一级（不分大小写）")

        assert N(os.path.join(mod, "natives", "STM")) == (mod, mr.OK)
        assert N(stm) == (mod, mr.OK)
        print("  规则 2：选进了 natives 里面     OK -> 往上找到 natives 取上一级")

        # 选浅了：选的是装着这个 mod 的上级目录
        assert N(tmp) == (mod, mr.OK), N(tmp)
        # 超出往下搜索深度（DOWN=3）的 natives 看不见：只剩 mod/natives 一个
        os.makedirs(os.path.join(mod, "natives", "STM", "x", "natives"))
        assert N(mod) == (mod, mr.OK)
        print("  规则 3：选浅了，往下只有一个    OK -> 取它的上一级；超出深度的不算")

    with tempfile.TemporaryDirectory() as tmp:
        for name in ("ModA", "ModB"):
            os.makedirs(os.path.join(tmp, name, "natives", "STM"))
        root, status = mr.normalize(tmp, use_cache=False)
        assert (root, status) == (os.path.abspath(tmp), mr.AMBIGUOUS), (root, status)
        print("  规则 3：多个分支上都有          OK -> 不猜，保持原样并报 AMBIGUOUS")

        # Nest/a/natives/natives：两个都在 3 层内、同一条路径上
        nested_base = os.path.join(tmp, "Nest")
        inner = os.path.join(nested_base, "a", "natives")
        os.makedirs(os.path.join(inner, "natives"))
        root, status = mr.normalize(nested_base, use_cache=False)
        assert (root, status) == (inner, mr.OK), (root, status)
        print("  规则 3：同一路径上嵌套          OK -> 取最深那个的上一级")

    with tempfile.TemporaryDirectory() as tmp:
        fresh = os.path.join(tmp, "Fresh")
        os.makedirs(fresh)
        assert mr.normalize(fresh, use_cache=False) == (fresh, mr.OK)
        print("  规则 4：全新 mod 目录           OK -> 没有 natives 时原样保留")

    assert mr.normalize("", use_cache=False) == ("", mr.OK)


def tex_paths():
    pc = _harness.load_standalone("pre_export_check", "core/pre_export_check.py")
    f = pc.fix_tex_path
    assert f("Art\\a\\b_ALBD.tex") == "Art/a/b_ALBD.tex"
    assert f("natives/STM/Art/a.tex.241106027") == "Art/a.tex"
    assert f("Art/a") == "Art/a.tex"
    # 源图扩展名：没转换的贴图，交给贴图检查报「找不到」，不改成 .png.tex 掩盖它
    for p in ("Art/a.png", "Art/a.DDS", "Art/a.tga"):
        assert f(p) == p, p
    assert f("") == "" and f("Art/ok.tex") == "Art/ok.tex"
    # 修正后的路径再修一次不变
    for p in ("Art\\a.tex.28", "natives/stm/Art/a", "/Art/a.tex"):
        assert f(f(p)) == f(p), p
    print("  贴图路径写法修正               OK -> 源图扩展名与空路径不动；修正是幂等的")


def tex_files():
    """core.tex_repair's read-only helpers: what a file really is, the version a
    .tex header records, and the same texture under other version suffixes."""
    import struct
    _harness.setup()
    for mod, rel in (("mtk.core.dxgi_format", "core/dxgi_format.py"),
                     ("mtk.core.tex_file", "core/tex_file.py")):
        try:
            _harness.load(mod, rel, "mtk.core")
        except Exception:
            pass
    tr = _harness.load("mtk.core.tex_repair", "core/tex_repair.py", "mtk.core")
    pad = bytes(32)
    png_magic = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    with tempfile.TemporaryDirectory() as tmp:
        def put(name, data):
            p = os.path.join(tmp, name)
            with open(p, "wb") as fh:
                fh.write(data)
            return p
        good = put("a_ALBD.tex.241106027", struct.pack("<II", 0x00584554, 241106027) + pad)
        old = put("a_ALBD.tex.28", struct.pack("<II", 0x00584554, 28) + pad)
        png = put("b_ALBD.tex.241106027", png_magic + pad)
        dds = put("c_NRRO.tex.241106027", b"DDS " + pad)
        junk = put("d.tex.241106027", b"hello world")
        tga = put("e.tex.241106027", bytes(18) + pad + b"TRUEVISION-XFILE.\x00")
        assert [tr.sniff(p) for p in (good, png, dds, junk, tga)] == ["TEX", "PNG", "DDS", None, "TGA"]
        assert tr.header_version(good) == 241106027 and tr.header_version(old) == 28
        assert tr.header_version(png) is None
        assert tr.other_versions(good, 241106027) == [(28, old)]
        assert tr.other_versions(os.path.join(tmp, "zz.tex.241106027"), 241106027) == []
    print("  贴图文件嗅探                   OK -> TEX/PNG/DDS/TGA(文件尾)/未知；文件头版本；同名其他版本")


def game_items():
    import sys
    import types
    _bpy, _ns = _harness.setup()
    # 只测模块级的配置，不跑网格逻辑：bmesh 与 weight_utils（要 mathutils）用空模块占位
    sys.modules.setdefault("bmesh", types.ModuleType("bmesh"))
    stub = types.ModuleType("mtk.core.weight_utils")
    sys.modules[stub.__name__] = stub
    sys.modules["mtk.core"].weight_utils = stub
    for name in ("pre_export_check", "export_prep"):
        m = _harness.load(f"mtk.core.{name}", f"core/{name}.py", "mtk.core")
        setattr(sys.modules["mtk.core"], name, m)
    af = _harness.load("mtk.core.export_autofix", "core/export_autofix.py", "mtk.core")

    ids = [i for i, *_rest in af.ITEMS]
    assert af.autofix_games() == ('DMC5', 'MHRS', 'MHWS', 'RE4', 'RE9'), af.autofix_games()
    assert set(af.offered_items('MHWS')) == set(ids), "MHWS 提供全部项"
    for g in ('DMC5', 'MHRS', 'RE4', 'RE9'):
        assert set(af.offered_items(g)) == set(ids) - {'VCOLOR', 'PHYS_TARGET', 'PHYS_EXE'}, g
    for g in ('ONI', 'MHWI', ''):
        assert af.offered_items(g) is None, g
    bits = {i: bit for i, _k, _t, bit, _on in af.ITEMS}
    assert len(set(bits.values())) == len(bits), "位不重复"
    for g in af.autofix_games():
        offered = af.offered_items(g)
        mask = af.default_mask(g)
        on = {i for i in offered if mask & bits[i]}
        assert on == {i for i, _k, _t, _b, dflt in af.ITEMS if dflt and i in offered}, g
        assert 'LEGACY' not in on, "兼容项默认不勾"
        # 默认位只能落在这个游戏自己的项上，否则 ENUM_FLAG 注册会被 Blender 拒绝
        assert mask & ~sum(bits[i] for i in offered) == 0, g
    print("  各游戏的项与默认勾选           OK -> MHWS 全部；MHRS/RE4/RE9 不含顶点色、物理目标、Last Exe Order")

    # 动态 items 的 ENUM_FLAG 带非零 default 会让 Blender 报 "unused bits"（它拿空的静态项表校验），
    # 所以 5.0+ 改用 get_transform：未设置时读出默认掩码，设置过就原样返回存储值
    for g in af.autofix_games():
        mask = af.default_mask(g)
        _bpy.app.version = (4, 3, 0)
        assert af.default_kwargs(g) == {'default': mask}, g
        _bpy.app.version = (5, 1, 0)
        kw = af.default_kwargs(g)
        assert set(kw) == {'get_transform'}, g
        assert kw['get_transform'](None, 0, False) == mask, g
        assert kw['get_transform'](None, 0, True) == 0, "用户全部取消勾选要保住"
        assert kw['get_transform'](None, 64, True) == 64, g
    _bpy.app.version = (4, 3, 0)
    print("  默认值的注册方式               OK -> 4.x 用 default，5.0+ 用 get_transform")

    # 上游 blender_re_mesh.py:1013-1021：只有 SIX_WEIGHT_GAMES（含 MHWILDS）是 6+6，其余 8 且不许超
    assert af.max_influences('MHWS') == 12 and af.max_influences('ONI') == 12
    for g in ('MHRS', 'RE4', 'RE9', 'DMC5', 'MHWI'):
        assert af.max_influences(g) == 8, g
    try:
        af.max_influences('SF6')
        raise AssertionError("没有 profile 的游戏拿到了上限")
    except KeyError:
        pass
    print("  每顶点影响数上限               OK -> MHWS/ONI 12，其余 8，取自 profile")


if __name__ == "__main__":
    mod_root()
    tex_paths()
    tex_files()
    game_items()
    print("PASS")
