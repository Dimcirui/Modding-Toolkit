"""Reading Unity sources without Unity: FBX object IDs, prefab state, and importing
the models a prefab shows.

``fbx_ids``: the fileIDs Unity gives a model's objects (XXH64 of type + path), so a
prefab's references to FBX bones resolve to names.  ``fbx_tree``: the node tree of
a binary FBX.  ``prefab_scene``: a prefab with its nested prefabs and model
instances resolved, overrides applied.  ``import_ops``: quick make's import step.
"""
