"""The "Import Reference Model" button: bring in a vanilla body, optionally simplified.

Modelled on Modder Batch Tool's MHWilds import, which offers exactly two switches --
merge facial bones, convert to T-pose -- and which ``mhws.preprocess_model`` already
copies internally as steps 3a-3c.  This exposes the same thing as a standalone button
for every game, plus a third switch for auxiliary bones, and picks the character where
a game ships more than one (RE4R has Leon / Ada / Ashley, RE9 has Leon / Grace).
FBX bodies get one more switch, "create mesh collection", to stand in for the
``.mesh`` collection RE Mesh Editor's importer used to make for them.

Order is not arbitrary.  Merges run **before** the T-pose conversion: T-posing rewrites
rest orientations, and doing it first would mean the merge -- which walks the parent
chain -- runs on a rig whose helper bones have already been swung.  MBT sequences it
the same way.

What each game supports comes from ``core/ref_model.py``; the options a game cannot do
are drawn disabled with the reason, rather than silently ignored.
"""

import os

import bpy

from . import ref_model, ref_skeleton, shared_ref_mesh, weight_utils
from .i18n import T
from .re_mesh_compat import call_re_mesh_op, re_mesh_op_available

_enum_cache = {}


def _cached(key, items):
    cache = _enum_cache.setdefault(key, [])
    cache.clear()
    cache.extend(items)
    return cache


def _model_items(self, context):
    """Cached **per game**: one shared cache list would be refilled with another
    game's models while Blender still points at it."""
    game = self.source_game or ""
    entries = ref_model.MODELS.get(game, ())
    items = [(ident, T(label) if label else ident.capitalize(), "", i)
             for i, (ident, label, _kind, _payload) in enumerate(entries)]
    if not items:
        items = [("NONE", "-", "", 0)]
    return _cached("model:" + game, items)


def _entry(game, ident):
    for e in ref_model.MODELS.get(game, ()):
        if e[0] == ident:
            return e
    return None


def _repo_path(rel):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, rel.replace("/", os.sep))


def _op_available(op_id):
    """Probe an operator with ``dir()``, since attribute access on ``bpy.ops`` is
    lazy and answers True for anything -- the trap ``ui/game_sections.py``'s GUARDS
    and ``core/re_mesh_compat.py`` both document."""
    category, _, name = op_id.partition(".")
    ns = getattr(bpy.ops, category, None)
    try:
        return ns is not None and name in dir(ns)
    except Exception:
        return False


#: MHW Model Editor's MOD3 importer, which reads the bundled MHWI bodies.
_MOD3_IMPORT_OP = "mhw_mod3.import_mhw_mod3"


def _shared_available(game, subdir, filename):
    """原版 FBX 缺失时能否由共享网格代替：要有该角色的静止表、共享网格与两边的映射。"""
    shared = os.path.join(ref_skeleton.get_reference_skeleton_dir(shared_ref_mesh.SHARED_SUBDIR),
                          shared_ref_mesh.SHARED_FILE)
    return (os.path.isfile(shared)
            and os.path.isfile(ref_skeleton.rest_path(subdir, filename))
            and bool(shared_ref_mesh.mapping(game))
            and bool(shared_ref_mesh.mapping(shared_ref_mesh.SHARED_CODE)))


def _uses_shared_mesh(game, ident):
    """导入会走共享网格：原版 FBX 不在、可以由共享网格代替。"""
    entry = _entry(game, ident)
    if entry is None or entry[2] != "fbx":
        return False
    subdir, filename = entry[3]
    path = os.path.join(ref_skeleton.get_reference_skeleton_dir(subdir), filename)
    return not os.path.isfile(path) and _shared_available(game, subdir, filename)


