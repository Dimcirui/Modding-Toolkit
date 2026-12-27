"""扩骨部位的导出：骨骼超过 255 根、并在拆分时选了扩骨的部位。

照常用 MHW Model Editor 写出一份装得下的 .mod3（核心骨 + 退化到核心骨的权重），再把
放不下的骨骼、权重和物理链按 core/mhwi_extended.py 的格式接在后面。工程里的物体不动，
改的都是临时副本。
"""

import json
import os
import re
import shutil
import struct
import tempfile

import bpy
import numpy as np

from ...core import mhwi_extended as ext
from ...core import shapekey_export
from ...core.export_verify import checked
from ...core.i18n import T
from ...core.unity.physics_ctc import _editor

#: 骨架上的标记：拆分时用户选了扩骨
KEY = "mt_mhwi_extended"
_IDENTITY = "mt_source_vertex"
_MIN_WEIGHT = 0.001             # 导出器会丢掉更小的权重
_PATH = re.compile(r"pl/([fm])_equip/pl(\d{3})_(\d{4})/(body|arm|wst|leg)/mod/\1_\4\2_\3\.mod3")

#: 这一次批量导出里要告诉用户的话，和已经写过配置的部位
notes = []
_written = {}


def begin():
    notes.clear()
    _written.clear()


#: ExtendedError.key -> 说明；不在表里的是内部检查
_ERRORS = {
    "joints": "mhwi.extended.err_joints",
    "chains": "mhwi.extended.err_chains",
    "nodes": "mhwi.extended.err_nodes",
    "chain_nodes": "mhwi.extended.err_chain_nodes",
    "chain_bone": "mhwi.extended.err_chain_bone",
    "fixed_bones": "mhwi.extended.err_fixed_bones",
    "no_domain": "mhwi.extended.err_no_domain",
    "window": "mhwi.extended.err_window",
    "bone_name": "mhwi.extended.err_bone_name",
    "ctc_objects": "mhwi.extended.err_ctc_objects",
    "no_ctc": "mhwi.extended.err_no_ctc",
    "no_mrl3": "mhwi.extended.err_no_mrl3",
    "path": "mhwi.extended.err_path",
    "both_genders": "mhwi.extended.err_both_genders",
    "file_size": "mhwi.extended.err_file_size",
    "file_missing": "mhwi.extended.err_file_missing",
    "profile_mismatch": "mhwi.extended.err_profile_mismatch",
    "rollback": "mhwi.extended.err_rollback",
}


def armature_of(col):
    return next((o for o in col.all_objects if o.type == 'ARMATURE'), None) if col else None


def is_extended(col):
    """这个 mod3 集合要不要按扩骨导出。"""
    arm = armature_of(col)
    return arm is not None and bool(arm.get(KEY)) and len(arm.data.bones) > ext.CORE_LIMIT


def message(err):
    """ExtendedError -> 给用户看的话。"""
    if isinstance(err, ext.ExtendedError):
        key = _ERRORS.get(err.key)
        return T(key).format(**err.values) if key else T("mhwi.extended.err_internal").format(what=err)
    return str(err)


def _bone_id(name):
    m = re.fullmatch(r"MhBone_([0-9]{3})", name)
    ext.require(m is not None and int(m.group(1)) <= ext.LAST_FILE_ID, "bone_name", name=name)
    return int(m.group(1))


# ── 物理 ──────────────────────────────────────────────────────────

