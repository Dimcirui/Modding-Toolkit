"""Per-game tool sections of the main panel, as data plus one draw pass.

These five sections were five hand-written blocks that had drifted: the same
button appeared with different neighbours, in a different order, and guarded
differently from one game to the next.  Adding anything meant editing five
places, and forgetting one of them is exactly how the generator's slot-priority
toggle ended up covering four games out of five.

So the layout is a table now, and every game gets the same groups in the
same order:

    导入 & 导出       getting the asset in and out of the game
    骨架 & 网格处理    skeleton and mesh preparation
    材质 & 贴图处理    materials and textures
    物理处理          physics: chains, and the bone work that feeds them
    跨游戏移植        behind the port notice (core/port_consent.py)

One game is active at a time (the picker at the top of the sidebar, stored in
the addon preferences), and each group is a native sub-panel of the root
panel.  Because only one game is drawn, five panel classes cover every game:
each one looks the active game up in this table, and its ``poll`` hides it when
that game has nothing in the group.

The RE Engine games' buttons come from one shared table, COMMON, filtered by
what each game's profile offers (``ui_tools``), followed by the game's own
entries; see ``_common_entries``.

Dependency guards stay per entry: several tools only work when one of the
upstream addons is installed, and a disabled button plus one explanatory line
is far better than a button that fails when pressed.
"""

import bpy

from ..core.i18n import T
from ..core.compat import MTK_SHADER_AVAILABLE, op_available
from ..core.re_mesh_compat import re_mesh_op_available
from ..core.port_consent import draw_gate
from ..core.pose_check import has_cutscene_spacing


# ── Dependency guards ─────────────────────────────────────────────────────────
# name -> (probe, i18n key explaining what is missing).  Probed once per draw.

def _has_mhw_model():
    return op_available('mhw_mod3', 'export_mhw_mod3')


def _has_mhw_ctc():
    return op_available('mhw_ctc', 'create_chain_from_bone')


def _has_re_chain():
    return op_available('re_chain', 'create_chain_settings')


def _has_re_fbxskel():
    return op_available('re_fbxskel', 'exportfile')


GUARDS = {
    'mhw_model':      (_has_mhw_model,  "ui.main_panel.label_need_mhw_model_editor"),
    'mhw_ctc':        (_has_mhw_ctc,    "ui.main_panel.label_need_mhw_model_editor"),
    're_chain':       (_has_re_chain,   "ui.main_panel.label_need_re_chain_editor"),
    're_mesh':        (lambda: re_mesh_op_available('exportfile'),
                        "ui.main_panel.label_need_re_mesh_editor"),
    're_mesh_import': (lambda: re_mesh_op_available('importfile'),
                        "ui.main_panel.label_need_re_mesh_editor"),
    're_fbxskel':     (_has_re_fbxskel, "ui.main_panel.label_need_re_mesh_editor"),
}


# ── Entry helper ──────────────────────────────────────────────────────────────

def op(idname, text_key, icon, *, needs=None, props=None, only_if=None):
    """One button.  ``props`` are set on the returned operator properties."""
    return {'op': idname, 'text': text_key, 'icon': icon,
            'needs': needs, 'props': props or {}, 'only_if': only_if}


#: Groups, in the order every game draws them.  'quick' leads: it is the whole
#: job in a few presses, built from buttons that also live in the other groups.
GROUP_ORDER = ('quick', 'io', 'rig', 'material', 'physics', 'port')

GROUP_LABELS = {
    'quick':    ("ui.game_sections.group_quick",    'EXPERIMENTAL'),
    'io':       ("ui.game_sections.group_io",       'FILE'),
    'rig':      ("ui.game_sections.group_rig",      'ARMATURE_DATA'),
    'material': ("ui.game_sections.group_material", 'MATERIAL'),
    'physics':  ("ui.game_sections.group_physics",  'PHYSICS'),
    'port':     ("ui.game_sections.group_port",     'UV_SYNC_SELECT'),
}