def model_available(game, ident):
    """(ok, i18n reason key) -- can this model be imported right now?"""
    entry = _entry(game, ident)
    if entry is None:
        return False, "core.ref_model_ops.no_model"
    _ident, _label, kind, payload = entry
    if kind == "fbx":
        subdir, filename = payload
        path = os.path.join(ref_skeleton.get_reference_skeleton_dir(subdir), filename)
        if os.path.isfile(path) or _shared_available(game, subdir, filename):
            return True, None
        return False, "core.ref_model_ops.file_missing"
    if kind == "remesh":
        if not os.path.isfile(_repo_path(payload)):
            return False, "core.ref_model_ops.file_missing"
        if not re_mesh_op_available("importfile"):
            return False, "ui.main_panel.label_need_re_mesh_editor"
        return True, None
    if kind == "mod3":
        if not os.path.isfile(_repo_path(payload)):
            return False, "core.ref_model_ops.file_missing"
        if not _op_available(_MOD3_IMPORT_OP):
            return False, "ui.main_panel.label_need_mhw_model_editor"
        return True, None
    if kind == "mbt":
        return (True, None) if _op_available(payload) else (False, "core.ref_model_ops.need_mbt")
    return False, "core.ref_model_ops.no_model"


def import_model(game, ident):
    """Import the model and return the armature object, or None.

    The FBX path deliberately does **not** go through
    ``ref_skeleton.import_reference_armature``: that one keeps the armature and
    throws the rest away, which is right for a skeleton used as a measuring stick and
    wrong here -- this button imports a *model*, and the body mesh is most of the
    point.  It is also what the merges act on: without the mesh there are no vertex
    groups, so merging bones would just delete them.
    """
    entry = _entry(game, ident)
    if entry is None:
        return None
    _ident, _label, kind, payload = entry

    before = set(bpy.data.objects)
    if kind == "fbx":
        subdir, filename = payload
        path = os.path.join(ref_skeleton.get_reference_skeleton_dir(subdir), filename)
        if not os.path.isfile(path):
            # 原版 FBX 不在（参考模型包没装）：荒野女体网格配该角色的静止表骨架
            return shared_ref_mesh.build_model(game, filename, subdir)
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.import_scene.fbx(filepath=path, use_custom_props=True,
                                 force_connect_children=False)
        made = [o for o in bpy.data.objects if o not in before]
        return next((o for o in made if o.type == 'ARMATURE'), None)

    if kind == "remesh":
        path = _repo_path(payload)
        call_re_mesh_op('importfile', 'EXEC_DEFAULT',
                        directory=os.path.dirname(path) + os.sep,
                        files=[{"name": os.path.basename(path)}],
                        loadMaterials=False)
    elif kind == "mod3":
        path = _repo_path(payload)
        if not os.path.isfile(path):
            return None
        # directory + files, not filepath: the importer iterates self.files, so a
        # filepath on its own imports nothing and still reports success -- the same
        # reason the remesh branch above is written this way.
        # clearScene stays off: this button adds a reference next to whatever the
        # user is working on, it does not take the file over.
        # Materials off, like the remesh branch: a reference body is imported to
        # measure and rig against, and leaving them on makes the importer warn about
        # the .mrl3 that deliberately is not shipped beside it.
        bpy.ops.mhw_mod3.import_mhw_mod3(
            'EXEC_DEFAULT',
            directory=os.path.dirname(path) + os.sep,
            files=[{"name": os.path.basename(path)}],
            clearScene=False, loadMrl3Data=False, loadMaterials=False)
    elif kind == "mbt":
        category, _, name = payload.partition(".")
        getattr(getattr(bpy.ops, category), name)('EXEC_DEFAULT')
    else:
        return None
    made = [o for o in bpy.data.objects if o not in before]
    return next((o for o in made if o.type == 'ARMATURE'), None)


def _is_fbx_model(game, ident):
    entry = _entry(game, ident)
    return entry is not None and entry[2] == "fbx"


def move_into_mesh_collection(objects, name):
    """Create an RE Mesh collection called *name* and move *objects* into it.

    The FBX bodies need this and the others do not: RE Mesh Editor's own importer
    already puts what it reads into a ``.mesh`` collection, which is where these
    bodies used to come from before they were bundled as FBX.  Without it the
    imported body sits loose in the active collection, and every RE Mesh Editor
    tool that asks for a mesh collection (the exporter, the MDF panel) cannot see it.

    The collection is made by RE Mesh Editor's ``create_mesh_collection`` rather
    than by hand, so its ``~TYPE`` tag and colour are whatever that addon writes
    today.  Returns the collection, or None when the operator is not registered.
    """
    if not re_mesh_op_available("create_mesh_collection"):
        return None
    before = set(bpy.data.collections)
    call_re_mesh_op("create_mesh_collection", 'EXEC_DEFAULT',
                    collectionName=name, lodCount=1)
    made = [c for c in bpy.data.collections if c not in before]
    if not made:
        return None
    col = made[0]
    for obj in objects:
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        col.objects.link(obj)
    return col