def _physics_bytes(col, folder, arm):
    """用本部位骨架校验整套链和碰撞体，内部扩骨编号只在分域后写入。"""
    functions, props, files = _editor("ctc.ctc_functions"), _editor("ctc.ctc_properties"), _editor("ctc.file_ctc")
    c_functions, c_props, c_files = _editor("ccl.ccl_functions"), _editor("ccl.ccl_properties"), _editor("ccl.file_ccl")
    errors, found = functions.checkCTCError(col.all_objects, {})
    c_errors, colliders = c_functions.checkCCLError(col.all_objects, {})
    bad = set(errors) | set(c_errors)
    ext.require(not bad, "ctc_objects", what=", ".join(sorted(bad)))
    # 同名的骨可以属于其他部位，必须校验实际约束目标。
    for ob in (*found["node"], *(q for o in colliders for q in (o, *o.children))):
        constraint = ob.constraints.get("BoneName")
        if constraint is not None:
            ext.require(constraint.target == arm and constraint.subtarget in arm.data.bones,
                        "chain_bone", name=constraint.subtarget)
            _bone_id(constraint.subtarget)

    def child(ob):
        return next((c for c in ob.children if c.get("~TYPE") == "MHW_CTC_NODE"), None)

    out = files.CTCFile()
    props.setCTCHeader(out.Header, found["header"])
    out.Header.ChainCount, out.Header.NodeCount = len(found["chain"]), len(found["node"])
    for ob in found["chain"]:
        chain, count, node = files.Chain(), 0, child(ob)
        props.setCTCChain(chain, ob)
        while node is not None:
            entry = files.Node()
            props.setCTCNode(entry, node)
            out.NodeList.append(entry)
            count, node = count + 1, child(node)
        chain.NodeCount = count
        out.ChainList.append(chain)
    ccl = c_files.CCLFile()
    ccl.Header.ColCount, ccl.Header.ColTotalOffset = len(colliders), len(colliders) * 64
    for ob in colliders:
        entry = c_files.Collision()
        c_props.setCCLCollision(entry, ob)
        ccl.CollisionList.append(entry)
    paths = os.path.join(folder, "part.ctc"), os.path.join(folder, "part.ccl")
    files.writeCTCFile(out, paths[0])
    c_files.writeCCLFile(ccl, paths[1])
    return _read(paths[0]), _read(paths[1])


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _nearness(arm, chains, ccl):
    """碰撞体到一组链的最近距离（厘米）。"""
    from ...core import rest_clearance
    heads = {_bone_id(b.name): b for b in arm.data.bones}

    def at(bone, point=(0.0, 0.0, 0.0)):
        m = np.array(heads[bone].matrix_local)
        return m[:3, 3] * 100.0 + m[:3, :3] @ np.array(point)
    capsules = []
    for item in ext.split_ccl(ccl)[1]:
        a, b = ext.collider_ids(item)
        start, end = struct.unpack_from("<3f", item, 16), struct.unpack_from("<3f", item, 32)
        start = at(a, start)
        capsules.append((start, at(b, end) if item[8] else start, struct.unpack_from("<f", item, 44)[0]))

    def near(k, group):
        a, b, r = capsules[k]
        points = (at(i) for j in group for i in chains[j])
        return min(float(rest_clearance._axis_distance(p, p, a, b)) for p in points) - r
    return near


# ── 权重 ──────────────────────────────────────────────────────────

class _Skin:
    """一个部位全部网格的权重，按源顶点排成一行一个。"""

    def __init__(self, meshes):
        self.meshes, self.first, self.names = meshes, {}, []
        total = sum(len(o.data.vertices) for o in meshes)
        self.ids = np.zeros((total, 8), "i4")
        self.weights = np.zeros((total, 8), "f8")
        self.count = np.zeros(total, "i4")
        at = 0
        for ob in meshes:
            self.first[ob] = at
            bone = {g.index: _bone_id(g.name) for g in ob.vertex_groups if g.name in ob["_bones"]}
            for v in ob.data.vertices:
                rows = sorted(((g.weight, bone[g.group]) for g in v.groups
                               if g.weight >= _MIN_WEIGHT and g.group in bone), reverse=True)
                self.count[at] = len(rows)
                for k, (w, i) in enumerate(rows[:8]):
                    self.ids[at, k], self.weights[at, k] = i, w
                at += 1

    def mass(self):
        out = {}
        for i, w in zip(*(a[self.weights > 0] for a in (self.ids, self.weights))):
            out[int(i)] = out.get(int(i), 0.0) + float(w)
        return out


# ── 临时副本 ──────────────────────────────────────────────────────