def _port(game_code):
    """The cross-game port entries, identical for every RE Engine game.

    The section fixes the source game; the dialog picks the target.  MHWI is not one
    of these: it is not RE Engine, so it has no target to pick and no shared chain
    format.  Its one-way rebuild to MHWilds is a separate operator with its own
    entry, ``mhwi.port_to_mhws``.
    """
    return [op("modder.port_mesh_cross_game",
               "ui.main_panel.btn_port_mesh_cross_game", 'ARMATURE_DATA',
               props={'source_game': game_code}),
            op("modder.convert_chain_cross_game",
               "ui.main_panel.btn_convert_chain_cross_game", 'UV_SYNC_SELECT',
               needs='re_chain', props={'source_game': game_code}),
            op("modder.port_mdf_material_cross_game",
               "ui.main_panel.btn_port_mdf_material_cross_game", 'MATERIAL',
               props={'source_game': game_code})]


def _mdf_pair(prefix):
    """Processor and generator side by side — they are two halves of one job."""
    return [op(f"{prefix}.mdf_tex_processor_dialog",
               "ui.main_panel.btn_mdf_tex_processor", 'TEXTURE'),
            op(f"{prefix}.mdf_generator_dialog",
               "ui.main_panel.btn_mdf_generator", 'SHADERFX')]


def _re_chain(prefix):
    return op(f"{prefix}.auto_create_chains", "ui.main_panel.btn_create_re_chain",
              'LINKED', needs='re_chain')


def _quick_chain(game_code):
    """Quick make's chain step: picks the skeleton and makes the collection itself."""
    return op("modder.quick_create_chains", "ui.main_panel.btn_create_re_chain",
              'LINKED', needs='re_chain', props={'game': game_code})


def _fit_colliders(game_code=None):
    """No game: the chain2 + clsp targets (a new CLSP or an existing one)."""
    return op("modder.fit_colliders", "ui.game_sections.btn_fit_colliders",
              'MESH_CAPSULE', needs='re_chain',
              props={'game': game_code} if game_code else None)


def _pose_check(game_code):
    """The rig at its own spacing; where cutscenes pull bones back to the vanilla
    spacing (the fakebone games), a second button for that, as a pair."""
    own = op("modder.pose_check", "ui.game_sections.btn_pose_check", 'POSE_HLT',
             props={'game': game_code})
    if not has_cutscene_spacing(game_code):
        return own
    return [own, op("modder.pose_check", "ui.game_sections.btn_pose_check_cutscene",
                    'MOD_ARMATURE', props={'game': game_code, 'cutscene': True})]


def _face_weights(game):
    return op("mhw.mmd_face_weights", "ui.main_panel.btn_mmd_face_weights",
              'SHAPEKEY_DATA', props={'target_game': game})


def _configure_shape_keys(game_code):
    """Last in the rig group: set the selected meshes' shape-key ticks / locks
    the way one of batch export's key filters would export them."""
    return op("mt.sks_configure_shape_keys",
              "ui.game_sections.btn_configure_shape_keys", 'SHAPEKEY_DATA',
              props={'game': game_code})


def _quick_shape_keys(game_code):
    """Quick make's shape key step: the converted model's meshes when none are
    selected, and the choice becomes the export's shape key setting."""
    return op("mt.sks_configure_shape_keys",
              "ui.game_sections.btn_configure_shape_keys", 'SHAPEKEY_DATA',
              props={'game': game_code, 'quick': True})


def _source_is(ws_attr, kind):
    """Visibility test: the game's quick-make workspace is set to source type *kind*
    (a type the game locks reads as Other)."""
    def test():
        scene = getattr(getattr(bpy, "context", None), "scene", None)
        ws = getattr(scene, ws_attr, None)
        if ws is None:
            return False
        from ..core.quick_make import source_kind
        return source_kind(ws) == kind
    return test


def _in_preview():
    """Whether the open scene shows exported files read back (games/mhwi/readback)."""
    scene = getattr(getattr(bpy, "context", None), "scene", None)
    return bool(scene is not None and scene.get("mt_quick_preview"))


def _when(entry, test):
    """*entry* (or every half of a pair) drawn only while *test* holds."""
    for e in entry if isinstance(entry, list) else [entry]:
        prev = e['only_if']
        e['only_if'] = test if prev is None else (lambda p=prev, t=test: p() and t())
    return entry


