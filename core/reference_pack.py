"""参考模型包：各角色的原版参考 FBX，不随插件发布，单独下载后装进插件目录。

插件只带荒野女体（``assets/reference_skeletons/mhws/MHWilds_Female.fbx``），其他角色的
参考模型由 :mod:`core.shared_ref_mesh` 用荒野女体网格配该角色的静止表骨架代替。装了
包，导入参考模型改回原版 FBX。骨架两条路完全相同（静止表就是由这些 FBX 记下的），
差别只在网格。

包是一个 zip，条目为 ``Modding-Toolkit/assets/reference_skeletons/<游戏>/<文件>.fbx``
（由 ``scripts/build_release.py`` 生成）。安装只取这一种条目：游戏目录必须是插件已有
的参考目录，文件名不含路径，其余条目一律忽略。

发布与更新都不带这些 FBX（``.gitattributes`` 的 export-ignore），更新只合并不删除，
所以装好的包在更新后仍在；残留文件清理（:mod:`core.stale_cleanup`）也不删它们。

不依赖 bpy；按钮在 ``core/reference_pack_ops.py``。
"""

import os
import re
import zipfile

#: 参考目录（相对插件目录）
REFERENCE_DIR = "assets/reference_skeletons/"

#: 插件本体带的那一个 FBX，不属于包
SHARED_FBX = REFERENCE_DIR + "mhws/MHWilds_Female.fbx"

_ENTRY = re.compile(r'^(?:[^/]+/)?assets/reference_skeletons/([A-Za-z0-9_]+)/([^/\\]+\.fbx)$')


def addon_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rest_table(rel):
    """参考 FBX *rel* 旁的静止表路径（相对插件目录）。"""
    return os.path.splitext(rel)[0] + ".rest.json"


def is_pack_file(rel, shipped):
    """*rel*（相对插件目录，``/`` 分隔）是否为参考模型包中的文件：参考目录下的 FBX，
    不是荒野女体，且它的静止表在 *shipped*（本版发布的文件集合）中。没有静止表的旧
    FBX（已删除的参考骨架）不算。"""
    return (rel.startswith(REFERENCE_DIR) and rel.lower().endswith(".fbx")
            and rel != SHARED_FBX and rest_table(rel) in shipped)


def plan_install(names, root=None):
    """``[(zip 条目, 目标绝对路径)]``：zip 中可以安装的条目。"""
    root = root or addon_root()
    ref_root = os.path.join(root, *REFERENCE_DIR.strip("/").split("/"))
    out = []
    for n in names:
        m = _ENTRY.match(n)
        if not m:
            continue
        sub, fname = m.groups()
        if (REFERENCE_DIR + sub + "/" + fname) == SHARED_FBX:
            continue
        if not os.path.isdir(os.path.join(ref_root, sub)):
            continue
        out.append((n, os.path.join(ref_root, sub, fname)))
    return out


def install(zip_path, root=None):
    """把 *zip_path* 中的参考 FBX 解到插件目录，返回装入的文件数。"""
    with zipfile.ZipFile(zip_path) as z:
        plan = plan_install(z.namelist(), root)
        for entry, dest in plan:
            tmp = dest + ".part"
            with z.open(entry) as src, open(tmp, "wb") as dst:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    dst.write(chunk)
            os.replace(tmp, dest)
    return len(plan)


def installed(root=None):
    """已装的包内 FBX（相对插件目录）。"""
    root = root or addon_root()
    ref_root = os.path.join(root, *REFERENCE_DIR.strip("/").split("/"))
    out = []
    if not os.path.isdir(ref_root):
        return out
    for sub in sorted(os.listdir(ref_root)):
        d = os.path.join(ref_root, sub)
        if not os.path.isdir(d):
            continue
        files = set(os.listdir(d))
        shipped = {REFERENCE_DIR + sub + "/" + f for f in files}
        for f in sorted(files):
            rel = REFERENCE_DIR + sub + "/" + f
            if is_pack_file(rel, shipped):
                out.append(rel)
    return out
