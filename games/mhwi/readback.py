"""快速制作（世界）：把刚导出的文件读回一个单独的场景，和工程逐部位核对。

读回的是游戏真正会用到的文件，所以丢掉的材质、物理或三角面在这里看得出来。正在做的
场景不动；再次查看时只清掉上一次读回的内容。
"""

import os
import struct

import bpy

from ...core.i18n import T
from ...core import mhwi_extended
from ...core import poll_msg
from ...core import quick_make as qm

#: 读回的场景和集合上的标记（quick_make.single_collection 会跳过带标记的集合）
KEY = qm.KEY_PREVIEW
_FACTS = (("bones", "mhwi.readback.bones"), ("tris", "mhwi.readback.tris"), ("chains", "mhwi.readback.chains"),
          ("nodes", "mhwi.readback.nodes"), ("colliders", "mhwi.readback.colliders"))


def exported_files(root, armor_id, parts, gender):
    """{部位: mod3 路径}；两种性别都导出时取女性的。"""
    out = {}
    for base, _dirs, names in os.walk(os.path.join(root, "nativePC")):
        steps = base.replace("\\", "/").split("/")
        if len(steps) < 4 or steps[-1] != "mod" or steps[-2] not in parts or steps[-3] != armor_id:
            continue
        sex = steps[-4][:1]
        if gender in ('M', 'F') and sex in "mf" and sex != gender.lower():
            continue
        for name in sorted(names):
            if name.lower().endswith(".mod3") and (steps[-2] not in out or sex == "f"):
                out[steps[-2]] = os.path.join(base, name)
    return out


def _is(ob, *types):
    return ob.get("~TYPE") in types or ob.get("TYPE") in types


def facts(objects):
    """一个部位的数量：骨骼、三角面、链、节点、碰撞体。"""
    meshes = [o for o in objects if o.type == 'MESH' and not str(o.get("~TYPE", "")).startswith("MHW_")]
    return {
        "bones": sum(len(o.data.bones) for o in objects if o.type == 'ARMATURE'),
        "tris": sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons),
        "chains": sum(_is(o, "MHW_CTC_CHAIN") for o in objects),
        "nodes": sum(_is(o, "MHW_CTC_NODE") for o in objects),
        "colliders": sum(_is(o, "MHW_CCL_CAPSULE", "MHW_CCL_SPHERE") for o in objects),
    }


def source_objects(col, with_physics):
    """工程里导出这个部位所用的对象。"""
    from .quick_make import _armature_in, ctc_collection
    objects = set(col.all_objects)
    arm = _armature_in(col)
    ctc = ctc_collection(arm) if with_physics else None
    if ctc is not None:
        objects.update(ctc.all_objects)
        objects.update(o for o in bpy.data.objects if _is(o, "MHW_CCL_CAPSULE", "MHW_CCL_SPHERE")
                       and any(getattr(c, "target", None) == arm
                               for q in (o, *o.children_recursive) for c in q.constraints))
    return objects


def clear():
    """删掉上一次读回的场景，以及只有它在用的东西。"""
    for scene in [s for s in bpy.data.scenes if s.get(KEY)]:
        if len(bpy.data.scenes) == 1:
            break
        objects, cols = list(scene.collection.all_objects), list(scene.collection.children_recursive)
        data = {o.data for o in objects if o.data is not None}
        mats = {s.material for o in objects for s in o.material_slots if s.material}
        for ob in objects:
            bpy.data.objects.remove(ob, do_unlink=True)
        for col in cols:
            bpy.data.collections.remove(col)
        bpy.data.scenes.remove(scene)
        bpy.data.batch_remove([item for item in (*data, *mats) if not item.users])


