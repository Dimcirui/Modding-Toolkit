"""清掉已安装插件目录里的残留文件。

    python scripts/clean_stale_install.py                     # 只看，不动（默认）
    python scripts/clean_stale_install.py --delete            # 真删
    python scripts/clean_stale_install.py --install-dir D:/x  # 指定别的安装目录

**为什么需要这个：**`addon_updater` 的更新走的是 ``deep_merge_directory``，即「覆盖 +
新增，从不删除」，而且 ``clean_install`` 这个属性带 ``options={'HIDDEN'}``、默认 False，
UI 里根本没得选。所以每一次版本里删掉的文件都会**永远留在用户的安装目录里**。

判据是机械的：**``git archive HEAD`` 之外的一切都是残留**。发布 zip 本来就是
``git archive HEAD`` 打的（见 ``scripts/build_release.py``），所以「干净安装应该有哪些
文件」就是这份归档的文件列表（跟踪的文件减去 ``.gitattributes`` 里 export-ignore 的
tests/、scripts/），不需要另外维护一张过时文件清单 —— 那种清单只会漂移。

⚠ **``assets/presets/`` 整个目录不碰。** 骨骼预设有编辑器，用户会往里存自己的东西；
自建的预设按上面的判据恰好也算「残留」。这些只列出来，让人自己看。同理不碰
``*updater*``（更新器自己的状态与备份）。
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Windows 控制台默认不是 UTF-8，中文说明会变成乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_INSTALL = os.path.join(
    os.environ.get("APPDATA", ""), "Blender Foundation", "Blender", "4.3",
    "scripts", "addons", "Modding-Toolkit")

#: 前缀命中就只报告、不删除。见模块开头的说明。
KEEP_PREFIXES = ("assets/presets/",)


def _is_updater(rel):
    return "updater" in rel.split("/")[0].lower()


def tracked_files():
    """``git archive HEAD`` 里的文件集合，即发布 zip 的内容（不含 MANIFEST.txt）。
    读归档而不是 ``git ls-files``：后者也列出 export-ignore 的 tests/、scripts/。"""
    out = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT,
                         capture_output=True)
    if out.returncode != 0:
        sys.exit("git archive 失败，确认这是仓库检出目录")
    with tarfile.open(fileobj=io.BytesIO(out.stdout), encoding="utf-8") as tar:
        return {m.name for m in tar.getmembers() if m.isfile()}


def scan(install_dir):
    """``(orphans, keep_listed, pycache_dirs)``，路径都是相对 install_dir 的。"""
    repo = tracked_files()
    orphans, keep_listed, pycache = [], [], []
    for root, dirs, files in os.walk(install_dir):
        rel_root = os.path.relpath(root, install_dir).replace("\\", "/")
        rel_root = "" if rel_root == "." else rel_root + "/"
        for d in list(dirs):
            if d == "__pycache__":
                pycache.append(rel_root + d)
                dirs.remove(d)
        for f in files:
            rel = rel_root + f
            if rel in repo or _is_updater(rel):
                continue
            (keep_listed if rel.startswith(KEEP_PREFIXES) else orphans).append(rel)
    return sorted(orphans), sorted(keep_listed), sorted(pycache)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--install-dir", default=DEFAULT_INSTALL)
    ap.add_argument("--delete", action="store_true", help="真的删除（默认只列出来）")
    args = ap.parse_args()

    if not os.path.isdir(args.install_dir):
        sys.exit(f"安装目录不存在: {args.install_dir}")

    orphans, keep_listed, pycache = scan(args.install_dir)

    groups = {}
    for rel in orphans:
        top = rel.split("/")[0]
        n, s = groups.get(top, (0, 0))
        groups[top] = (n + 1, s + os.path.getsize(os.path.join(args.install_dir, rel)))

    total = sum(s for _n, s in groups.values())
    print(f"安装目录: {args.install_dir}")
    print(f"残留 {len(orphans)} 个文件，共 {total / 1e6:.1f} MB\n")
    print(f"{'MB':>9}  {'文件数':>6}  顶层路径")
    for top, (n, s) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
        print(f"{s / 1e6:9.2f}  {n:6}  {top}")

    if keep_listed:
        print(f"\n以下在 {'/'.join(KEEP_PREFIXES)} 下，不会删，请自行确认是不是你自己建的：")
        for rel in keep_listed:
            print("   ", rel)

    print(f"\n另有 {len(pycache)} 个 __pycache__ 目录（重新生成即可，会一并删除）")

    if not args.delete:
        print("\n这是预览。确认无误后加 --delete 真正执行。")
        return

    for rel in orphans:
        os.remove(os.path.join(args.install_dir, rel))
    for rel in pycache:
        shutil.rmtree(os.path.join(args.install_dir, rel), ignore_errors=True)
    # 删文件之后留下的空目录一并收掉
    for root, dirs, files in os.walk(args.install_dir, topdown=False):
        if root != args.install_dir and not os.listdir(root):
            os.rmdir(root)
    print(f"\n已删除 {len(orphans)} 个文件 + {len(pycache)} 个 __pycache__，"
          f"释放约 {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