class _Copies:
    """*col* 的临时副本：骨架只留核心骨，网格只留一套 UV、没有顶点色。"""

    def __init__(self, col):
        self.objects, self.collections, self.data = [], [], []
        self.source = armature_of(col)
        self.dropped = set()
        self.arm = self._copy(self.source)
        self.arm.data.pose_position = 'REST'
        self.top = self._tree(col, bpy.context.scene.collection)
        self.meshes = [o for o in self.objects if o.type == 'MESH']
        names = {b.name for b in self.source.data.bones}
        for ob in self.meshes:
            ob["_bones"] = {g.name: 1 for g in ob.vertex_groups if g.name in names}
            for m in ob.modifiers:
                if m.type == 'ARMATURE':
                    m.object = self.arm
            uv = ob.data.uv_layers
            if len(uv) > 1 or len(ob.data.color_attributes):
                self.dropped.add(ob.name)
            while len(uv) > 1:
                uv.remove(uv[-1])
            for name in [a.name for a in ob.data.color_attributes]:
                ob.data.color_attributes.remove(ob.data.color_attributes[name])

    def _copy(self, ob):
        new = ob.copy()
        new.data = ob.data.copy()
        self.objects.append(new)
        self.data.append(new.data)
        return new

    def _tree(self, col, parent):
        new = bpy.data.collections.new(col.name)
        for k, v in col.items():
            if isinstance(v, (str, int, float)):
                new[k] = v
        parent.children.link(new)
        self.collections.append(new)
        for ob in col.objects:
            if ob is self.source:
                new.objects.link(self.arm)
            elif ob.type == 'MESH':
                new.objects.link(self._copy(ob))
        for child in col.children:
            self._tree(child, new)
        return new

    def keep_core(self, plan):
        """骨架去掉扩展骨并换成文件里的编号；网格的顶点组跟着改。"""
        core = {f"MhBone_{i:03d}": f"MhBone_{plan.new_id[i]:03d}" for i in plan.core}
        # 骨架改名会连带改顶点组，所以先断开、最后再接上
        for ob in self.meshes:
            for m in ob.modifiers:
                if m.type == 'ARMATURE':
                    m.object = None
            if ob.parent is self.arm:
                ob.parent = None
        view = bpy.context.view_layer
        previous = view.objects.active
        view.objects.active = self.arm
        self.arm.hide_set(False)
        bpy.ops.object.mode_set(mode='EDIT')
        bones = self.arm.data.edit_bones
        for b in [b for b in bones if b.name not in core]:
            bones.remove(b)
        moved = {old: new for old, new in core.items() if old != new}
        for old in moved:
            bones[old].name = "_" + old
        for old, new in moved.items():
            bones["_" + old].name = new
        bpy.ops.object.mode_set(mode='OBJECT')
        view.objects.active = previous
        for ob in self.meshes:
            for g in [g for g in ob.vertex_groups if g.name in moved]:
                g.name = "_" + g.name
            for g in [g for g in ob.vertex_groups if g.name[1:] in moved]:
                g.name = moved[g.name[1:]]
            for m in ob.modifiers:
                if m.type == 'ARMATURE':
                    m.object = self.arm

    def pin(self, skin, need, stand_in, plan):
        """*need* 的顶点全部权重给替代的核心骨。"""
        extended = {f"MhBone_{i:03d}" for i in plan.extended}
        for ob in self.meshes:
            first = skin.first[ob]
            rows = np.nonzero(need[first:first + len(ob.data.vertices)])[0]
            for g in [g for g in ob.vertex_groups if g.name in extended]:
                ob.vertex_groups.remove(g)
            if not len(rows):
                continue
            verts = rows.tolist()
            for g in ob.vertex_groups:
                g.remove(verts)
            for bone in np.unique(stand_in[first + rows]).tolist():
                name = f"MhBone_{bone:03d}"
                group = ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
                group.add(rows[stand_in[first + rows] == bone].tolist(), 1.0, 'REPLACE')

    def number(self, skin):
        """把源顶点的序号写进顶点色：每个通道 6 位，留出取整的余量。"""
        for ob in self.meshes:
            loops = np.empty(len(ob.data.loops), "i4")
            ob.data.loops.foreach_get("vertex_index", loops)
            index = loops + skin.first[ob]
            values = np.stack([(index >> (6 * k)) & 63 for k in range(4)], axis=1) * 4 + 2
            layer = ob.data.color_attributes.new(_IDENTITY, 'BYTE_COLOR', 'CORNER')
            layer.data.foreach_set("color_srgb", (values / 255.0).astype("f4").ravel())

    def close(self):
        for ob in self.objects:
            bpy.data.objects.remove(ob, do_unlink=True)
        for col in reversed(self.collections):
            bpy.data.collections.remove(col)
        for data in self.data:
            if not data.users:
                (bpy.data.armatures if isinstance(data, bpy.types.Armature) else bpy.data.meshes).remove(data)