def _quick_entries(game_code, convert_text):
    """VRChat's three stages, the combined MMD flow and manual conversion."""
    g = game_code.lower()
    ws_attr = f"{g}_quick_ws"
    vrc = _source_is(ws_attr, 'VRCHAT')
    mmd = _source_is(ws_attr, 'MMD')
    other = lambda: not vrc() and not mmd()         # noqa: E731
    return [
        # First: fill in everything later steps would ask for, once.
        op(f"{g}.quick_workspace", "ui.game_sections.btn_quick_workspace", 'FILE_FOLDER'),
        # VRChat: everything in one go, or the same steps in three.
        _when(op("mt.unity_make_mod", "ui.game_sections.btn_unity_make_mod", 'PLAY',
                 needs='re_mesh', props={'game': game_code}), vrc),
        _when(op("mt.unity_model_only", "ui.game_sections.btn_unity_model_only", 'ARMATURE_DATA',
                 needs='re_mesh', props={'game': game_code}), vrc),
        _when(op("mt.unity_materials", "ui.game_sections.btn_quick_materials", 'MATERIAL',
                 needs='re_mesh', props={'game': game_code}), vrc),
        _when(op("mt.unity_physics", "ui.game_sections.btn_unity_physics", 'PHYSICS',
                 needs='re_chain', props={'game': game_code}), vrc),
        # MMD: the same two, importing the PMX through mmd_tools.
        _when(op("mt.mmd_make_mod", "ui.game_sections.btn_unity_make_mod", 'PLAY',
                 needs='re_mesh', props={'game': game_code}), mmd),
        _when(op("mt.mmd_model", "ui.game_sections.btn_unity_model", 'ARMATURE_DATA',
                 needs='re_chain', props={'game': game_code}), mmd),
        # Other models: the one checkpoint a person makes is the T-pose, then the rest.
        _when(op(f"{g}.quick_tpose", "ui.game_sections.btn_quick_tpose", 'POSE_HLT'), other),
        _when(op(f"{g}.quick_convert", convert_text, 'ARMATURE_DATA'), other),
        _pose_check(game_code),
        # No facial bones: the quick flow does expressions as shape keys (SKS).
        # Chains first, then colliders: fitting them shrinks the nodes they touch.
        # VRChat builds both from its saved PhysBone plan.
        _when(_quick_chain(game_code), other),
        _when(_fit_colliders(game_code), other),
        # Last: materials from the bundled presets (the slow step, on its own),
        # then batch export.
        _when(op(f"{g}.quick_materials", "ui.game_sections.btn_quick_materials", 'MATERIAL',
                 needs='re_mesh'), lambda: not vrc()),
        _quick_shape_keys(game_code),
        op(f"{g}.quick_export", "ui.game_sections.btn_quick_export", 'EXPORT',
           needs='re_mesh'),
    ]


def _batch_export(prefix, label_key, needs='re_mesh'):
    return op(f"{prefix}.batch_export_dialog", label_key, 'EXPORT', needs=needs)


def _pre_export_check(game_code):
    """"匹配检查" -- the single-pair, manually-invoked version. Batch export
    already runs the same checks automatically over every pair it will
    actually export; this button is for checking one mesh/mdf pair on its
    own, e.g. before it is even wired into a batch export job. Kept directly
    above batch export in the panel since that is still a natural place to
    reach for it.

    No dependency guard: the check reads the mdf/mesh collections that are
    already in the file rather than calling into either external addon, so it
    still works on a .blend opened without them installed. Its own poll (is
    there an .mdf2 collection at all) is the real gate.
    """
    return op("modder.pre_export_check", "ui.main_panel.btn_pre_export_check",
              'CHECKMARK', props={'source_game': game_code})


def _ref_model(game_code):
    """Import the game's vanilla reference body -- first in the group, because it is
    where a port or a rig job starts.  Where the model comes from and which of the
    three post-import options a game supports is ``core/ref_model.py``'s business, so
    every game gets the same entry here."""
    return op("modder.import_reference_model",
              "ui.main_panel.btn_import_reference_model", 'OUTLINER_OB_ARMATURE',
              props={'source_game': game_code})


