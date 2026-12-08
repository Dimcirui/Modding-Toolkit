from . import (operators, tex_config, batch_export, batch_import, mdf_tex_processor, mdf_tex_processor_ui,
               mdf_generator, mdf_generator_ui, mdf_material_convert)


def register():
    operators.register()
    tex_config.register()
    batch_export.register()
    batch_import.register()
    mdf_tex_processor.register()
    mdf_tex_processor_ui.register()
    mdf_generator.register()
    mdf_generator_ui.register()
    mdf_material_convert.register()


def unregister():
    mdf_material_convert.unregister()
    mdf_generator_ui.unregister()
    mdf_generator.unregister()
    mdf_tex_processor_ui.unregister()
    mdf_tex_processor.unregister()
    batch_import.unregister()
    batch_export.unregister()
    tex_config.unregister()
    operators.unregister()
