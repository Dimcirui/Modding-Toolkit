"""core.chain_convert — collider re-attach for cross-game chain conversion.

The module only duck-types what it touches (collection.all_objects, obj["TYPE"],
obj.children, obj.constraints, constraint.subtarget, armature.data.bones), so the
branches are covered here with plain stubs.  The live half -- that the bindings it
rewrites are the ones RE-Chain-Editor actually hashes on export -- was verified in
Blender 5.1 against a real three-game dataset; see docs/chain_chain2_plan.md.
"""

import _harness


class Con:
    def __init__(self, subtarget):
        self.subtarget = subtarget
        self.target = None


class Cons:
    def __init__(self, **kw):
        self._d = dict(kw)

    def get(self, name):
        return self._d.get(name)


class Obj:
    def __init__(self, name, type_=None, bone=None, children=()):
        self.name = name
        self._type = type_
        self.constraints = Cons(**({"BoneName": Con(bone)} if bone else {}))
        self.children = list(children)

    def get(self, key, default=None):
        return self._type if key == "TYPE" else default


class Col:
    def __init__(self, objs, name=None, children=(), tags=None):
        self.all_objects = objs
        self.name = name
        self.children = list(children)
        self._tags = tags or {}

    def get(self, key, default=None):
        return self._tags.get(key, default)

    # collections are also a custom-property mapping, which _copy_collection_props uses
    def keys(self):
        return list(self._tags)

    def __getitem__(self, key):
        return self._tags[key]

    def __setitem__(self, key, value):
        self._tags[key] = value


class Bones:
    def __init__(self, names):
        self._n = list(names)

    def keys(self):
        return self._n


class Arm:
    type = 'ARMATURE'

    def __init__(self, names):
        self.data = type("D", (), {"bones": Bones(names)})()