SECTIONS = {
    'mhwi': {
        # The other games' quick make as far as MHWI has it.  A VRChat avatar is imported
        # from its Unity package and its chains come from the PhysBones; for the rest the
        # physics steps are the physics group's own buttons.
        'quick': [
            op("mhwi.quick_workspace", "ui.game_sections.btn_quick_workspace", 'FILE_FOLDER'),
            _when(op("mhwi.make_mod", "ui.game_sections.btn_unity_make_mod", 'PLAY',
                     needs='mhw_model', props={'game': 'MHWI'}),
                  _source_is("mhwi_quick_ws", 'VRCHAT')),
            _when(op("mt.unity_import", "ui.game_sections.btn_unity_import", 'IMPORT',
                     props={'ws_attr': "mhwi_quick_ws", 'require_armature': True}),
                  _source_is("mhwi_quick_ws", 'VRCHAT')),
            op("mhwi.quick_tpose", "ui.game_sections.btn_quick_tpose", 'POSE_HLT'),
            op("mhwi.quick_convert", "ui.game_sections.btn_quick_convert_mhwi",
               'ARMATURE_DATA', needs='mhw_model'),
            # Before the split, while every material is still in one collection.
            op("mhwi.quick_materials", "ui.game_sections.btn_quick_materials",
               'MATERIAL', needs='mhw_model'),
            op("mhwi.split_physics_bones", "ui.main_panel.btn_split_physics_bones",
               'BONE_DATA'),
            _when(op("mhwi.quick_physics", "ui.main_panel.btn_create_chain",
                     'LINKED', needs='mhw_ctc'), _source_is("mhwi_quick_ws", 'VRCHAT')),
            _when(op("mhwi.auto_create_chains", "ui.main_panel.btn_create_chain",
                     'LINKED', needs='mhw_ctc'), _source_is("mhwi_quick_ws", 'OTHER')),
            _quick_shape_keys('MHWI'),
            op("mhwi.quick_export", "ui.game_sections.btn_quick_export", 'EXPORT',
               needs='mhw_model'),
            op("mhwi.open_mod_folder", "mhwi.quick.folder", 'FILE_FOLDER'),
            op("mhwi.readback", "mhwi.readback.btn", 'HIDE_OFF', needs='mhw_model',
               only_if=lambda: not _in_preview()),
            op("mhwi.readback", "mhwi.readback.btn_back", 'LOOP_BACK', needs='mhw_model',
               only_if=_in_preview),
        ],
        'io': [
            _ref_model('MHWI'),
            op("mhwi.batch_import_dialog", "ui.main_panel.btn_batch_import",
               'IMPORT', needs='mhw_model'),
            op("mhwi.batch_export_dialog", "ui.main_panel.btn_batch_export",
               'EXPORT', needs='mhw_model'),
        ],
        'rig': [
            op("mhwi.preprocess_model", "ui.main_panel.btn_mhwi_preprocess",
               'ARMATURE_DATA', needs='mhw_model'),
            op("mhwi.align_non_physics", "ui.main_panel.btn_align_non_physics",
               'BONE_DATA'),
            _face_weights('MHWI'),
            op("mhwi.add_facial_bones", "ui.main_panel.btn_add_facial_bones",
               'SHAPEKEY_DATA'),
            _configure_shape_keys('MHWI'),
            op("mhwi.set_mesh_display_condition",
               "mhwi.operators.btn_set_display_condition", 'HIDE_OFF'),
        ],
        'material': [
            # Above the processor/generator pair because that is the order it is
            # used in: convert the materials first, then generate from them.
            op("mtk.convert_to_packed_shader",
               "ui.main_panel.btn_convert_packed_shader", 'NODETREE',
               props={'game': 'MHWI', 'scope': 'SELECTED', 'show_dialog': False},
               only_if=lambda: MTK_SHADER_AVAILABLE),
            [op("mhwi.mrl3_tex_processor_dialog",
                "ui.main_panel.btn_mrl3_tex_processor", 'TEXTURE', needs='mhw_model'),
             op("mhwi.mrl3_generator_dialog",
                "ui.main_panel.btn_mrl3_generator", 'SHADERFX', needs='mhw_model')],
        ],
        'physics': [
            # MHWI's physics bones have to be split and renamed into the ID
            # ranges the game reserves before a chain can be built from them, so
            # they belong with the chains rather than with general rigging.
            # One button for every state of an armature: split + rename when it was
            # never processed, an incremental renumber when it already was (also for
            # several selected armatures at once).  See MHWI_OT_SplitPhysicsBones.
            op("mhwi.split_physics_bones", "ui.main_panel.btn_split_physics_bones",
               'BONE_DATA'),
            op("mhwi.auto_create_chains", "ui.main_panel.btn_create_chain",
               'LINKED', needs='mhw_ctc'),
        ],
        # One-way, unlike the RE-to-RE ports: crossing engines is a rebuild, so
        # MHWI is always the source and never a destination.  The *target* is no
        # longer fixed, though -- each dialog offers MHWilds or MH Rise -- so the
        # three are named after the source format rather than after a destination
        # only one of them would be right about.
        'port': [
            op("mhwi.port_to_mhws", "ui.main_panel.btn_port_mhwi_to_mhws",
               'ARMATURE_DATA'),
            # Guarded on MHW Model Editor as a whole: the decode goes through its
            # modules.tex.tex_function, which ships in the same addon as the mod3
            # and mrl3 support every other MHWI button here needs.
            op("mhwi.port_mrl3_to_mdf2", "ui.main_panel.btn_port_mrl3_to_mdf2",
               'MATERIAL', needs='mhw_model'),
            # Needs *both* companion addons -- it reads MHW Model Editor's ctc/ccl
            # property groups and builds through RE Chain Editor's operators -- but
            # ``needs`` takes one guard, so it names the reader like
            # ``mhwi.auto_create_chains`` above does for the same pair.  Missing
            # RE Chain Editor is caught at run time instead, with its own message:
            # without it there is no ``scene.re_chain_toolpanel`` to build into.
            op("mhwi.port_physics_to_mhws", "ui.main_panel.btn_port_ctc_to_chain2",
               'PHYSICS', needs='mhw_ctc'),
            # Below the three, because it is the same job done to a whole set --
            # someone who wants one part reaches for the buttons above, someone
            # who wants a set reaches past them.  Guarded on MHW Model Editor for
            # the importer it drives; RE Mesh and RE Chain are caught at run time
            # by the operators it hands off to, each with its own message.
            op("mhwi.batch_port_mhrs", "ui.main_panel.btn_batch_port_mhrs",
               'EXPORT', needs='mhw_model'),
        ],
    },
}