def _export_mod3(col, path):
    from .batch_export import MOD3_EXPORT_SETTINGS
    panel = bpy.context.scene.mhw_mod3_toolpanel
    previous = panel.exportMod3Collection
    try:
        panel.exportMod3Collection = col
        checked(path, lambda: bpy.ops.mhw_mod3.export_mhw_mod3(
            filepath=path, **MOD3_EXPORT_SETTINGS, **shapekey_export.export_kwargs()))
    finally:
        panel.exportMod3Collection = previous
    return ext.Carrier(_read(path))


def _source_rows(carrier, numbered, total):
    """文件里每个顶点来自哪个源顶点。"""
    ext.require(numbered.vertices == carrier.vertices, "carrier", at="_source_rows 1")
    wide, narrow = numbered.stream(ext.VERTEX + 4), carrier.stream(ext.VERTEX)
    # 位置和 UV；法向、切线每次算出来末位可能不同
    ext.require(all(np.array_equal(wide[:, a:b], narrow[:, a:b]) for a, b in ((0, 12), (20, 24))),
                "carrier", at="_source_rows 2")
    colour = wide[:, ext.VERTEX:]
    ext.require((colour & 3 == 2).all(), "carrier", at="_source_rows 3")
    rows = sum((colour[:, k].astype("i4") >> 2) << (6 * k) for k in range(4))
    ext.require(rows.max() < total, "carrier", at="_source_rows 4")
    return rows


# ── 骨骼表 ────────────────────────────────────────────────────────

def _joint_table(arm, plan, carrier):
    """((骨骼行, 局部矩阵, 逆绑定矩阵), 父级, 镜像)，核心骨在前，次序同文件。"""
    functions = _editor("mod3.mod3_functions")
    skeleton = _editor("mod3.file_mod3").Skeleton()
    clone, index = functions.parseArmatureData(skeleton, arm, {})
    if clone is not None and not clone.users:
        bpy.data.armatures.remove(clone)
    ids = {k: _bone_id(name) for name, k in index.items()}
    rows, local, world = carrier.rows()
    order = [struct.unpack_from("<H", r)[0] for r in rows] + [plan.new_id[i] for i in plan.extended]
    joint = {i: k for k, i in enumerate(order)}
    ext.require(len(joint) == len(ids) and {plan.new_id[i] for i in plan.core} == set(order[:carrier.bones]),
                "carrier", at="_joint_table 1")
    parents, mirror = [ext.NONE] * len(order), [ext.NONE] * len(order)
    extra = {}
    for k, i in ids.items():
        info = skeleton.boneInfoList[k]
        at = joint[plan.new_id[i]]
        up, twin = info.boneParent, info.boneSymmetry
        bone = arm.data.bones[k]
        # 255 在编辑器里表示没有，但第 255 根骨也是 255
        parents[at] = ext.NONE if bone.parent is None else joint[plan.new_id[ids[up]]]
        mirror[at] = ext.NONE if twin == 255 and k != 255 else joint[plan.new_id[ids[twin]]]
        mats = [np.array(m[k], "<f4") for m in (skeleton.localMatList, skeleton.worldMatList)]
        if at < carrier.bones:
            ext.require(all(np.allclose(np.frombuffer(file[at], "<f4").reshape(4, 4), m, atol=5e-4)
                            for file, m in zip((local, world), mats)), "carrier", at="_joint_table 2")
        else:
            p = info.bonePos
            extra[at] = (struct.pack("<H2B5f", plan.new_id[i], min(parents[at], 255), min(mirror[at], 255),
                                     info.boneUnkn, info.boneLength, p.x, p.y, p.z), *(m.tobytes() for m in mats))
    for at in range(carrier.bones, len(order)):
        for column, value in zip((rows, local, world), extra[at]):
            column.append(value)
    return (rows, local, world), parents, mirror, joint