def _parents(arm_obj):
    return {b.name: (b.parent.name if b.parent else None) for b in arm_obj.data.bones}


def _mhws_facial_list():
    """MHWilds' facial bones, borrowed from the operator that already lists them.

    Lazy import for the same reason ``mesh_port_ops`` borrows the helper tables:
    ``core`` sits below ``games``, and this one list is not worth a second copy that
    can drift.
    """
    try:
        from ..games.mhws.operators import _MHWS_FACIAL_MERGE_BONES
    except Exception:
        return ()
    return _MHWS_FACIAL_MERGE_BONES


def apply_merges(arm_obj, game, merge_facial, merge_aux):
    """Run the requested merges.  Returns ``(facial_merged, aux_merged)``."""
    mhws_list = _mhws_facial_list() if game == "MHWS" else ()
    done = [0, 0]

    # Facial first: the auxiliary set is computed against the rig as it stands, and
    # collapsing the face first keeps that set from containing bones that no longer
    # exist by the time it runs.
    if merge_facial:
        parents = _parents(arm_obj)
        pairs = ref_model.plan_merges(
            parents, ref_model.facial_doomed(game, parents, mhws_list))
        if pairs:
            weight_utils.merge_weights_and_delete_bones(arm_obj, pairs)
        done[0] = len(pairs)

    if merge_aux:
        parents = _parents(arm_obj)
        doomed = ref_model.aux_doomed(game, parents, mhws_list)
        if doomed:
            pairs = ref_model.plan_merges(parents, doomed)
            if pairs:
                weight_utils.merge_weights_and_delete_bones(arm_obj, pairs)
            done[1] = len(pairs)
    return tuple(done)


