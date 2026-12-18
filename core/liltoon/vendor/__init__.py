"""lilToon converter modules, copied unchanged from REE-lilToon (see VENDOR.json).

Do not edit the modules here: change them upstream and run
``scripts/sync_liltoon.py``. ``install_image()`` gives the two modules that draw
images the numpy ``Image`` from ``core.liltoon.pil_shim`` in place of Pillow.
"""

from importlib import import_module


def install_image(image_module=None):
    """Point the vendored modules' ``Image`` at *image_module* (default: the shim)."""
    if image_module is None:
        from ..pil_shim import Image as image_module
    for name in ("lil_mdf_params", "lil_base_textures"):
        import_module(__name__ + "." + name).Image = image_module
