"""过时材质的检测与修复 —— core.mdf_layouts。

与上游 RE Asset Library「Blender MDF Updater」的逐条对应在 Blender 里对拍
（见 docs/pre_export_check_plan.md §8）；这里测的是离线能测的部分：
diff 与 update 说的是同一件事（修完 diff 必为空）、用户设的值被保留、
新增项取原版默认值、上游那套数据类型猜法、贴图槽按原版顺序追加。
夹具一半是手写的最小布局，一半取自随插件发的真实快照。
"""

import random

import _harness


class _Coll(list):
    """Enough of a bpy CollectionProperty: add / remove / move / len / index."""

    def __init__(self, factory):
        super().__init__()
        self._factory = factory

    def add(self):
        item = self._factory()
        self.append(item)
        return item

    def remove(self, i):
        del self[i]

    def move(self, a, b):
        self.insert(b, self.pop(a))


class _Prop:
    def __init__(self, name="", padding=0, front=0):
        self.prop_name, self.padding, self.frontPadding = name, padding, front
        self.data_type, self.float_value, self.bool_value = "FLOAT", 0.0, False
        self.color_value, self.float_vector_value = None, None


class _Bind:
    def __init__(self, t="", p=""):
        self.textureType, self.path = t, p


class _Mmtrs:
    def __init__(self, s=""):
        self.indexString = s


class _MD:
    def __init__(self, props=(), binds=(), mmtrs=()):
        self.propertyList_items = _Coll(_Prop)
        self.textureBindingList_items = _Coll(_Bind)
        self.mmtrsData_items = _Coll(_Mmtrs)
        for p in props:
            self.propertyList_items.append(_Prop(*p))
        for b in binds:
            self.textureBindingList_items.append(_Bind(*b))
        for m in mmtrs:
            self.mmtrsData_items.append(_Mmtrs(m))


def _load():
    _harness.setup()
    _harness.load("mtk.core.re_hash", "core/re_hash.py", "mtk.core")
    return _harness.load("mtk.core.mdf_layouts", "core/mdf_layouts.py", "mtk.core")


def _sample(props, textures):
    return {"properties": [{"n": n, "p": p, "f": f, "v": v} for n, p, f, v in props],
            "textures": [{"t": t, "p": p} for t, p in textures]}