# ── RE Engine games: COMMON plus each game's own entries ─────────────────────
# The six RE Engine games share most of their buttons.  Written out per game they
# drifted (a button missing from one game, the same buttons in another order), so
# the shared ones are one table: each group's COMMON entries come first, in the
# order below, for every game whose profile lists the tool (core/game_profile.py
# ``ui_tools``); the game's own entries follow.  MHWI is not RE Engine and keeps
# its own table above.

def _batch_import(game_code):
    return op(f"{game_code.lower()}.batch_import_dialog", "ui.main_panel.btn_batch_import",
              'IMPORT', needs='re_mesh_import')


#: Batch export's label names the game, except MHWilds', which keeps the plain
#: label from before the other games had one.
_BATCH_EXPORT_LABEL = {
    "MHWS": "ui.main_panel.btn_batch_export",
    "RE4":  "ui.game_sections.btn_batch_export_re4",
    "MHRS": "ui.game_sections.btn_batch_export_mhrs",
    "RE9":  "ui.game_sections.btn_batch_export_re9",
    "DMC5": "ui.game_sections.btn_batch_export_dmc5",
    "ONI":  "ui.game_sections.btn_batch_export_oni",
}


def _batch_export_for(game_code):
    return _batch_export(game_code.lower(), _BATCH_EXPORT_LABEL[game_code])


def _add_facial_bones(game_code):
    return op(f"{game_code.lower()}.add_facial_bones", "ui.main_panel.btn_add_facial_bones",
              'SHAPEKEY_DATA')


#: Games with one material archetype: the converter is pinned to the game, with
#: nothing to choose and so no dialog (MHRS: games/mhrs/shader_defs.py).
_PACKED_SINGLE_ARCHETYPE = {"MHRS"}


def _packed_shader(game_code):
    """Above the processor/generator pair because that is the order it is used in:
    convert the materials first, then generate from them.  One button, not one per
    archetype -- MTK_OT_ConvertToPackedShader's own dialog (use_prefab checkbox +
    preset dropdown) resolves which spec to use, scoped to the game's bundled
    prefabs by ``family``."""
    if game_code in _PACKED_SINGLE_ARCHETYPE:
        props = {'game': game_code, 'scope': 'SELECTED', 'show_dialog': False}
    else:
        props = {'scope': 'SELECTED', 'family': game_code}
    return op("mtk.convert_to_packed_shader", "ui.main_panel.btn_convert_packed_shader",
              'NODETREE', props=props, only_if=lambda: MTK_SHADER_AVAILABLE)


