"""快速制作工作区：项目文件夹里识别已有 modinfo -- core.quick_make.adopt_existing_mod。

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_quick_make_modinfo.py

Needs this addon (Modding-Toolkit-dev) in the 5.1 user addons.
"""
import bpy, addon_utils, importlib, os, tempfile, shutil
MOD = "Modding-Toolkit-dev"
addon_utils.enable(MOD, default_set=True)
qm = importlib.import_module(MOD + ".core.quick_make")
tmp = tempfile.mkdtemp()
def mk(folder, info, nfiles):
    os.makedirs(os.path.join(folder, "natives", "x"), exist_ok=True)
    with open(os.path.join(folder, "modinfo.ini"), "w", encoding="utf-8") as f:
        f.write("\r\n".join(f"{k}={v}" for k, v in info.items()) + "\r\n")
    open(os.path.join(folder, "cover.png"), "w").close()
    for i in range(nfiles):
        open(os.path.join(folder, "natives", "x", f"f{i}.mesh"), "w").close()
ok = True
def check(label, cond, extra=""):
    global ok
    ok &= bool(cond); print("[MI]", "OK " if cond else "BAD", label, extra)
# 1: project with main + fake-bone add-on (add-on has more files) -> main
p1 = os.path.join(tmp, "p1")
mk(os.path.join(p1, "Shinano"), {"name": "Shinano", "author": "A", "version": "v1.2.0", "description": "d"}, 3)
mk(os.path.join(p1, "Shinano FakeBone"), {"name": "Shinano FakeBone", "Requirement": "Shinano", "addonfor": "Shinano"}, 9)
m = qm.pick_mod(qm.find_mods(p1)); check("main beats add-on", os.path.basename(m["folder"]) == "Shinano")
# 2: two independent mods -> more files
p2 = os.path.join(tmp, "p2")
mk(os.path.join(p2, "A"), {"name": "A"}, 2); mk(os.path.join(p2, "B"), {"name": "B"}, 5)
m = qm.pick_mod(qm.find_mods(p2)); check("most files", os.path.basename(m["folder"]) == "B")
# 3: only an add-on depending on something absent, plus a plain mod -> plain mod
p3 = os.path.join(tmp, "p3")
mk(os.path.join(p3, "Addon"), {"name": "Addon", "addonfor": "Missing"}, 8); mk(os.path.join(p3, "Plain"), {"name": "Plain"}, 1)
m = qm.pick_mod(qm.find_mods(p3)); check("non add-on over add-on", os.path.basename(m["folder"]) == "Plain")
# 4: empty folder -> None
p4 = os.path.join(tmp, "p4"); os.makedirs(p4)
check("no modinfo", qm.pick_mod(qm.find_mods(p4)) is None)
# 5: property update on both workspaces, picking the mod folder itself and its parent
sc = bpy.context.scene
for attr in ("mhws_quick_ws", "re4_quick_ws"):
    ws = getattr(sc, attr, None)
    if ws is None:
        check(attr + " exists", False); continue
    ws.mod_name = "Old"; ws.mods_dir = p1 + os.sep
    check(attr + " parent picked", ws.mod_name == "Shinano" and os.path.normpath(ws.mods_dir) == os.path.normpath(p1)
          and ws.version == "v1.2.0" and ws.author == "A", (ws.mods_dir, ws.mod_name, ws.version))
    ws.mod_name = "Old"; ws.mods_dir = os.path.join(p1, "Shinano")
    check(attr + " mod itself picked", ws.mod_name == "Shinano" and os.path.normpath(ws.mods_dir) == os.path.normpath(p1),
          (ws.mods_dir, ws.mod_name))
    check(attr + " mod_folder", os.path.normpath(qm.mod_folder(ws)) == os.path.normpath(os.path.join(p1, "Shinano")))
    ws.mod_name = "Keep"; ws.mods_dir = p4 + os.sep
    check(attr + " empty folder keeps name", ws.mod_name == "Keep")
# 6: names: ASCII folders and zips, game paths that do not collide
fn = qm.folder_name
check("chinese folder", fn("夏日泳装 v2") == "XiaRiYongZhuang v2", fn("夏日泳装 v2"))
check("ascii unchanged", fn("My Mod v1.0") == "My Mod v1.0")
check("bad chars", fn('A:B*C?') == "A_B_C_")
check("reserved", fn("con") == "con_" and fn("NUL.txt") == "NUL.txt_")
check("emoji hashed", fn("💖").startswith("Mod_") and fn("💖") != fn("🌟"))
check("folder ascii", all(ord(c) < 128 for c in fn("明日方舟·阿米娅 ★")))
check("length", len(fn("长" * 200)) <= qm.MAX_NAME)
sl = qm.ascii_slug
check("slug differs", sl("夏日泳装", "Mod") != sl("冬日泳装", "Mod"), (sl("夏日泳装", "Mod"), sl("冬日泳装", "Mod")))
check("slug ascii kept", sl("My Mod", "Mod") == "My_Mod")
check("slug empty", sl("", "QuickMake") == "QuickMake")
check("slug emoji", sl("💖", "") .startswith("Mod_") and sl("💖", "", prefix="Author").startswith("Author_"))
# 7: a mod whose modinfo name is Chinese, in its transliterated folder
p5 = os.path.join(tmp, "p5")
mk(os.path.join(p5, "XiaRiYongZhuang"), {"name": "夏日泳装", "author": "某人"}, 2)
ws = sc.mhws_quick_ws
ws.mods_dir = p5 + os.sep
check("chinese modinfo name kept", ws.mod_name == "夏日泳装" and ws.author == "某人", (ws.mod_name, ws.author))
check("chinese mod_folder", os.path.basename(qm.mod_folder(ws)) == "XiaRiYongZhuang")
zp = qm.make_zip(ws, qm.mod_folder(ws), "MHWilds")
check("zip ascii", all(ord(c) < 128 for c in os.path.basename(zp)), os.path.basename(zp))
shutil.rmtree(tmp)
print("[MI] ALL", "PASS" if ok else "FAIL")
if not ok:
    raise SystemExit(1)
