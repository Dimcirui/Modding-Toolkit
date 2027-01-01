"""core.pre_export_physics.value_problems -- the skill hub's chain2_check rules,
read off RE Chain Editor's scene objects.

Plain stubs: value_problems only reads obj["TYPE"], obj.children, the four
property groups and their fields.
"""

import types

import _harness


class Obj:
    def __init__(self, name, type_, children=(), **pgs):
        self.name = name
        self._type = type_
        self.children = list(children)
        self.constraints = types.SimpleNamespace(get=lambda n: None)
        for k, v in pgs.items():
            setattr(self, k, types.SimpleNamespace(**v))

    def get(self, key, default=None):
        return self._type if key == "TYPE" else getattr(self, key, default)


class Col:
    def __init__(self, objs, name="x.chain2"):
        self.all_objects = objs
        self.name = name


def node(name, shape, r, children=(), angle=0.5, bone=None):
    o = Obj(name, "RE_CHAIN_NODE", children,
            re_chain_chainnode={"collisionShape": shape, "collisionRadius": r,
                                "angleLimitRad": angle})
    if bone:
        con = types.SimpleNamespace(subtarget=bone)
        o.constraints = types.SimpleNamespace(get=lambda n: con if n == "BoneName" else None)
    return o


def chain(prefix, specs):
    """A node chain from [(shape, radius)], root first."""
    child = None
    for i in reversed(range(len(specs))):
        shape, r = specs[i]
        child = node(f"{prefix}_{i}", shape, r, [child] if child else [])
    return child


def group(name, nodes, a=0, b=0, exe=0):
    return Obj(name, "RE_CHAIN_CHAINGROUP", [nodes],
               re_chain_chaingroup={"clspFlags0": a, "clspFlags1": b, "rotationOrder": exe})


def settings(name, **kw):
    v = {"springLimitRate": 0.0, "springCalcType": "0", "springMaxVelocity": 0.0,
         "velocityLimit": 0.0, "shockAbsorptionRate": 0.0}
    v.update(kw)
    return Obj(name, "RE_CHAIN_CHAINSETTINGS", re_chain_chainsettings=v)