def _mdf_convert(game_code):
    """Below the processor/generator pair: convert an existing MDF material to a
    different preset, migrating custom textures."""
    return op(f"{game_code.lower()}.mdf_convert_material_dialog",
              "ui.game_sections.btn_mdf_convert_material", 'FILE_REFRESH')


def _processor(game_code, tools):
    """Every RE Engine game has a processor; the generator, where there is one,
    sits beside it as a pair."""
    g = game_code.lower()
    if 'mdf_generator' in tools:
        return _mdf_pair(g)
    return op(f"{g}.mdf_tex_processor_dialog", "ui.main_panel.btn_mdf_tex_processor",
              'TEXTURE')


#: The shared RE Engine buttons, group by group, in drawing order:
#: (``ui_tools`` name, or None for every RE Engine game; build(game_code, tools)
#: -> one entry, a pair as a list, or a tuple of several entries).
COMMON = {
    'io': (
        (None,               lambda c, t: _ref_model(c)),
        ('batch_import',     lambda c, t: _batch_import(c)),
        ('pre_export_check', lambda c, t: _pre_export_check(c)),
        (None,               lambda c, t: _batch_export_for(c)),
    ),
    'rig': (
        ('facial',           lambda c, t: _face_weights(c)),
        ('facial',           lambda c, t: _add_facial_bones(c)),
        ('shape_keys',       lambda c, t: _configure_shape_keys(c)),
        ('pose_check',       lambda c, t: _pose_check(c)),
    ),
    'material': (
        ('packed_shader',    lambda c, t: _packed_shader(c)),
        (None,               _processor),
        ('mdf_convert',      lambda c, t: _mdf_convert(c)),
    ),
    'physics': (
        # Before the chains: one-click checks the new nodes against the colliders.
        ('fit_colliders',    lambda c, t: _fit_colliders(c)),
        ('auto_chain',       lambda c, t: _re_chain(c.lower())),
    ),
    'port': (
        # The source is the game whose section it is; the dialog picks the target.
        ('port_source',      lambda c, t: tuple(_port(c))),
    ),
}


def _common_entries(game_code, group, tools):
    """COMMON's entries of *group* for a game offering *tools*, in order."""
    out = []
    for tool, build in COMMON.get(group, ()):
        if tool is None or tool in tools:
            got = build(game_code, tools)
            out.extend(got if isinstance(got, tuple) else (got,))
    return out


#: The RE Engine games' own entries, drawn after COMMON's in each group.
OWN_ENTRIES = {
    'MHWS': {
        # 快速制作: MMD / VRChat -> Wilds in workflow order (games/mhws/quick_make.py),
        # then the one-click tools that follow it.  Those keep their place in their
        # own groups too.  The old import-and-align is folded into the convert.
        'quick': _quick_entries('MHWS', "ui.game_sections.btn_quick_convert"),
        'rig': [
            op("mhws.optimize_skeleton", "ui.main_panel.btn_mhws_optimize_skeleton",
               'MOD_ARMATURE'),
            op("mhws.optimize_aux_bones", "ui.main_panel.btn_mhws_optimize_aux",
               'GROUP_VERTEX'),
        ],
    },
    'RE4': {
        # 快速制作: MMD / VRChat / Endfield -> RE4 (games/re4/quick_make.py), same
        # order as Wilds.
        'quick': _quick_entries('RE4', "ui.game_sections.btn_quick_convert_re4"),
        'rig': [op("re4.fakebone_one_click", "ui.main_panel.btn_gen_fakebone",
                   'ARMATURE_DATA', needs='re_fbxskel')],
    },
    'RE9': {
        'rig': [op("re9.sync_child_orientation",
                   "ui.main_panel.btn_sync_child_orientation", 'CON_ROTLIKE')],
    },
    'DMC5': {
        # Below the processor: the processor fills textures into the material list,
        # this builds that list from one template material per mesh material name.
        # (The RE-format mesh rename moved to Basic Tools > Mesh, mhw.rename_mesh_re_format:
        # it only normalizes a name the game never reads.)
        'material': [op("dmc5.mdf_bulk_generate",
                        "ui.game_sections.btn_mdf_bulk_generate", 'DUPLICATE')],
    },
}