class MHWI_OT_Readback(bpy.types.Operator):
    bl_idname = "mhwi.readback"
    bl_label = "View Exported Files"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.readback.desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.addon(cls, 'mhw_mod3', 'import_mhw_mod3', "MHW Model Editor")

    def execute(self, context):
        from . import matcap_editor, extended_export
        from . import quick_make as q
        window = context.window
        if context.scene.get(KEY):                       # 已经在看读回的场景：回去
            home = context.scene.get(KEY + "_from")
            if home is None:
                self.report({'WARNING'}, T("mhwi.readback.no_source"))
                return {'CANCELLED'}
            window.scene = home
            return {'FINISHED'}
        home = context.scene
        _src, _ref, mesh_col = qm.converted_pair(self, context, q.PROFILE)
        if mesh_col is None:
            return {'CANCELLED'}
        ws, settings = home.mhwi_quick_ws, home.mhw_suite_settings
        parts = q.part_collections(mesh_col)
        armor = q._rank_armor(settings)
        root = qm.mod_folder(ws)
        files = exported_files(root, armor, set(parts), None if settings.mhwi_rank_tab == 'SP'
                               else settings.mhwi_gender) if root and armor else {}
        if not files:
            self.report({'WARNING'}, T("mhwi.readback.nothing"))
            return {'CANCELLED'}
        clear()
        matcap_editor.ensure()
        want = {p: facts(source_objects(parts[p], ws.bind_physics)) for p in files}
        view = bpy.data.scenes.new(T("mhwi.readback.scene").format(name=ws.mod_name.strip()))
        view[KEY], view[KEY + "_from"] = True, home
        window.scene = view
        problems = [T("mhwi.readback.part_missing").format(part=p) for p in parts if p not in files]
        for part, path in files.items():
            before = set(view.collection.all_objects)
            try:
                status = bpy.ops.mhw_mod3.import_mhw_mod3(
                    'EXEC_DEFAULT', directory=os.path.dirname(path) + os.sep,
                    files=[{"name": os.path.basename(path)}], clearScene=False, createCollections=True,
                    addNestedCollections=True, importBoundingBoxes=False, loadMrl3Data=True, loadMaterials=True,
                    loadPhysics=True, reloadCachedTextures=True)
            except RuntimeError as e:
                status = {str(e)}
            got = set(view.collection.all_objects) - before
            if 'FINISHED' not in status or not got:
                problems.append(T("mhwi.readback.failed").format(part=part))
                continue
            problems += self._compare(part, want[part], got, path, root,
                                      extended_export.is_extended(parts[part]))
        for col in view.collection.children_recursive:
            col[KEY] = True
        for ob in view.collection.all_objects:
            if ob.type != 'MESH' or str(ob.get("~TYPE", "")).startswith("MHW_"):
                ob.hide_set(True, view_layer=view.view_layers[0])
        for line in problems:
            self.report({'WARNING'}, line)
        if not problems:
            self.report({'INFO'}, T("mhwi.readback.ok").format(n=len(files)))
        return {'FINISHED'}

    @staticmethod
    def _compare(part, want, got, path, root=None, expected_extended=False):
        from . import extended_export
        out = []
        have = facts(got)
        try:
            if not expected_extended:
                with open(path, "rb") as f:
                    expected_extended = mhwi_extended.sections(f.read()) is not None
            if expected_extended:
                if root is None:
                    root = os.path.abspath(path)
                    for _ in range(7):  # nativePC/pl/f_equip/plNNN_NNNN/<part>/mod/file.mod3
                        root = os.path.dirname(root)
                head, counts, coverage = extended_export.verify_config(root, path, part)
                if have["colliders"] != counts[0]:
                    out.append(T("mhwi.readback.native_ccl").format(
                        part=part, got=have["colliders"], want=counts[0]))
                if coverage != want["colliders"] or want["colliders"] > mhwi_extended.DOMAIN_COLLIDERS:
                    out.append(T("mhwi.readback.domain_ccl").format(
                        part=part, counts="/".join(map(str, counts)), coverage=coverage, want=want["colliders"]))
                have.update(bones=head["joints"], chains=head["chains"], nodes=head["nodes"],
                            colliders=coverage)
        except (OSError, ValueError, IndexError, KeyError, OverflowError, struct.error) as err:
            out.append(T("mhwi.readback.profile_failed").format(part=part, err=extended_export.message(err)))
        for key, label in _FACTS:
            if expected_extended and key == "colliders":
                continue   # compared domain by domain above
            if have[key] != want[key]:
                out.append(T("mhwi.readback.differs").format(part=part, what=T(label), got=have[key], want=want[key]))
        named = {o.mhw_mrl3_material.materialName for o in got if _is(o, "MHW_MRL3_MATERIAL")}
        used = {o.name.split("__", 1)[1].split(".")[0] for o in got if o.type == 'MESH' and "__" in o.name}
        if used - named:
            out.append(T("mhwi.readback.materials").format(part=part, names=", ".join(sorted(used - named))))
        return out


classes = [MHWI_OT_Readback]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