# ── 入口 ──────────────────────────────────────────────────────────

def config_path(natives_root, part):
    return os.path.join(natives_root, "nativePC", "plugins", ext.RUNTIME, f"{part}.json")


def _model(natives_root, filepath):
    return os.path.relpath(filepath, os.path.join(natives_root, "nativePC")).replace(os.sep, "/")


def forget(natives_root, filepath, part):
    """这个部位改回普通导出时，删掉之前为同一个模型写的配置。"""
    path = config_path(natives_root, part)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    if data.get("model") == _model(natives_root, filepath) and data.get("runtime") == ext.RUNTIME:
        os.remove(path)


def export_model(context, filepath, mod3_name, ctc_name):
    """写出 .mod3 / .ctc / .ccl。返回给用户看的话。"""
    col, ctc_col = bpy.data.collections.get(mod3_name), bpy.data.collections.get(ctc_name or "")
    ext.require(ctc_col is not None, "no_ctc")
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    arm = armature_of(col)
    ids = [_bone_id(b.name) for b in arm.data.bones]
    ordered = [_bone_id(b.name) for root in arm.data.bones if root.parent is None
               for b in (root, *root.children_recursive)]
    parents = {_bone_id(b.name): _bone_id(b.parent.name) if b.parent else None for b in arm.data.bones}
    with tempfile.TemporaryDirectory() as folder:
        ctc, ccl = _physics_bytes(ctc_col, folder, arm)
        chains = [[ext.node_id(n) for n in nodes] for _c, nodes in ext.split_ctc(ctc)[1]]
        anchors = {i for item in ext.split_ccl(ccl)[1] for i in ext.collider_ids(item)}
        missing = (anchors | {i for c in chains for i in c}) - set(ids)
        ext.require(not missing, "chain_bone", name=min(missing, default=""))
        with shapekey_export.filtered(mod3_name):
            copies = _Copies(col)
        try:
            skin = _Skin(copies.meshes)
            plan = ext.layout(ordered, parents, chains, skin.mass(), anchors)
            phys = ext.physics(plan, ctc, ccl, _nearness(arm, chains, ccl))
            far = np.isin(skin.ids, plan.extended) & (skin.weights > 0)
            need = far.any(axis=1) | (skin.count > 4)
            table = np.zeros(max(ids) + 1, "i4")
            for i in ids:
                table[i] = plan.fallback[i]
            stand_in = table[skin.ids[np.arange(len(need)), skin.weights.argmax(axis=1)]]
            # 先去掉扩展骨的权重再换编号：核心骨的新编号可能正是某根扩展骨原来的
            copies.pin(skin, need, stand_in, plan)
            copies.keep_core(plan)
            context.view_layer.update()
            carrier = _export_mod3(copies.top, os.path.join(folder, "part.mod3"))
            copies.number(skin)
            context.view_layer.update()
            numbered = _export_mod3(copies.top, os.path.join(folder, "numbered.mod3"))
            source = _source_rows(carrier, numbered, len(need))
        finally:
            copies.close()
        bones, up, mirror, joint = _joint_table(arm, plan, carrier)
        joint_of = np.zeros(max(ids) + 1, "i4")
        for i in ids:
            joint_of[i] = joint[plan.new_id[i]]
        rows, mask = ext.skin(carrier, source, joint_of[skin.ids], ext.quantise(skin.weights), need,
                              joint_of[stand_in])
        blob = ext.attach(carrier, bones, up, mirror, phys, rows, mask)
    ext.inspect(blob, phys["ctc"], phys["ccl"])
    stem = os.path.splitext(filepath)[0]
    _write(filepath, blob)
    _write(stem + ".ctc", phys["ctc"])
    _write(stem + ".ccl", phys["ccl"])
    out = [T("mhwi.extended.done").format(core=len(plan.core), extra=len(plan.extended))]
    if copies.dropped:
        out.append(T("mhwi.extended.one_uv").format(n=len(copies.dropped)))
    if phys["ground"]:
        out.append(T("mhwi.extended.no_ground").format(n=phys["ground"]))
    if phys["far"]:
        out.append(T("mhwi.extended.colliders").format(n=phys["far"], cap=ext.DOMAIN_COLLIDERS))
    return out


