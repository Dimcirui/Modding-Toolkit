"""「安装参考模型包」按钮，放在插件偏好里。安装逻辑见 core/reference_pack.py。"""

import bpy

from . import reference_pack
from .i18n import T


class MODDER_OT_InstallReferencePack(bpy.types.Operator):
    bl_idname = "modder.install_reference_pack"
    bl_label = "Install Reference Model Pack"
    #: 不进撤销栈：写的是插件目录里的文件
    bl_options = {'REGISTER'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.zip", options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.reference_pack.desc")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        try:
            n = reference_pack.install(self.filepath)
        except Exception as e:      # 不是 zip、读不了、写不进插件目录
            self.report({'ERROR'}, T("core.reference_pack.failed").format(err=e))
            return {'CANCELLED'}
        if n == 0:
            self.report({'ERROR'}, T("core.reference_pack.empty"))
            return {'CANCELLED'}
        self.report({'INFO'}, T("core.reference_pack.done").format(n=n))
        return {'FINISHED'}


def draw_preferences_row(layout):
    box = layout.box()
    n = len(reference_pack.installed())
    box.label(text=T("core.reference_pack.status").format(n=n) if n
              else T("core.reference_pack.none"), icon='INFO')
    box.operator(MODDER_OT_InstallReferencePack.bl_idname,
                 text=T("core.reference_pack.button"), icon='IMPORT')


classes = [MODDER_OT_InstallReferencePack]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