def run():
    _harness.setup(version=(4, 3, 0))
    for mod in ("pre_export_check", "pre_export_report", "re_hash", "weight_table",
                "chain_convert", "bone_correction"):
        _harness.load(f"mtk.core.{mod}", f"core/{mod}.py", "mtk.core")
    pp = _harness.load("mtk.core.pre_export_physics", "core/pre_export_physics.py", "mtk.core")
    cc = _harness.load("mtk.core.chain_convert", "core/chain_convert.py", "mtk.core")

    rec = cc.chain2_header("MHWS")
    header = Obj("HDR", "RE_CHAIN_HEADER", re_chain_header={**rec, "rotationOrder": 2})

    clean = group("G_clean", chain("c", [("0", 0.001), ("2", 0.02), ("1", 0.02)]), a=6)
    one_click = group("G_click", chain("k", [("1", 0.03)] * 3), a=-1)
    odd = group("G_odd", chain("o", [("1", 0.02), ("0", 0.01), ("2", 0.02)]), b=4, exe=3)
    objs = [header, settings("S_ok"),
            settings("S_bad", springLimitRate=0.5, springCalcType="2"),
            settings("S_guess", springMaxVelocity=20.0, velocityLimit=1.0,
                     shockAbsorptionRate=0.61),
            clean, one_click, odd]

    got = {(o.name, code) for o, code, _f in pp.value_problems(Col(objs), rec)}
    want = {
        ("S_bad", "spring_limit"), ("S_bad", "spring_calc"),
        ("S_guess", "guess_leftover"),
        ("G_click", "clsp_a_all"), ("G_click", "one_click_nodes"),
        ("G_odd", "clsp_b"), ("G_odd", "exe_order"),
        ("G_odd", "root_node"), ("G_odd", "none_radius"), ("G_odd", "last_capsule"),
    }
    assert got == want, (sorted(got - want), sorted(want - got))
    # one-click nodes report once, not again as root/None/capsule conventions
    assert not any(n == "G_click" and c in ("root_node", "none_radius") for n, c in got)
    assert {"spring_limit", "clsp_a_all", "exe_order"} <= pp.VALUE_ERRORS
    assert not {"spring_calc", "clsp_b", "one_click_nodes"} & pp.VALUE_ERRORS
    assert "guess_leftover" not in pp.VALUE_ERRORS
    assert "spring_cone" not in pp.VALUE_ERRORS and "spring_invalid" in pp.VALUE_ERRORS
    for rate, expected in [(0, []), (0.08, ["spring_cone"]), (1.5, ["spring_cone"]),
                           (-1, ["spring_invalid"]), (float("nan"), ["spring_invalid"]),
                           (float("inf"), ["spring_invalid"])]:
        col = Col([settings("S", springLimitRate=rate)])
        values = pp.value_problems(col, game="MHWS")
        assert [code for _, code, _ in values] == expected
        for obj, code, fields in values:
            assert pp.T(pp._VAL_KEYS[code]).format(obj=obj.name, **fields).startswith("设置")
    assert pp.value_problems(Col([settings("S", springLimitRate=0.1)]), game="RE9")[0][1] == "spring_limit"

    # header compared only when the game's values are given; enum strings match floats
    assert not any(c == "header" for _o, c, _f in pp.value_problems(Col(objs), rec))
    off = Obj("HDR", "RE_CHAIN_HEADER",
              re_chain_header={**rec, "calculateMode": "1", "rotationOrder": 9})
    hp = [f for o, c, f in pp.value_problems(Col([off]), rec) if c == "header"]
    assert len(hp) == 1 and "calculateMode 1" in hp[0]["fields"], hp
    assert not any(c == "header" for _o, c, _f in pp.value_problems(Col([off]), None))
    # DimFork names: the same values under restartDampingHoldIterations /
    # highFpsCalculateMode are not a header difference
    dim = Obj("HDR", "RE_CHAIN_HEADER", re_chain_header={
        k: v for k, v in rec.items() if k not in ("highFPSCalculateMode", "wilds_unkn1")})
    dim.re_chain_header.restartDampingHoldIterations = 2
    dim.re_chain_header.highFpsCalculateMode = "1"
    dim.re_chain_header.bl_rna = types.SimpleNamespace(properties={
        **{k: None for k in vars(dim.re_chain_header) if k != "bl_rna"}})
    assert not any(c == "header" for _o, c, _f in pp.value_problems(Col([dim]), rec)), \
        pp.value_problems(Col([dim]), rec)
    dim.re_chain_header.restartDampingHoldIterations = 1
    hp = [f for o, c, f in pp.value_problems(Col([dim]), rec) if c == "header"]
    assert len(hp) == 1 and "restartDampingHoldIterations 1" in hp[0]["fields"], hp

    # ── angle limit, zero-length segment, branch Exe Order, no collision, link collision
    class V(tuple):
        def __sub__(self, o):
            return V(a - b for a, b in zip(self, o))

        @property
        def length(self):
            return sum(c * c for c in self) ** 0.5

    class Bone:
        def __init__(self, name, head, parent=None):
            self.name, self.head_local, self.parent = name, V(head), parent

    bl = {}
    for name, head, parent in (("Root", (0, 0, 0), None), ("H0", (0, 0, 1), "Root"),
                               ("H1", (0, 0, 0.9), "H0"), ("H2", (0, 0, 0.9), "H1"),
                               ("B0", (0.1, 0, 0.9), "H1"), ("B1", (0.1, 0, 0.8), "B0")):
        bl[name] = Bone(name, head, bl.get(parent))
    arm = types.SimpleNamespace(data=types.SimpleNamespace(bones=bl))

    def bchain(prefix, bones, angles, shapes=None):
        child = None
        for i in reversed(range(len(bones))):
            sh = shapes[i] if shapes else ("0" if i == 0 else "1")
            child = node(f"{prefix}_{i}", sh, 0.001 if sh == "0" else 0.02,
                         [child] if child else [], angle=angles[i], bone=bones[i])
        return child

    trunk = group("T_hair", bchain("t", ["H0", "H1", "H2"], [0, 0.5, 0.0]), a=6, exe=1)
    branch = group("T_branch", bchain("b", ["B0", "B1"], [0, 0.5]), a=6, exe=1)
    bare = group("T_ear", bchain("e", ["B0", "B1"], [0, 0.5], ["0", "0"]), a=0, exe=2)
    hdr3 = Obj("HDR", "RE_CHAIN_HEADER", re_chain_header={"rotationOrder": 3, "defaultSettingIdx": 0})
    st = Obj("S0", "RE_CHAIN_CHAINSETTINGS", re_chain_chainsettings={
        "id": 0, "groupDefaultAttr": 8, "springLimitRate": 0.0, "springCalcType": "0",
        "springMaxVelocity": 0.0, "velocityLimit": 0.0, "shockAbsorptionRate": 0.0})
    lcol = Obj("L_COL", "RE_CHAIN_LINK_COLLISION", re_chain_chainlink_collision={"collisionRadius": 0.03})
    link = Obj("LINK_00", "RE_CHAIN_LINK", [lcol])
    got = {(o.name, c) for o, c, _f in pp.value_problems(
        Col([hdr3, st, trunk, branch, bare, link]), None, arm)}
    assert ("T_hair", "angle_limit") not in got       # 0 = no limit, set on purpose
    assert ("T_hair", "zero_segment") in got          # H1 and H2 share a head
    assert ("T_branch", "branch_exe") in got          # B0 hangs off H1, same Exe Order
    assert ("T_ear", "no_collision") in got
    bare.mtk_unity_no_colliders = "B1"
    assert not any(c == "no_collision" for _, c, _ in pp.value_problems(Col([bare]), None, arm))
    bare.mtk_unity_no_colliders = "Other"
    assert any(c == "no_collision" for _, c, _ in pp.value_problems(Col([bare]), None, arm))
    assert ("S0", "link_collision_off") in got
    assert "link_collision_off" in pp.VALUE_ERRORS and "angle_limit" not in pp.VALUE_ERRORS
    st.re_chain_chainsettings.groupDefaultAttr = 0x10000
    got2 = {c for _o, c, _f in pp.value_problems(Col([hdr3, st, link]), None, arm)}
    assert "link_collision_off" not in got2
    # no armature: the bone-position checks are skipped, the rest still run
    got3 = {c for _o, c, _f in pp.value_problems(Col([hdr3, st, trunk, branch]), None)}
    assert "zero_segment" not in got3 and "branch_exe" not in got3
    for o, code, fields in pp.value_problems(Col([hdr3, st, trunk, branch, bare, link]), None, arm):
        for lang in ("EN", "ZH"):
            _harness.sys.modules["mtk.core.i18n"].STRINGS[pp._VAL_KEYS[code]][lang].format(
                obj=o.name, **fields)

    # every code has a text key in the table, and the format fields fill it
    strings = _harness.sys.modules["mtk.core.i18n"].STRINGS
    for code, key in pp._VAL_KEYS.items():
        assert key in strings, key
    for o, code, fields in pp.value_problems(Col(objs + [off]), rec):
        for lang in ("EN", "ZH"):
            strings[pp._VAL_KEYS[code]][lang].format(obj=o.name, **fields)

    # the presets no longer seed GUESS leftovers
    import json, os
    data = json.load(open(os.path.join(_harness.ROOT, "assets/presets/physics/physics_presets.json"),
                          encoding="utf-8"))
    for name, t in data["types"].items():
        st = types.SimpleNamespace(**t["params"])
        assert not pp._guess_leftovers(st), (name, pp._guess_leftovers(st))
    assert data["types"]["body_jiggle"]["params"]["groupDefaultAttr"] == 0

    # Many objects with one problem share a line that still names the problem;
    # different problems never share one.
    table = _harness.sys.modules["mtk.core.i18n"].STRINGS
    many = [group(f"M{i}", chain(f"m{i}", [("0", 0.001), ("1", 0.02)]), a=-1, exe=3 + i % 2)
            for i in range(8)]
    few = group("F", chain("f", [("0", 0.001), ("1", 0.02)]), a=6, b=4)
    low = Obj("H", "RE_CHAIN_HEADER", re_chain_header={"rotationOrder": 0})
    p = types.SimpleNamespace(label="Body", mesh=None, chain=None)
    old_t = pp.T
    pp.T = lambda k: table[k]["ZH"]
    try:
        found = {f["key"][2]: f for f in pp._value_findings(p, Col([low, few] + many), None, "MHWS")}
    finally:
        pp.T = old_t
    assert set(found) == {"clsp_a_all", "exe_order", "clsp_b"}, found
    assert "CLSP Flags A 为 -1" in found["clsp_a_all"]["text"] and "等 8 个" in found["clsp_a_all"]["text"]
    assert "Exe Order 3 / 4" in found["exe_order"]["text"], found["exe_order"]["text"]
    assert found["clsp_b"]["key"] == ("val", "F", "clsp_b") and found["clsp_b"]["objects"] == ["F"]
    fixable = {n for _h, _l, ns in pp.exe_order_fixes(
        [types.SimpleNamespace(chain=Col([low, few] + many))]) for n in ns}
    assert set(found["exe_order"]["objects"]) <= fixable      # what the auto-fix filter asks
    for f in found.values():
        print("   ", f["text"])

    # exe_order_fixes: Last Exe Order raised to the highest group Exe Order
    def part(col):
        return types.SimpleNamespace(chain=col)

    def hdr(last):
        return Obj("H", "RE_CHAIN_HEADER", re_chain_header={"rotationOrder": last})

    h = hdr(0)
    g0 = group("G0", chain("a", [("0", 0.001)] * 2), exe=0)
    g2 = group("G2", chain("b", [("0", 0.001)] * 2), exe=2)
    g1 = group("G1", chain("d", [("0", 0.001)] * 2), exe=1)
    col = Col([h, g0, g2, g1])
    fx = pp.exe_order_fixes([part(col), part(col)])     # same collection twice: once
    assert len(fx) == 1, fx
    hpg, last, names = fx[0]
    assert hpg is h.re_chain_header and last == 2 and names == ["G1", "G2"], fx[0]
    assert not pp.exe_order_fixes([part(Col([hdr(2), g0, g2]))]), "already high enough"
    assert not pp.exe_order_fixes([part(Col([hdr(5), g0, g2]))]), "never lowered"
    assert not pp.exe_order_fixes([part(Col([hdr(0), g2], name="x.chain"))]),         ".chain: the header field is a rotation order"
    assert not pp.exe_order_fixes([part(None), part(Col([g2]))]), "no chain / no header"
    print("test_pre_export_chain2_values: PASS")


if __name__ == "__main__":
    run()