class MODDER_OT_ImportReferenceModel(bpy.types.Operator):
    bl_idname = "modder.import_reference_model"
    bl_label = "Import Reference Model"
    #: 'UNDO' is required, not optional.  Without it this operator pushes no undo
    #: step at all -- the FBX importer and the other operators it calls are nested
    #: Python calls, and Blender suppresses undo pushes for those -- so the imported
    #: objects never enter the undo stack, and the next Ctrl+Z crashes Blender
    #: (EXCEPTION_ACCESS_VIOLATION in outliner_draw_tree_element, reproduced on 5.1
    #: with every option combination, the bare FBX import included).
    bl_options = {'REGISTER', 'UNDO'}

    source_game: bpy.props.StringProperty(options={'HIDDEN'})
    model: bpy.props.EnumProperty(name="Model", items=_model_items)
    to_tpose: bpy.props.BoolProperty(name="To T-Pose", default=True)
    merge_facial: bpy.props.BoolProperty(name="Merge Facial Bones", default=True)
    merge_aux: bpy.props.BoolProperty(name="Merge Auxiliary Bones", default=False)
    mesh_collection: bpy.props.BoolProperty(name="Create Mesh Collection", default=True)

    @classmethod
    def description(cls, context, properties):
        return T("core.ref_model_ops.desc")

    def invoke(self, context, event):
        # Blender remembers an operator's last-used property values, and this one is
        # shared by five sections whose model lists have nothing in common.  Opening
        # RE4R's dialog (model="leon") and then MHWilds' left "leon" in place, which
        # matches no MHWilds entry -- the dialog then reported "no reference model
        # registered" for a game that plainly has one.  Reset to this game's first
        # model whenever the carried-over value does not belong to it.
        self.model = self._valid_model()
        return context.window_manager.invoke_props_dialog(self, width=380)

    def _valid_model(self):
        """The chosen model if this game has it, else its first one."""
        entries = ref_model.MODELS.get(self.source_game, ())
        idents = [e[0] for e in entries]
        try:
            current = self.model
        except (TypeError, ValueError):
            current = None
        if current in idents:
            return current
        return idents[0] if idents else "NONE"

    def draw(self, context):
        layout = self.layout
        game = self.source_game
        if len(ref_model.MODELS.get(game, ())) > 1:
            layout.prop(self, "model", text=T("core.ref_model_ops.model"))

        if game not in ref_model.OPTIONLESS_GAMES:
            layout.prop(self, "to_tpose", text=T("core.ref_model_ops.to_tpose"))

            facial = layout.row()
            facial.enabled = ref_model.has_facial_rig(game)
            facial.prop(self, "merge_facial", text=T("core.ref_model_ops.merge_facial"))
            if not facial.enabled:
                layout.label(text=T("core.ref_model_ops.no_facial_rig"), icon='INFO')

            aux = layout.row()
            aux.enabled = ref_model.load_base_bones(game) is not None
            aux.prop(self, "merge_aux", text=T("core.ref_model_ops.merge_aux"))
            if not aux.enabled:
                layout.label(text=T("core.ref_model_ops.no_native_skeleton"), icon='INFO')

        # Outside the OPTIONLESS_GAMES block: MHRS has no other options, but its
        # body is FBX too and needs the collection as much as the others.
        if _is_fbx_model(game, self._valid_model()):
            row = layout.row()
            row.enabled = re_mesh_op_available("create_mesh_collection")
            row.prop(self, "mesh_collection", text=T("core.ref_model_ops.mesh_collection"))
            if not row.enabled:
                layout.label(text=T("ui.main_panel.label_need_re_mesh_editor"), icon='INFO')

        ok, reason = model_available(game, self._valid_model())
        if not ok:
            layout.label(text=T(reason), icon='ERROR')
        elif _uses_shared_mesh(game, self._valid_model()):
            layout.label(text=T("core.ref_model_ops.shared_mesh"), icon='INFO')

    def execute(self, context):
        game = self.source_game
        model = self._valid_model()
        ok, reason = model_available(game, model)
        if not ok:
            self.report({'ERROR'}, T(reason))
            return {'CANCELLED'}

        before = {o.name_full for o in bpy.data.objects}
        arm = import_model(game, model)
        if arm is None:
            self.report({'ERROR'}, T("core.ref_model_ops.import_failed"))
            return {'CANCELLED'}

        facial = aux = 0
        posed = False
        if game not in ref_model.OPTIONLESS_GAMES:
            facial, aux = apply_merges(arm, game, self.merge_facial, self.merge_aux)
            if self.to_tpose:
                bpy.ops.object.mode_set(mode='OBJECT')
                bpy.ops.object.select_all(action='DESELECT')
                arm.select_set(True)
                context.view_layer.objects.active = arm
                bpy.ops.modder.ree_to_tpose()
                posed = True

        # The RE9 bodies are FBX in RE9's file axes.  Where the installed REME
        # converts RE9 axes on import (Dimcirui fork), show this one the same way, so
        # it matches the user's own RE9 imports.  After the merges and the T-pose, as
        # the port into RE9 does: those keep their validated file-axes path, and the
        # conversion leaves the file axes -- what REME exports -- exactly as they are.
        if game == "RE9" and _is_fbx_model(game, model):
            from .mesh_port_ops import convert_to_reme_axes, reme_re9_axes_module
            axes_mod = reme_re9_axes_module()
            if axes_mod is not None:
                convert_to_reme_axes(arm, axes_mod)

        # Last, so it collects whatever the merges and the T-pose left behind.
        # Compared by name rather than by object: the T-pose step rebinds meshes,
        # and a set of the objects from before would hold references to freed data.
        if self.mesh_collection and _is_fbx_model(game, model):
            made = [o for o in bpy.data.objects if o.name_full not in before]
            _subdir, filename = _entry(game, model)[3]
            if move_into_mesh_collection(made, os.path.splitext(filename)[0]) is None:
                self.report({'WARNING'}, T("core.ref_model_ops.mesh_collection_skipped"))

        self.report({'INFO'}, T("core.ref_model_ops.done").format(
            name=arm.name, facial=facial, aux=aux,
            pose=T("core.ref_model_ops.posed") if posed else "-"))
        return {'FINISHED'}


classes = [MODDER_OT_ImportReferenceModel]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