#: RE Engine games in table order.
RE_ENGINE_GAMES = ("MHWS", "RE4", "MHRS", "RE9", "DMC5", "ONI")


def _ree_section(game_code):
    from ..core import game_profile
    tools = game_profile.get(game_code).ui_tools
    own = OWN_ENTRIES.get(game_code, {})
    return {group: _common_entries(game_code, group, tools) + list(own.get(group, ()))
            for group in GROUP_ORDER}


SECTIONS.update({code.lower(): _ree_section(code) for code in RE_ENGINE_GAMES})


# ── Active game ───────────────────────────────────────────────────────────────

#: The picker: one row of engines, under it one row with the chosen engine's
#: games, in this order.  (code, label, tooltip key, games)
ENGINES = (
    ("MTF", "MT Framework", "ui.game_sections.engine_mtf", ("MHWI", "RE6")),
    ("REE", "RE Engine",    "ui.game_sections.engine_ree",
     ("MHWS", "MHRS", "RE4", "RE9", "ONI", "DMC5")),
)

#: Drawn greyed out: announced, not implemented, so no SECTIONS entry.
PLACEHOLDER_GAMES = frozenset({"RE6"})

#: The value ``active_game`` stores in the user's preferences.  Never renumber
#: or reuse one: a changed number silently switches a saved choice to another
#: game.  A new game takes the next free number, wherever it is drawn.
GAME_IDS = {"MHWI": 0, "MHWS": 1, "MHRS": 2, "RE4": 3, "RE9": 4, "DMC5": 5,
            "ONI": 6, "RE6": 7}

#: Every game in picker order, placeholders included.
GAMES = tuple(g for _c, _l, _k, games in ENGINES for g in games)

#: Shown before the user has ever picked one.
DEFAULT_GAME = "MHWS"

#: Full game names for the picker's tooltips.
_GAME_NAME_KEYS = {
    "MHWI": "ui.game_sections.game_mhwi",
    "MHWS": "ui.game_sections.game_mhws",
    "MHRS": "ui.game_sections.game_mhrs",
    "RE4":  "ui.game_sections.game_re4",
    "RE9":  "ui.game_sections.game_re9",
    "ONI":  "ui.game_sections.game_oni",
    "DMC5": "ui.game_sections.game_dmc5",
    "RE6":  "ui.game_sections.game_re6",
}

#: Persistent backing for the items callbacks below: Blender's C side keeps the
#: pointers, so a list built fresh inside the callback is freed too early.
_game_item_cache = []
_engine_item_cache = []


def game_items(self, context):
    """Items for ``MT_Preferences.active_game``: the short code as the button
    text, the full name (translated) as its tooltip."""
    _game_item_cache.clear()
    _game_item_cache.extend((g, g, T(_GAME_NAME_KEYS[g]), GAME_IDS[g]) for g in GAMES)
    return _game_item_cache


def default_game_index():
    return GAME_IDS[DEFAULT_GAME]


def engine_items(self, context):
    """Items for ``MT_Preferences.active_engine``."""
    _engine_item_cache.clear()
    _engine_item_cache.extend((code, label, T(key), i)
                              for i, (code, label, key, _g) in enumerate(ENGINES))
    return _engine_item_cache


def engine_of(game_code):
    """Index into ENGINES of the engine that runs *game_code*."""
    for i, (_c, _l, _k, games) in enumerate(ENGINES):
        if game_code in games:
            return i
    return engine_of(DEFAULT_GAME)


#: Per engine, the game last shown, so switching engines and back returns to it.
#: Session-only on purpose: it is a convenience, not a setting.
_last_game = {}


def get_engine(prefs):
    """``active_engine`` getter: always the active game's engine, so the two
    rows can never disagree."""
    return engine_of(prefs.active_game)


def set_engine(prefs, value):
    """``active_engine`` setter: switch to that engine's last-shown game, else
    its first real one."""
    current = prefs.active_game
    if engine_of(current) == value:
        return
    _last_game[engine_of(current)] = current
    games = ENGINES[value][3]
    target = _last_game.get(value)
    if target not in games:
        target = next(g for g in games if g not in PLACEHOLDER_GAMES)
    prefs.active_game = target


def preferences(context):
    """The addon preferences, or None when they cannot be found (a module-name
    mismatch between installs, see ui/main_panel._personal_tools_on)."""
    try:
        from ..core.console_export import get_preferences
        return get_preferences(context)
    except Exception:
        return None