_KINDS = ("mod3", "mrl3", "ctc", "ccl")


def _profile(natives_root, filepath, part):
    model = _model(natives_root, filepath)
    match = _PATH.fullmatch(model)
    ext.require(match is not None and match[4] == part, "path")
    stem = os.path.splitext(filepath)[0]
    files = {}
    for kind in _KINDS:
        path = f"{stem}.{kind}"
        ext.require(os.path.isfile(path) and os.path.getsize(path) > 0, "file_missing", kind=kind)
        files[kind] = _read(path)
    details = {}
    stats = ext.inspect(files["mod3"], files["ctc"], files["ccl"], details=details)
    return ext.config(model, files, stats), details


def write_config(natives_root, filepath, part):
    """四个文件都定稿之后写配置；之后再改任何一个，运行库都不会认。"""
    text, _ = _profile(natives_root, filepath, part)
    _write(config_path(natives_root, part), text.encode("utf-8"))


def verify_config(natives_root, filepath, part):
    """Check the actual on-disk model, sidecars, path and runtime identity."""
    expected, details = _profile(natives_root, filepath, part)
    try:
        with open(config_path(natives_root, part), encoding="utf-8-sig") as stream:
            actual = json.load(stream)
    except (OSError, ValueError) as err:
        raise ext.ExtendedError("profile_mismatch", part=part) from err
    for field, value in json.loads(expected).items():
        ext.require(isinstance(actual, dict) and actual.get(field) == value,
                    "profile_mismatch", part=part)
    return details["header"], details["counts"], details["coverage"]


def _commit_part(stage, root, model, part):
    """Replace the config last. Restore any replaced files on a failed write."""
    paths = [os.path.splitext(model)[0] + "." + k for k in _KINDS]
    paths.append(os.path.relpath(config_path(stage, part), stage))
    backup = tempfile.mkdtemp(prefix=".mhwi-restore-", dir=root)
    changed = []
    try:
        for name in paths:
            target = os.path.join(root, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            saved = None
            if os.path.isfile(target):
                saved = os.path.join(backup, os.path.basename(name))
                shutil.copy2(target, saved)
            os.replace(os.path.join(stage, name), target)
            changed.append((target, saved))
        verify_config(root, os.path.join(root, model), part)
    except BaseException:
        failed = False
        for target, saved in reversed(changed):
            try:
                if saved is None:
                    os.remove(target)
                else:
                    os.replace(saved, target)
            except OSError:
                failed = True
        if failed:
            raise ext.ExtendedError("rollback", folder=backup)
        shutil.rmtree(backup, ignore_errors=True)
        raise
    shutil.rmtree(backup, ignore_errors=True)


def export_part(context, natives_root, filepath, part, mod3, mrl3, ctc, export_mrl3):
    """一个扩骨部位的四个文件和配置。*mod3* / *mrl3* / *ctc* 是集合名。"""
    model = _model(natives_root, filepath)
    ext.require(_PATH.fullmatch(model) is not None, "path")
    ext.require(mrl3 in bpy.data.collections, "no_mrl3")
    # 每个部位只有一份配置，两种性别不能都用扩骨
    ext.require(_written.setdefault(part, model) == model, "both_genders")
    relative = os.path.join("nativePC", model)
    with tempfile.TemporaryDirectory(prefix=".mhwi-stage-", dir=natives_root) as stage:
        target = os.path.join(stage, relative)
        lines = export_model(context, target, mod3, ctc)
        export_mrl3(os.path.splitext(target)[0] + ".mrl3", mrl3)
        write_config(stage, target, part)
        _commit_part(stage, natives_root, relative, part)
    notes.extend(f"{part}: {line}" for line in lines)