class Map:
    def __init__(self, d):
        self._d = d

    def get(self, k, default=None):
        return self._d.get(k, default)


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    # Loaded into the package tree, not standalone: chain_convert now imports
    # core.bone_correction for the angle-limit relocalisation.
    _harness.load("mtk.core.bone_correction", "core/bone_correction.py",
                  "mtk.core")
    cc = _harness.load("mtk.core.chain_convert", "core/chain_convert.py",
                       "mtk.core")

    # A capsule keeps its two endpoints as children, each with its own binding --
    # both ends must be converted or the capsule spans one old and one new bone.
    capsule = Obj("COL_00_CAPSULE", "RE_CHAIN_COLLISION_CAPSULE_ROOT", children=[
        Obj("COL_00_BEGIN", None, bone="L_Knee"),
        Obj("COL_00_END", None, bone="L_Foot"),
    ])
    single = Obj("COL_01_SPHERE", "RE_CHAIN_COLLISION_SINGLE", bone="Spine_1")
    node = Obj("CHAIN_NODE_00", "RE_CHAIN_NODE", bone="hair_01")   # must be ignored
    stray = Obj("SomeMesh", None, bone="Spine_1")                   # must be ignored
    col = Col([capsule, capsule.children[0], capsule.children[1], single, node, stray])

    bindings = list(cc.iter_collider_bindings(col))
    assert len(bindings) == 3, [o.name for o, _ in bindings]
    assert cc.collider_attach_bones(col) == ["L_Foot", "L_Knee", "Spine_1"]
    print("  binding discovery           OK -> 3 (capsule ends + sphere, nodes skipped)")

    m = Map({"L_Knee": "L_Shin", "L_Foot": "L_Foot", "Spine_1": "Spine_2"})
    arm = Arm(["L_Shin", "L_Foot", "Spine_2"])

    # dry run must not write
    rep = cc.remap_collider_attachments(col, m, target_armature=arm, dry_run=True)
    assert rep.ok, rep.summary()
    assert len(rep.remapped) == 2 and rep.unchanged == 1, rep.summary()
    assert capsule.children[0].constraints.get("BoneName").subtarget == "L_Knee"
    print(f"  dry run writes nothing      OK -> {rep.summary()}")

    # real run must write, and rebind the constraint target to the new armature
    rep = cc.remap_collider_attachments(col, m, target_armature=arm)
    assert capsule.children[0].constraints.get("BoneName").subtarget == "L_Shin"
    assert capsule.children[0].constraints.get("BoneName").target is arm
    assert single.constraints.get("BoneName").subtarget == "Spine_2"
    assert capsule.children[1].constraints.get("BoneName").subtarget == "L_Foot"
    # The bone whose name is the *same* in both games must still be repointed at the
    # new rig.  Retargeting used to live inside the "name changed" branch, so Hip and
    # most of the spine stayed bound to the source armature: the export is unaffected
    # (only the name is hashed) but the shape follows the wrong rig on screen, and
    # breaks outright once that rig is deleted.
    assert capsule.children[1].constraints.get("BoneName").target is arm
    assert single.constraints.get("BoneName").target is arm
    # ...and a dry run still must not have written that either.
    print("  real run rewrites bindings  OK -> unchanged names retargeted too")

    # An unmapped collider bone is the case that must be surfaced: exporting it
    # would hash a name the target skeleton lacks, and only the game would notice.
    col2 = Col([Obj("COL_X", "RE_CHAIN_COLLISION_SINGLE", bone="Hip_HJ_99")])
    rep = cc.remap_collider_attachments(col2, m, target_armature=arm, dry_run=True)
    assert not rep.ok and rep.unmapped == [("COL_X", "Hip_HJ_99")], rep.unmapped
    print(f"  unmapped is loud            OK -> {rep.summary()}")

    # ...unless the target rig has that very bone: an unmapped bone is the model's
    # own and travels with the ported rig (MHWS -> ONI: colliders on Butt_L/R).
    col_own = Col([Obj("COL_B", "RE_CHAIN_COLLISION_SINGLE", bone="Butt_L")])
    rep = cc.remap_collider_attachments(col_own, m, target_armature=Arm(["Butt_L", "Hip"]),
                                        dry_run=True)
    assert rep.ok and not rep.unmapped and rep.unchanged == 1, rep.summary()
    rep = cc.remap_collider_attachments(col_own, m, target_armature=Arm(["Hip"]), dry_run=True)
    assert rep.unmapped == [("COL_B", "Butt_L")], rep.unmapped
    print("  model's own collider bone   OK -> kept when the target rig has it, loud otherwise")

    # Mapped, but absent from the target rig -- catches passing the wrong part's
    # armature, which is easy to do since RE4R/RE9 assets are split into parts.
    rep = cc.remap_collider_attachments(col2, Map({"Hip_HJ_99": "Hip"}),
                                        target_armature=Arm(["Spine_2"]), dry_run=True)
    assert not rep.ok and rep.missing_in_target == [("COL_X", "Hip")]
    print("  wrong armature rejected     OK")

    # ...but when the mesh port gave that body part another bone of the target rig,
    # the collider goes there (RE9 -> MHWilds: presets say L_Toe, the rig has the
    # toe's weights on L_Instep).  The role lookup itself needs real rigs; pinned
    # here through the hook.
    orig = cc._role_counterpart
    try:
        cc._role_counterpart = lambda src, bone, dst, cache: {"Hip_HJ_99": "Spine_2"}.get(bone)
        rep = cc.remap_collider_attachments(col2, Map({"Hip_HJ_99": "Hip"}),
                                            target_armature=Arm(["Spine_2"]), dry_run=True)
        assert rep.ok and rep.rerouted == [("COL_X", "Hip", "Spine_2")], rep.summary()
        assert len(rep.remapped) == 1 and rep.remapped[0][2] == "Spine_2"
        cc._role_counterpart = lambda src, bone, dst, cache: "L_Toe"   # not on the rig either
        rep = cc.remap_collider_attachments(col2, Map({"Hip_HJ_99": "Hip"}),
                                            target_armature=Arm(["Spine_2"]), dry_run=True)
        assert not rep.ok and rep.missing_in_target == [("COL_X", "Hip")] and not rep.rerouted
    finally:
        cc._role_counterpart = orig
    print("  missing bone rerouted       OK -> by body part, still loud without one")

    # Without an armature the check cannot run, and must not silently pass as OK
    # by pretending it did -- it reports ok because nothing was detectable, so the
    # caller is responsible for passing one.  Pin the behaviour either way.
    rep = cc.remap_collider_attachments(col2, Map({"Hip_HJ_99": "Hip"}), dry_run=True)
    assert rep.missing_in_target == [] and not rep.unmapped
    print("  no-armature path            OK -> no target check performed")

    # --- everything but the binding is inherited verbatim ---------------------
    # Even crossing to RE9, no axis correction is applied: a collider is positioned
    # from joint coordinates only -- bone rotation and twist do not enter -- and a
    # capsule's axis comes from its two joints' positions.  So the offset, rotation
    # and radius must come out of the conversion byte-identical, and only the bone
    # binding may change.  This pins that: an "improvement" that starts transforming
    # offsets would be a regression.
    sphere = Obj("COL_S", "RE_CHAIN_COLLISION_SINGLE", bone="L_Shin")
    sphere.location = [0.01, -0.02, 0.03]
    sphere.rotation_mode = 'QUATERNION'
    sphere.rotation_quaternion = [0.7071, 0.0, 0.7071, 0.0]
    sphere.scale = [0.066, 0.066, 0.066]
    before = (list(sphere.location), list(sphere.rotation_quaternion),
              list(sphere.scale))

    rep = cc.remap_collider_attachments(Col([sphere]), Map({"L_Shin": "L_Leg_Lower"}),
                                        target_armature=Arm(["L_Leg_Lower"]))
    assert rep.ok and len(rep.remapped) == 1, rep.summary()
    assert sphere.constraints.get("BoneName").subtarget == "L_Leg_Lower"
    after = (list(sphere.location), list(sphere.rotation_quaternion),
             list(sphere.scale))
    assert before == after, (before, after)
    print("  params inherited verbatim   OK -> offset/rotation/radius untouched")

    # --- link references survive duplication ---------------------------------
    # chainGroupAObject/BObject are object *names* in a StringProperty, so Blender's
    # own duplicate cannot remap them -- it does not know the strings denote objects.
    # Left alone, a copied chain's links stay bound to the ORIGINAL collection's
    # groups, which is silent and would only show up as wrong physics in-game.
    class LinkPG:
        def __init__(self, a, b):
            self.chainGroupAObject = a
            self.chainGroupBObject = b

    link = Obj("CHAIN_LINK_00", "RE_CHAIN_LINK")
    link.re_chain_chainlink = LinkPG("CHAIN_GROUP_00_hair", "1234567890")
    other = Obj("CHAIN_GROUP_00_hair", "RE_CHAIN_CHAINGROUP")
    n = cc.remap_link_group_refs(Col([link, other]),
                                 {"CHAIN_GROUP_00_hair": "CHAIN_GROUP_00_hair.001"})
    assert n == 1, n
    assert link.re_chain_chainlink.chainGroupAObject == "CHAIN_GROUP_00_hair.001"
    # a raw hash stored as digits is RE-Chain-Editor's fallback when the group object
    # is missing, and must survive untouched
    assert link.re_chain_chainlink.chainGroupBObject == "1234567890"
    print(f"  link refs remapped          OK -> {n} rewritten, digit fallback kept")

    assert cc.LINK_GROUP_REFS == ("chainGroupAObject", "chainGroupBObject")
    print("  only 2 object-name refs     OK -> audited against the property groups")

    # Collapse reporting: two distinct source bones onto one target bone means the
    # local offsets may need compensating (~28 mm for the knee case).
    col3 = Col([Obj("A", "RE_CHAIN_COLLISION_SINGLE", bone="L_Knee"),
                Obj("B", "RE_CHAIN_COLLISION_SINGLE", bone="L_Shin")])
    rep = cc.remap_collider_attachments(col3, Map({"L_Knee": "L_Shin",
                                                   "L_Shin": "L_Shin"}),
                                        target_armature=arm, dry_run=True)
    assert rep.collapsed == {"L_Shin": ["L_Knee", "L_Shin"]}, rep.collapsed
    print(f"  collapse reported           OK -> {rep.collapsed}")

    # --- .clsp sibling: some characters keep collision shapes there instead --
    # of embedding them in the chain collection itself (a real, confirmed layout,
    # not hypothetical -- see core.chain_convert's own docstring on this).
    clsp_capsule = Obj("CLSP_CAP", "RE_CHAIN_COLLISION_CAPSULE_ROOT", children=[
        Obj("CLSP_CAP_BEGIN", None, bone="Hip_HJ_00"),
    ])
    chain_col = Col([node], name="char.chain2")   # no colliders of its own
    clsp_col = Col([clsp_capsule, clsp_capsule.children[0]], name="char.clsp",
                   tags={"~TYPE": "RE_CLSP_COLLECTION"})
    parent_col = Col([], name="char", children=[chain_col, clsp_col])
    bpy.data.collections = [parent_col, chain_col, clsp_col]

    assert cc._sibling_clsp_collection(chain_col) is clsp_col
    bindings = list(cc.iter_collider_bindings(chain_col))
    assert [o.name for o, _ in bindings] == ["CLSP_CAP_BEGIN"], bindings
    print("  .clsp sibling is checked too OK -> collider found despite living in a separate collection")

    # A collection with no name (the plain stubs above) can't have a sibling
    # looked up at all -- must degrade to "no sibling", not raise.
    assert cc._sibling_clsp_collection(col) is None
    print("  unnamed collection           OK -> no sibling lookup attempted, no crash")

    # A sibling .clsp must be matched by stem, not just "is a .clsp under this
    # parent" -- after a port the parent holds the original's and the copy's.
    clsp_ported = Col([], name="char_RE9.clsp", tags={"~TYPE": "RE_CLSP_COLLECTION"})
    parent_col.children.append(clsp_ported)
    bpy.data.collections.append(clsp_ported)
    assert cc._sibling_clsp_collection(chain_col) is clsp_col            # char.chain2 -> char.clsp
    ported_chain = Col([], name="char_RE9.chain2")
    parent_col.children.append(ported_chain)
    bpy.data.collections.append(ported_chain)
    assert cc._sibling_clsp_collection(ported_chain) is clsp_ported      # not the original's
    print("  .clsp matched by stem        OK -> a port can't grab the original's colliders")

    # --- target format decides the extension, never the source's ------------
    # .chain and .chain2 are different container formats: handing RE4R a .chain2
    # is simply the wrong file.
    assert cc.chain_stem("char.chain2") == "char"
    assert cc.chain_stem("char.chain") == "char"
    assert cc.chain_stem("char.clsp") == "char"
    assert cc.chain_stem("char") == "char"
    assert cc.ported_chain_collection_name("char.chain2", "RE4") == "char_RE4.chain"
    assert cc.ported_chain_collection_name("char.chain", "RE9") == "char_RE9.chain2"
    assert cc.ported_chain_collection_name("char.chain", "MHWS") == "char_MHWS.chain2"
    print("  ported name takes target ext OK -> chain2->RE4 becomes .chain, not .chain2")

    # --- collection tags, measured off the project's own three-game references ---
    # The two sub-collections use a plain "TYPE"; only the chain/clsp collections
    # themselves use "~TYPE".  Checking one and assuming the other is how these
    # were missed the first time round.
    assert cc.CHAIN_COLLECTION_TYPE == "RE_CHAIN_COLLECTION"
    assert cc.CLSP_COLLECTION_TYPE == "RE_CLSP_COLLECTION"
    assert cc.CHAIN_LINK_COLLECTION_TYPE == "RE_CHAIN_LINK_COLLECTION"
    assert cc.CHAIN_COLLISION_COLLECTION_TYPE == "RE_CHAIN_COLLISION_COLLECTION"
    assert cc.CHAIN_COLOR_TAG == "COLOR_02"

    # ~ASSETPATH drives RE-Chain-Editor's *automatic* export destination, so a port
    # must not inherit it: for a same-format port it would aim at the source file.
    assert "~ASSETPATH" in cc.PORT_DROPPED_COLLECTION_PROPS
    src_props = Col([], name="src", tags={"~TYPE": "RE_CHAIN_COLLECTION",
                                          "~ASSETPATH": "Art/.../src.chain2"})
    dst_props = Col([], name="dst")
    cc._copy_collection_props(src_props, dst_props)
    assert dst_props._tags == {"~TYPE": "RE_CHAIN_COLLECTION"}, dst_props._tags
    print("  collection tags pinned       OK -> TYPE vs ~TYPE kept apart, ~ASSETPATH dropped")

    # ── per-game container facts ─────────────────────────────────────────────
    # These decide which export operator writes a loadable file, so a silent
    # change here is a file the game rejects.
    assert cc.is_chain2("MHWS") and cc.is_chain2("RE9")
    assert not cc.is_chain2("RE4")
    assert cc.export_operator_for("MHWS") == ("re_chain2.exportfile", 14)
    assert cc.export_operator_for("RE9") == ("re_chain2.exportfile", 15)
    assert cc.export_operator_for("RE4") == ("re_chain.exportfile", 53)
    print("  container per game           OK -> operator + version, both directions")

    # ── collider filter: MHWilds and DMC5 have one each ──────────────────────
    # The failure this pins is not cosmetic: colliderFilterInfoPath names a file
    # inside the game, so MHWilds' path in an RE4/RE9 build stops the model
    # loading. An unknown game gets no value at all, never MHWilds' path.
    assert cc.collider_filter("RE4") == ""
    assert cc.collider_filter("RE9") == ""
    assert cc.collider_filter("MHWS").endswith(".cfil")
    assert cc.collider_filter("DMC5") == "Collision/CollisionFilter/Chain/ChainCloth.cfil"
    try:
        cc.collider_filter("SF6")
        raise AssertionError("a game without a profile got a collider filter")
    except KeyError:
        pass

    class SettingsPG:
        def __init__(self, path="", subdata=()):
            self.colliderFilterInfoPath = path
            self.subDataList_items = _SubList(subdata)

    class _Item:
        def __init__(self):
            self.values = None

    class _SubList(list):
        def __init__(self, seed=()):
            super().__init__(seed)

        def add(self):
            item = _Item()
            self.append(item)
            return item

    class SettingsObj(Obj):
        def __init__(self, name, path="", subdata=()):
            super().__init__(name, type_="RE_CHAIN_CHAINSETTINGS")
            self.re_chain_chainsettings = SettingsPG(path, subdata)

    # MHWilds -> RE4: the source's path must be cleared, not carried over
    s1 = SettingsObj("S1", path="System/Collision/Filter/Character/Character_Chain.cfil")
    s2 = SettingsObj("S2", path="System/Collision/Filter/Character/Character_Chain.cfil")
    other = Obj("Group", type_="RE_CHAIN_CHAINGROUP")
    out = cc.apply_target_game_settings(Col([s1, s2, other]), "RE4")
    assert out['filter_set'] == 2, out
    assert s1.re_chain_chainsettings.colliderFilterInfoPath == ""
    assert s2.re_chain_chainsettings.colliderFilterInfoPath == ""
    # .chain has no subdata concept, so nothing is invented for it
    assert out['subdata_added'] == 0, out

    # RE4 -> MHWilds: the path must be *set*, and the missing chain2 subdata filled
    s3 = SettingsObj("S3", path="")
    out = cc.apply_target_game_settings(Col([s3]), "MHWS")
    assert s3.re_chain_chainsettings.colliderFilterInfoPath.endswith("Character_Chain.cfil")
    assert out['subdata_added'] == 1, out

    # ...but an existing MHWilds path is NOT flattened. Real MHWilds chains mix
    # Character_Chain.cfil with Character_Chain_Player.cfil (observed in
    # ch03_035_0012, 9 vs 1), so overwriting would erase an authored choice.
    player = "System/Collision/Filter/Character/Character_Chain_Player.cfil"
    s_player = SettingsObj("SPlayer", path=player)
    s_empty = SettingsObj("SEmpty", path="")
    out = cc.apply_target_game_settings(Col([s_player, s_empty]), "MHWS")
    assert s_player.re_chain_chainsettings.colliderFilterInfoPath == player, \
        "an authored MHWilds filter variant must survive a port to MHWilds"
    assert s_empty.re_chain_chainsettings.colliderFilterInfoPath.endswith(
        "Character_Chain.cfil")
    assert out['filter_set'] == 1, out

    # Clearing, by contrast, is unconditional -- every variant is wrong on RE4
    s_player2 = SettingsObj("SPlayer2", path=player)
    cc.apply_target_game_settings(Col([s_player2]), "RE4")
    assert s_player2.re_chain_chainsettings.colliderFilterInfoPath == ""

    # Another game's path is replaced, not kept: MHWilds -> DMC5 and back.
    s_w = SettingsObj("SW", path=player)
    out = cc.apply_target_game_settings(Col([s_w]), "DMC5")
    assert s_w.re_chain_chainsettings.colliderFilterInfoPath == cc.collider_filter("DMC5")
    assert out['filter_set'] == 1, out
    cc.apply_target_game_settings(Col([s_w]), "MHWS")
    assert s_w.re_chain_chainsettings.colliderFilterInfoPath == cc.collider_filter("MHWS")
    assert [i.values for i in s3.re_chain_chainsettings.subDataList_items] == \
        list(cc.CHAIN2_SUBDATA_DEFAULT)

    # already-populated subdata is left alone -- backfill is not a reset
    s4 = SettingsObj("S4", subdata=[object()])
    out = cc.apply_target_game_settings(Col([s4]), "RE9")
    assert out['subdata_added'] == 0, out
    assert len(s4.re_chain_chainsettings.subDataList_items) == 1
    print("  target game settings         OK -> filter per game, subdata backfilled once")

    # --- ONI: same container as MHWilds, different header, no subdata ---------
    assert cc.chain_ext("ONI") == ".chain2"
    assert cc.export_operator_for("ONI") == ("re_chain2.exportfile", 17)

    class _Prop:
        def __init__(self, t):
            self.type = t

    class HeaderPG:
        # The three calculate modes are EnumProperties in RE-Chain-Editor; an int
        # assignment raises there, which is the trap this pins.
        _ENUMS = ("calculateMode", "chainAttrFlags", "highFPSCalculateMode")

        class bl_rna:
            properties = {n: _Prop('ENUM') for n in
                          ("calculateMode", "chainAttrFlags", "highFPSCalculateMode")}
            properties.update({n: _Prop('INT') for n in
                               ("modelCollisionSearch", "wilds_unkn1", "wilds_unkn2")})
            properties["calculateStepTime"] = _Prop('FLOAT')

        def __init__(self):
            object.__setattr__(self, "calculateMode", "1")
            object.__setattr__(self, "chainAttrFlags", "0")
            object.__setattr__(self, "highFPSCalculateMode", "0")
            object.__setattr__(self, "modelCollisionSearch", 0)
            object.__setattr__(self, "calculateStepTime", 0.5)
            object.__setattr__(self, "wilds_unkn1", 0)
            object.__setattr__(self, "wilds_unkn2", 0)

        def __setattr__(self, k, v):
            if k in self._ENUMS and not isinstance(v, str):
                raise TypeError(f"{k}: enum expects str")
            object.__setattr__(self, k, v)

    class HeaderObj(Obj):
        def __init__(self):
            super().__init__("CHAIN_HEADER x.chain2", type_="RE_CHAIN_HEADER")
            self.re_chain_header = HeaderPG()

    hdr = HeaderObj()
    s_oni = SettingsObj("SOni", path="System/Collision/Filter/Character/Character_Chain.cfil")
    out = cc.apply_target_game_settings(Col([hdr, s_oni]), "ONI", "MHWS")
    h = hdr.re_chain_header
    assert (h.calculateMode, h.chainAttrFlags, h.highFPSCalculateMode) == ("3", "2", "2"), vars(h)
    assert (h.modelCollisionSearch, h.calculateStepTime, h.wilds_unkn1, h.wilds_unkn2) == \
        (1, 1.0, 1, 1), vars(h)
    assert out['header_set'] == 7, out
    assert s_oni.re_chain_chainsettings.colliderFilterInfoPath == ""
    assert out['subdata_added'] == 0, out   # vanilla ONI has none
    assert out['attr_translated'] == 0, out  # chain2 -> chain2
    # a port to MHWS gets the Wilds header too (chain-skill 06 / chain2_check)
    hdr2 = HeaderObj()
    out = cc.apply_target_game_settings(Col([hdr2]), "MHWS", "RE9")
    h2 = hdr2.re_chain_header
    assert (h2.calculateMode, h2.chainAttrFlags, h2.calculateStepTime) == ("3", "4", 2.0), vars(h2)
    assert out['header_failed'] == [], out
    # and is left alone for a game with no entry
    hdr3 = HeaderObj()
    out = cc.apply_target_game_settings(Col([hdr3]), "RE9", "MHWS")
    assert out['header_set'] == 0 and hdr3.re_chain_header.calculateMode == "1", out
    print("  ONI chain2                   OK -> header set (enums as str), no filter, no subdata")

    # --- RE-Chain-Editor-DimFork header: two fields renamed ------------------
    # +0x72 highFPSCalculateMode -> restartDampingHoldIterations (now an int),
    # +0x74 wilds_unkn1 -> highFpsCalculateMode (now an enum).  Before the alias
    # both failed and the Wilds header was written without them (Karin, 2026-12-05).
    class DimForkHeaderPG:
        _ENUMS = ("calculateMode", "chainAttrFlags", "highFpsCalculateMode")

        class bl_rna:
            properties = {n: _Prop('ENUM') for n in
                          ("calculateMode", "chainAttrFlags", "highFpsCalculateMode")}
            properties.update({n: _Prop('INT') for n in
                               ("modelCollisionSearch", "restartDampingHoldIterations",
                                "wilds_unkn2")})
            properties["calculateStepTime"] = _Prop('FLOAT')

        def __init__(self):
            for k, v in (("calculateMode", "1"), ("chainAttrFlags", "0"),
                         ("highFpsCalculateMode", "0"), ("modelCollisionSearch", 0),
                         ("calculateStepTime", 0.5), ("restartDampingHoldIterations", 1),
                         ("wilds_unkn2", 0)):
                object.__setattr__(self, k, v)

        def __setattr__(self, k, v):
            if k not in type(self).bl_rna.properties:
                raise AttributeError(k)
            if k in self._ENUMS and not isinstance(v, str):
                raise TypeError(f"{k}: enum expects str")
            if k not in self._ENUMS and isinstance(v, str):
                raise TypeError(f"{k}: int expects int")
            object.__setattr__(self, k, v)

    dpg = DimForkHeaderPG()
    changed, failed = cc.apply_header_values(dpg, cc.chain2_header("MHWS"))
    assert failed == [], failed
    assert (dpg.restartDampingHoldIterations, dpg.highFpsCalculateMode) == (2, "1"), vars(dpg)
    assert (dpg.calculateMode, dpg.chainAttrFlags, dpg.wilds_unkn2) == ("3", "4", 1), vars(dpg)
    assert cc.header_field(dpg, "highFPSCalculateMode") == "restartDampingHoldIterations"
    assert cc.header_field(HeaderPG(), "highFPSCalculateMode") == "highFPSCalculateMode"
    print("  DimFork header names         OK -> aliases resolve, int/enum converted both ways")

    # --- MHRS: the first .chain game the port covers -------------------------
    # Every MHRS pair crosses the container boundary, so the attribute-flag
    # translation below is not an edge case for it, it is every port.
    assert cc.chain_ext("MHRS") == ".chain"
    assert cc.chain_version("MHRS") == 48, "MH Rise/Sunbreak is chain v48"
    # chain v1 only gained clspFlags at v52, so v48 has no collider filter to name.
    assert cc.collider_filter("MHRS") == ""
    assert not cc.is_chain2("MHRS")
    assert cc.export_operator_for("MHRS") == ("re_chain.exportfile", 48)
    for other in ("MHWS", "RE9"):
        assert cc.is_chain2(other) != cc.is_chain2("MHRS"), other
    # RE4 is the one same-container partner, so it must translate nothing
    assert cc.is_chain2("RE4") == cc.is_chain2("MHRS")
    print("  MHRS chain registration     OK -> .chain v48, no filter, crosses to chain2")

    # --- chainFileType for a collection name ---------------------------------
    # Must agree with what an *import* of the same name would set, since the whole
    # point of the sync patch is to stop the two disagreeing.
    assert cc.chain_file_type_for("ch0100_20_00.chain2") == "chain2"
    assert cc.chain_file_type_for("ch0100_20_00_RE4.chain") == "chain"
    # .clsp is not a container of its own -- it sits beside a chain of either
    # format, so selecting one must not claim a vocabulary. Upstream agrees.
    assert cc.chain_file_type_for("ch0100_20_00.clsp") is None
    assert cc.chain_file_type_for("SomeMesh") is None
    assert cc.chain_file_type_for("") is None
    # a port's own naming must round-trip through it
    for game, want in (("RE4", "chain"), ("MHWS", "chain2"), ("RE9", "chain2")):
        name = cc.ported_chain_collection_name("ch0100_20_00.chain2", game)
        assert cc.chain_file_type_for(name) == want, (name, game)
    print("  chainFileType per name       OK -> .clsp abstains, port names agree")

    # --- group attribute flags: the one value that means something else ------
    # The three bits that move. Everything else is the same number in both
    # vocabularies, which is exactly why a raw carry looks like it works.
    assert cc.GROUP_ATTR_FLAGS_CHAIN["ExtraNode"] == 4
    assert cc.GROUP_ATTR_FLAGS_CHAIN2["ExtraNode"] == 131072
    assert cc.GROUP_ATTR_FLAGS_CHAIN["ScaleAnimation"] == 65536
    assert cc.GROUP_ATTR_FLAGS_CHAIN2["ScaleAnimation"] == 4
    assert cc.GROUP_ATTR_FLAGS_CHAIN["CollisionCharacter"] == 131072
    assert cc.GROUP_ATTR_FLAGS_CHAIN2["CollisionCharacter"] == 65536
    shared = set(cc.GROUP_ATTR_FLAGS_CHAIN) & set(cc.GROUP_ATTR_FLAGS_CHAIN2)
    moved = {n for n in shared
             if cc.GROUP_ATTR_FLAGS_CHAIN[n] != cc.GROUP_ATTR_FLAGS_CHAIN2[n]}
    assert moved == {"ExtraNode", "ScaleAnimation", "CollisionCharacter"}, moved

    # Same container in, same container out -- never touch a value we are not
    # crossing a format boundary with.
    for v in (0, 65536, 99331, 1 << 30):
        assert cc.translate_group_attr(v, True, True) == (v, [])
        assert cc.translate_group_attr(v, False, False) == (v, [])

    # The case that costs a mod: every groupDefaultAttr in physics_presets.json
    # carries 65536 == CollisionCharacter (chain2). Ported raw to RE4R it would
    # read as ScaleAnimation and the chain would stop colliding with the body.
    assert cc.translate_group_attr(65536, True, False) == (131072, [])
    assert cc.translate_group_attr(131072, False, True) == (65536, [])
    # 65568 = CollisionCharacter | CollisionModel -- the shared bit must not move
    assert cc.translate_group_attr(65568, True, False) == (131072 | 32, [])
    # ctc_port's GROUP_DEFAULTS value, round-tripped
    v, dropped = cc.translate_group_attr(99331, True, False)
    assert dropped == [] and cc.translate_group_attr(v, False, True) == (99331, [])
    # the 3-cycle is a permutation: chain2 -> chain -> chain2 is the identity
    for v in (4, 65536, 131072, 4 | 65536 | 131072, 99331, 65568):
        back, _ = cc.translate_group_attr(
            *(cc.translate_group_attr(v, True, False)[0], False, True))
        assert back == v, (v, back)

    # chain2-only meanings have no .chain bit; dropped by name, not smeared onto
    # some other flag
    out, dropped = cc.translate_group_attr(262144 | 524288 | 2, True, False)
    assert out == 2, out
    assert sorted(dropped) == ["StretchBothAutoScale", "UseBitFlag"], dropped

    # bits neither vocabulary defines ride along untouched -- we do not know what
    # they mean in either format, so moving or dropping them would be a new claim
    assert cc.translate_group_attr((1 << 30) | 65536, True, False) == (
        (1 << 30) | 131072, [])
    print("  group attr translation       OK -> 3-cycle by meaning, chain2-only dropped")

    # --- and the same, applied through a real port pass ----------------------
    class PG:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class GroupObj(Obj):
        def __init__(self, name, attr):
            super().__init__(name, type_="RE_CHAIN_CHAINGROUP")
            self.re_chain_chaingroup = PG(attrFlags=attr)

    class SetObj(Obj):
        def __init__(self, name, default_attr):
            super().__init__(name, type_="RE_CHAIN_CHAINSETTINGS")
            self.re_chain_chainsettings = PG(
                groupDefaultAttr=default_attr, colliderFilterInfoPath="",
                subDataList_items=None)

    # MHWS (.chain2) -> RE4 (.chain): both fields translated, not just one.
    g, s = GroupObj("G", 99331), SetObj("S", 65568)
    out = cc.apply_target_game_settings(Col([g, s]), "RE4", "MHWS")
    assert g.re_chain_chaingroup.attrFlags == 99331 - 65536 + 131072
    # RE4 carries its colliders in the .chain: CollisionCharacter -> CollisionModel
    assert s.re_chain_chainsettings.groupDefaultAttr == 32
    assert out['attr_translated'] == 2, out
    assert out['attr_dropped'] == [], out

    # Who owns colliders follows the container, not a list of games: every
    # .chain game has no .clsp to read.  MHRS was missing from the old list.
    for g in ("RE4", "MHRS", "DMC5"):
        assert cc.owns_colliders(g), g
    for g in ("MHWS", "RE9", "ONI"):
        assert not cc.owns_colliders(g), g
    assert cc._source_owns_colliders("MHWI") is False

    # --- RE4 own-collider filters (hub re4-skill 01 section 4) ---------------
    assert cc.own_collider_group_attr(99331 - 65536 + 131072, 2 | 4) == 33795 | 32
    assert cc.own_collider_group_attr(131072 | 32 | 2, -1) == 2      # no mask: no collision
    assert cc.own_collider_group_attr(131072 | 2, 0) == 2
    assert cc.own_collider_settings_attr(131072 | 8) == 8 | 32
    assert cc.own_collider_settings_attr(8) == 8

    class NodeObj(Obj):
        def __init__(self, name, children=()):
            super().__init__(name, type_="RE_CHAIN_NODE")
            self.re_chain_chainnode = PG(collisionFilterFlags=-1)
            self.children = list(children)

    class Grp(Obj):
        def __init__(self, name, mask, children):
            super().__init__(name, type_="RE_CHAIN_CHAINGROUP")
            self.re_chain_chaingroup = PG(attrFlags=131072 | 2, clspFlags0=mask,
                                          collisionFilterFlags=0)
            self.children = list(children)

    class Coll(Obj):
        def __init__(self, name, bit, kind="RE_CHAIN_COLLISION_CAPSULE_ROOT"):
            super().__init__(name, type_=kind)
            self.re_chain_chaincollision = PG(clspBitFlag0=bit, collisionFilterFlags=-1)

    n2 = NodeObj("N2"); n1 = NodeObj("N1", [n2])
    m2 = NodeObj("M2")
    ga, gb = Grp("GA", 2 | 4 | 64, [n1]), Grp("GB", -1, [m2])
    ca, cb = Coll("CA", 2), Coll("CB", 4)
    plane = Coll("P", 8, kind="RE_CHAIN_COLLISION_PLANE")
    res = cc.apply_own_collider_filters(Col([ga, gb, ca, cb, plane, n1, n2, m2]))
    assert (ca.re_chain_chaincollision.collisionFilterFlags,
            plane.re_chain_chaincollision.collisionFilterFlags) == (2, 8)
    assert ga.re_chain_chaingroup.collisionFilterFlags == -1
    assert ga.re_chain_chaingroup.attrFlags == 2 | 32
    assert gb.re_chain_chaingroup.attrFlags == 2
    assert (n1.re_chain_chainnode.collisionFilterFlags,
            n2.re_chain_chainnode.collisionFilterFlags,
            m2.re_chain_chainnode.collisionFilterFlags) == (2 | 4 | 64, 2 | 4 | 64, -1)
    assert res["no_mask"] == ["GB"] and res["bits_without_collider"] == {"GA": 64}, res
    assert res["colliders"] == 3 and res["nodes"] == 3, res
    assert "RE_CHAIN_COLLISION_PLANE" in cc.COLLIDER_TYPES
    assert "RE_CHAIN_COLLISION_PLANE" in cc.COLLISION_OBJECT_TYPES
    print("  RE4 own-collider filters     OK -> collider=slot bit, node=group mask, 131072->32, planes")

    # ...and back to a .clsp game (RE4 -> MHWS): CollisionModel -> CollisionCharacter
    # on groups with a clsp selection, their nodes back to -1; a mask-less group stays.
    s2 = SetObj("S2", 32 | 8)
    changed = cc.restore_clsp_collision(Col([ga, gb, n1, n2, m2, s2]))
    assert changed == 1, changed
    assert ga.re_chain_chaingroup.attrFlags == 2 | 65536
    assert gb.re_chain_chaingroup.attrFlags == 2
    assert (n1.re_chain_chainnode.collisionFilterFlags,
            n2.re_chain_chainnode.collisionFilterFlags,
            m2.re_chain_chainnode.collisionFilterFlags) == (-1, -1, -1)
    assert s2.re_chain_chainsettings.groupDefaultAttr == 65536 | 8
    print("  clsp collision restored      OK -> 32->65536 where masked, nodes -1, settings")

    # MHWS -> RE9: chain2 on both sides, so this must be a no-op. A port that
    # "translated" here would corrupt a perfectly good value.
    g2 = GroupObj("G2", 99331)
    out = cc.apply_target_game_settings(Col([g2]), "RE9", "MHWS")
    assert g2.re_chain_chaingroup.attrFlags == 99331
    assert out['attr_translated'] == 0, out

    # No source game: skipped rather than guessed. Guessing the source vocabulary
    # would be the same silent-mismeaning bug in a new place.
    g3 = GroupObj("G3", 99331)
    out = cc.apply_target_game_settings(Col([g3]), "RE4")
    assert g3.re_chain_chaingroup.attrFlags == 99331
    assert out['attr_translated'] == 0, out

    # dropped names reach the caller so the operator can warn
    g4 = GroupObj("G4", 262144 | 2)
    out = cc.apply_target_game_settings(Col([g4]), "RE4", "MHWS")
    assert out['attr_dropped'] == ["UseBitFlag"], out
    print("  group attr on port           OK -> both fields, cross-format only")


if __name__ == "__main__":
    run()
    print("PASS")
