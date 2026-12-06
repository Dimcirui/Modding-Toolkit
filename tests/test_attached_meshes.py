"""core.pose_bake -- which meshes belong to a rig, and which it actually deforms.

These are two different sets and the port needs both. Confusing them is a real bug in
either direction:

* the narrow set used for *carrying* drops meshes out of the output entirely, with no
  warning -- measured on a real MHWI model, 5 of its 19 meshes vanished from the port
  because their Armature modifier was still in the stack with an empty target, so
  ``find_armature()`` reported nothing and every collector keyed on it looked past
  them;
* the wide set used for *baking* would deform meshes the armature does not drive,
  moving vertices that nothing in the viewport moves.

``find_armature()`` is Blender's own answer to "what deforms this", and it is right
for that question. It is the wrong question when a port asks what to bring along.
"""

import sys
import types

import _harness


class FakeMod:
    def __init__(self, type_, obj=None):
        self.type = type_
        self.object = obj
        self.name = type_


class FakeMods(list):
    def new(self, name, type):          # noqa: A002 -- matches Blender's signature
        m = FakeMod(type)
        m.name = name
        self.append(m)
        return m


class FakeObj:
    """Just enough of bpy.types.Object, with Blender's own find_armature rule."""

    def __init__(self, name, type_='MESH', parent=None, parent_type='OBJECT',
                 mods=()):
        self.name = name
        self.type = type_
        self.parent = parent
        self.parent_type = parent_type
        self.modifiers = FakeMods(mods)

    def find_armature(self):
        # Blender: the armature deforming this object, via armature parenting or an
        # Armature modifier.  An empty modifier target deforms nothing.
        if self.parent is not None and self.parent_type == 'ARMATURE':
            return self.parent
        for m in self.modifiers:
            if m.type == 'ARMATURE' and m.object is not None:
                return m.object
        return None


def run():
    bpy, ns = _harness.setup()
    # pose_bake imports mathutils.Matrix for the baking maths, which fake_bpy does not
    # provide.  Nothing under test here touches it, so a placeholder is enough -- and
    # is better than moving these three functions out to a bpy-free module purely to
    # make them importable, which would put them away from the code they belong with.
    sys.modules.setdefault("mathutils", types.SimpleNamespace(Matrix=object))
    pb = _harness.load("mtk.core.pose_bake", "core/pose_bake.py", "mtk.core")

    arm = FakeObj("Rig", 'ARMATURE')
    other = FakeObj("OtherRig", 'ARMATURE')

    modifier_bound = FakeObj("modifier_bound", parent=arm,
                             mods=[FakeMod('ARMATURE', arm)])
    # The case that was being dropped: modifier present, target empty.
    empty_target = FakeObj("empty_target", parent=arm,
                           mods=[FakeMod('ARMATURE', None)])
    # Parented by hand, no modifier at all.
    no_modifier = FakeObj("no_modifier", parent=arm)
    # Armature-parented rather than modifier-bound; find_armature() sees this one.
    armature_parented = FakeObj("armature_parented", parent=arm,
                                parent_type='ARMATURE')
    # Parented here but genuinely deformed elsewhere -- belongs to the other rig.
    deformed_elsewhere = FakeObj("deformed_elsewhere", parent=arm,
                                 mods=[FakeMod('ARMATURE', other)])
    # Bound here while parented elsewhere -- belongs to this rig.
    bound_not_parented = FakeObj("bound_not_parented", parent=other,
                                 mods=[FakeMod('ARMATURE', arm)])
    unrelated = FakeObj("unrelated")
    not_a_mesh = FakeObj("not_a_mesh", 'EMPTY', parent=arm)

    objects = [arm, other, modifier_bound, empty_target, no_modifier,
               armature_parented, deformed_elsewhere, bound_not_parented,
               unrelated, not_a_mesh]
    pb.bpy.data = types.SimpleNamespace(objects=objects)

    # ── 1. What the rig deforms ─────────────────────────────────────────────
    deformed = [o.name for o in pb.bound_meshes(arm)]
    assert deformed == ["modifier_bound", "armature_parented",
                        "bound_not_parented"], deformed
    print("  deformed set                OK -> modifier or armature parenting only")

    # ── 2. What travels with the rig ────────────────────────────────────────
    attached = [o.name for o in pb.attached_meshes(arm)]
    assert attached == ["modifier_bound", "empty_target", "no_modifier",
                        "armature_parented", "bound_not_parented"], attached
    print("  attached set                OK -> empty target and bare parenting kept")

    # The whole point: the two differ, and by exactly the meshes that were lost.
    assert set(attached) - set(deformed) == {"empty_target", "no_modifier"}
    print("  the difference              OK -> exactly the silently dropped kinds")

    # ── 3. A mesh deformed by another rig is not claimed ────────────────────
    assert "deformed_elsewhere" not in attached
    assert "deformed_elsewhere" in [o.name for o in pb.attached_meshes(other)]
    # ...and the other rig does not claim ours merely because it is parented there.
    assert "bound_not_parented" not in [o.name for o in pb.attached_meshes(other)]
    print("  ownership                   OK -> deformation wins over parenting")

    # ── 4. Non-meshes and unrelated objects stay out ────────────────────────
    assert "not_a_mesh" not in attached and "unrelated" not in attached
    print("  filtering                   OK -> non-mesh and unparented excluded")

    # ── 5. rebind retargets, or adds when there is nothing to retarget ──────
    assert pb.rebind(empty_target, arm) is False        # had a modifier already
    assert empty_target.modifiers[0].object is arm
    assert pb.rebind(no_modifier, arm) is True          # gained one
    assert [m.type for m in no_modifier.modifiers] == ['ARMATURE']
    assert no_modifier.modifiers[0].object is arm
    # Retargeting must not stack a second modifier on a mesh that has one.
    assert pb.rebind(modifier_bound, other) is False
    assert len(modifier_bound.modifiers) == 1
    assert modifier_bound.modifiers[0].object is other
    print("  rebind                      OK -> retargets, adds, never duplicates")


if __name__ == "__main__":
    run()
    print("PASS")