def active_game(context):
    """The active game's key into SECTIONS ('mhws', ...)."""
    prefs = preferences(context)
    code = getattr(prefs, "active_game", None) or DEFAULT_GAME
    key = code.lower()
    return key if key in SECTIONS else DEFAULT_GAME.lower()


def draw_game_picker(layout, context):
    prefs = preferences(context)
    if prefs is None:
        return
    col = layout.column(align=True)
    row = col.row(align=True)
    for code, _l, _k, _g in ENGINES:
        row.prop_enum(prefs, "active_engine", code)
    games = ENGINES[engine_of(prefs.active_game)][3]
    if len(games) < 2:
        return
    row = col.row(align=True)
    for code in games:
        cell = row.row(align=True)
        cell.enabled = code not in PLACEHOLDER_GAMES
        cell.prop_enum(prefs, "active_game", code)


# ── Drawing ───────────────────────────────────────────────────────────────────

def _draw_button(layout, entry, guard_state, missing, icon=True):
    need = entry['needs']
    if need is not None:
        ok = guard_state[need]
        layout.enabled = ok
        if not ok:
            missing.add(need)
    props = layout.operator(entry['op'], text=T(entry['text']),
                            icon=entry['icon'] if icon else 'NONE')
    for k, v in entry['props'].items():
        setattr(props, k, v)


def _visible(entry):
    return entry['only_if'] is None or entry['only_if']()


def visible_entries(game_key, group):
    """The group's entries that would draw: a pair counts if either half does."""
    out = []
    for entry in SECTIONS[game_key].get(group) or []:
        if isinstance(entry, list):
            pair = [e for e in entry if _visible(e)]
            if pair:
                out.append(pair)
        elif _visible(entry):
            out.append(entry)
    return out


def _draw_group(layout, entries, guard_state):
    missing = set()
    col = layout.column(align=True)
    for entry in entries:
        if isinstance(entry, list):
            row = col.row(align=True)
            # A pair drops its icons: at the default sidebar width the English
            # labels only fit side by side without them.
            for e in entry:
                _draw_button(row.row(align=True), e, guard_state, missing,
                             icon=len(entry) == 1)
        else:
            _draw_button(col.row(align=True), entry, guard_state, missing)
    # One line per missing dependency, not one per button that needs it.
    for need in sorted(missing):
        col.label(text=T(GUARDS[need][1]), icon='ERROR')


def draw_group(layout, game_key, group):
    """Draw one group of one game's tools into a sub-panel's layout."""
    entries = visible_entries(game_key, group)
    if group == 'port' and not draw_gate(layout):
        return
    guard_state = {name: probe() for name, (probe, _msg) in GUARDS.items()}
    _draw_group(layout, entries, guard_state)


# ── Sub-panels ────────────────────────────────────────────────────────────────

#: Groups that start open the first time a user sees them.  Blender remembers
#: each panel's open state from then on.
_OPEN_BY_DEFAULT = {'quick', 'io'}

def _make_group_panel(group, parent_idname, order):
    label_key, icon = GROUP_LABELS[group]

    def poll(cls, context):
        return bool(visible_entries(active_game(context), group))

    def draw_header(self, context):
        self.layout.label(text=T(label_key), icon=icon)

    def draw(self, context):
        draw_group(self.layout, active_game(context), group)

    attrs = {
        # Empty: the translated header comes from draw_header, and Blender
        # would draw a bl_label next to it.
        'bl_label': "",
        'bl_idname': f"MTK_PT_game_{group}",
        'bl_space_type': 'VIEW_3D',
        'bl_region_type': 'UI',
        'bl_category': 'MOD Toolkit',
        'bl_parent_id': parent_idname,
        'bl_order': order,
        'poll': classmethod(poll),
        'draw_header': draw_header,
        'draw': draw,
    }
    if group not in _OPEN_BY_DEFAULT:
        attrs['bl_options'] = {'DEFAULT_CLOSED'}
    return type(f"MTK_PT_game_{group}", (bpy.types.Panel,), attrs)


def make_group_panels(parent_idname):
    """One sub-panel class per group, in GROUP_ORDER, under ``parent_idname``."""
    return [_make_group_panel(g, parent_idname, i) for i, g in enumerate(GROUP_ORDER)]