def handmade():
    ml = _load()
    sample = _sample(
        [("BaseColor", 0, 4, [1, 1, 1, 1]), ("UseDetail", 0, 0, [1.0]),
         ("Roughness", 12, 0, [0.5]), ("Tiling", 8, 0, [1.0, 2.0])],
        [("AlbedoMap", "systems/rendering/NullWhite.tex"), ("NormalMap", "systems/rendering/NullNormal.tex")])

    current = _MD([("BaseColor", 0, 4), ("UseDetail", 0, 0), ("Roughness", 12, 0), ("Tiling", 8, 0)],
                  [("AlbedoMap", "Art/a.tex"), ("NormalMap", "Art/n.tex")])
    assert ml.diff(current, sample) == [], "a current material reports nothing"

    md = _MD([("Roughness", 4, 0), ("BaseColor", 0, 0), ("Retired", 0, 0)],
             [("NormalMap", "Art/n.tex"), ("GoneMap", "Art/g.tex")])
    md.propertyList_items[0].float_value = 0.9       # the user's own value
    before = ml.diff(md, sample)
    assert before == [ml.PADDING, ml.PROPS, ml.TEXTURES], before
    changed, warnings = ml.update(md, sample)
    assert changed and warnings == []
    assert [p.prop_name for p in md.propertyList_items] == ["BaseColor", "UseDetail", "Roughness", "Tiling"]
    assert [p.padding for p in md.propertyList_items] == [0, 0, 12, 8]
    rough = md.propertyList_items[2]
    assert rough.float_value == 0.9, "values the user set survive"
    ud = md.propertyList_items[1]
    assert ud.data_type == "BOOL" and ud.bool_value is True, "upstream: Use* with one float -> BOOL"
    tiling = md.propertyList_items[3]
    assert tiling.data_type == "VEC4" and tiling.float_vector_value == (1.0, 2.0)
    assert [b.textureType for b in md.textureBindingList_items] == ["NormalMap", "AlbedoMap"]
    assert md.textureBindingList_items[0].path == "Art/n.tex", "an existing path is kept"
    assert md.textureBindingList_items[1].path == "systems/rendering/NullWhite.tex"
    assert ml.diff(md, sample) == [], "after update, diff is empty"
    print("  手写布局                       OK -> 补 / 删 / 重排 / padding；用户值保留；修后 diff 为空")

    # 只有顺序不对：报 ORDER，且带 mmtrs 索引时给出警告
    md = _MD([("UseDetail", 0, 0), ("BaseColor", 0, 4), ("Roughness", 12, 0), ("Tiling", 8, 0)],
             [("AlbedoMap", ""), ("NormalMap", "")], mmtrs=["1 2 3"])
    assert ml.diff(md, sample) == [ml.PADDING, ml.ORDER], ml.diff(md, sample)
    changed, warnings = ml.update(md, sample)
    assert changed and warnings == ["mmtrs"]
    print("  只有顺序不对                   OK -> ORDER；带 mmtrs 索引时警告")

    # 与某个少数派原版布局完全一致：不算过时（原版里 12/549 个着色器有第二种布局）
    alt_sample = dict(sample, alts=[{"props": [["BaseColor", 0, 4], ["Roughness", 12, 0]],
                                     "textures": ["AlbedoMap"], "count": 2}])
    md = _MD([("BaseColor", 0, 4), ("Roughness", 12, 0)], [("AlbedoMap", "Art/a.tex")])
    assert ml.diff(md, alt_sample) == [], "identical to a vanilla alternative"
    assert ml.diff(md, sample) != [], "but outdated against the main template alone"
    print("  少数派原版布局                 OK -> 与任一原版布局完全一致即不报")

    # 上游颜色猜法：4 个值 + 名字含 color、不含 rate
    for name, want in (("Emi_Color", "COLOR"), ("ColorRate", "VEC4"), ("isOn", "BOOL"), ("X", "FLOAT")):
        p = _Prop()
        ml._set_value(p, name, [1, 1, 1, 1] if want != "BOOL" and want != "FLOAT" else [1.0])
        assert p.data_type == want, (name, p.data_type)
    print("  上游的数据类型猜法             OK -> COLOR / VEC4 / BOOL / FLOAT")


def real_snapshot():
    ml = _load()
    snap = ml.snapshot('MHWS')
    assert snap and snap["game"] == "MHWILDS" and len(snap["layouts"]) > 400
    assert snap.get("template") == "most common vanilla layout", "baked by scripts/bake_mdf_layouts.py"
    assert ml.snapshot_label('MHWS').startswith("MHWILDS ")
    mmtr = 'Ace/Data/SpeedTree/DualHeightFieldTrail/DualHeightFieldTrailRTTWriter.mmtr'
    assert ml.sample_for('MHWS', mmtr) is snap["layouts"]["2348793566"], "hash key agrees with the baker"
    assert ml.sample_for('RE4', mmtr) is None, "no snapshot bundled -> nothing to compare against"

    rng = random.Random(7)
    rich = [v for v in snap["layouts"].values() if len(v["properties"]) >= 6 and len(v["textures"]) >= 3]
    tested = 0
    for sample in rng.sample(rich, 25):
        props = [(p["n"], p["p"], p["f"]) for p in sample["properties"]]
        rng.shuffle(props)
        props = props[1:] + [("RetiredParam", 0, 0)]
        props[0] = (props[0][0], props[0][1] + 16, props[0][2])
        texs = [(t["t"], t["p"]) for t in sample["textures"]][1:] + [("RetiredMap", "")]
        md = _MD(props, texs)
        assert ml.diff(md, sample), sample["name"]
        ml.update(md, sample)
        assert ml.diff(md, sample) == [], (sample["name"], ml.diff(md, sample))
        assert [p.prop_name for p in md.propertyList_items] == [p["n"] for p in sample["properties"]]
        tested += 1
    print("  真实快照                       OK -> %d 个着色器打乱后修回原版布局（快照 %s，共 %d 个）"
          % (tested, ml.snapshot_label('MHWS'), len(snap["layouts"])))


if __name__ == "__main__":
    handmade()
    real_snapshot()
    print("PASS")
