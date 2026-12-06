"""导出前检查 v2 的报告层与两条新规则。

- core.pre_export_report：归并成大类 / 子组 / 条目、跨部位去重、摘要只数类与条
- core.pre_export_check.normalize_tex_path：与上游 fixTexPath 对拍——跑的是
  上游检出里的原始源码，不是这里抄的一份
- core.pre_export_check.pair_unmatched：改名改一半的两条合成一对

设计依据见 docs/pre_export_check_plan.md §1-§2、§3.6。
"""

import ast
import os
import types
from pathlib import PureWindowsPath

import _harness

#: 一切以 GitHub 上游为准（用户决定），所以只读这份检出，不读本机安装的插件
UPSTREAM_REME = os.path.join("E:", os.sep, "Data", "Github", "Python", "RE-Mesh-Editor")


def report():
    pr = _harness.load_standalone("pre_export_report", "core/pre_export_report.py")
    F = pr.finding

    findings = [
        # 同一张贴图五个部位都缺：一条，列出部位
        *[F('tex', 'tex_missing', 'Art/a.tex', key='Art/a.tex', part=p, objects=[p + '_mat'])
          for p in ('身体', '腰部')],
        F('tex', 'tex_not_pow2', '1000×1024  Art/b.tex', key='Art/b.tex', part='身体'),
        F('mat', 'mat_unused', 'Hair', part='头部'),
        F('mat', 'multi', 'x', severity=pr.INFO, part='头部'),
        F('bone', 'unweighted', 'Body — 123', part='身体'),
    ]
    rep = pr.build_report(findings, ('tex_missing', 'tex_not_pow2'))

    assert [c['code'] for c in rep] == ['tex', 'mat', 'bone'], [c['code'] for c in rep]
    tex = rep[0]
    assert tex['count'] == 2, tex['count']
    missing = tex['groups'][0]
    assert missing['sub'] == 'tex_missing' and len(missing['items']) == 1
    assert missing['items'][0]['parts'] == ['身体', '腰部']
    assert tex['objects'] == ['身体_mat', '腰部_mat']
    print("  跨部位去重                   OK -> 两个部位缺同一张图算一条，部位合并")

    mat = rep[1]
    assert [g['sub'] for g in mat['groups']] == ['mat_unused', 'multi'], "错误要排在提示前"
    assert mat['severity'] == pr.ERROR
    info_only = pr.build_report([F('mat', 'multi', 'x', severity=pr.INFO)])
    assert info_only[0]['severity'] == pr.INFO
    print("  严重度                       OK -> 错误先于提示；只有提示的类算提示")

    assert pr.summary(rep) == (3, 1), pr.summary(rep)
    # 顶点数写在文字里，不进计数：v1 就是把它加进总数，一块网格报「3000+ 处问题」
    many = pr.build_report([F('bone', 'unweighted', 'Body — 3000 个顶点')])
    assert pr.summary(many) == (1, 0) and many[0]['count'] == 1
    print("  摘要只数类与条               OK -> 3 类需要处理 · 1 条提示；顶点数不进计数")

    assert pr.parts_with_errors(rep) == {'身体', '腰部', '头部'}
    assert pr.parts_with_errors(info_only) == set()
    print("  有错误的部位                 OK -> 只有提示的部位不标")

    one = {'text': 'Art/b.tex', 'parts': ['身体']}
    two = {'text': 'Art/a.tex', 'parts': ['身体', '腰部']}
    none = {'text': 'Art/c.tex', 'parts': []}
    assert pr.item_line(one) == '身体 · Art/b.tex'
    assert pr.item_line(two, used_by=' — {parts}在用', joiner='、') == 'Art/a.tex — 身体、腰部在用'
    assert pr.item_line(none) == 'Art/c.tex'
    print("  条目行                       OK -> 单部位前缀、多部位后缀、单对无部位")


def _upstream_fix_tex_path():
    """上游 fixTexPath + splitNativesPath 的原始源码，在 Windows 路径语义下执行。

    用户的环境是 Windows：上游的 ``path.replace(os.sep, "/")`` 在那里换的是反斜杠，
    ``str(Path(...))`` 拼回来的也是反斜杠，所以这里固定用 PureWindowsPath 与
    ``sep='\\\\'``，结果不随跑测试的机器变。
    """
    def extract(relpath, name):
        src = open(os.path.join(UPSTREAM_REME, relpath), encoding="utf-8").read()
        node = next(n for n in ast.parse(src).body
                    if isinstance(n, ast.FunctionDef) and n.name == name)
        return ast.get_source_segment(src, node)

    ns = {'Path': PureWindowsPath, 'os': types.SimpleNamespace(sep='\\')}
    exec(extract("modules/gen_functions.py", "splitNativesPath"), ns)
    exec(extract("modules/mdf/blender_re_mdf.py", "fixTexPath"), ns)
    return ns['fixTexPath']


def tex_path():
    pc = _harness.load_standalone("pre_export_check", "core/pre_export_check.py")
    cases = [
        "Art/Model/ch03/body_ALBD.tex",
        "Art\\Model\\ch03\\body_ALBD.tex",
        "Art/Model/ch03/body_ALBD.tex.241106027",
        "natives/STM/Art/Model/body_ALBD.tex",
        "NATIVES/stm/Art/Model/body_ALBD.tex.241106027",
        "E:/mod/re_chunk_000/natives/STM/Art/x_NRRO.tex",
        "Art/mynatives/x.tex",               # 子串不是整段：上游原样保留
        "Art/Model/body_ALBD",               # 没扩展名：补 .tex
        "Art/Model/body_ALBD.png",           # 上游写成 .png.tex，照样判
        "Art/Model/body_ALBD.TEX",           # 大小写敏感：上游写成 .TEX.tex
        "Art/Model/body.rtex",
        "/Art/Model/body_ALBD.tex",
    ]
    if not os.path.isdir(UPSTREAM_REME):
        print("  贴图路径规范化 vs 上游       SKIP -> 找不到上游检出 " + UPSTREAM_REME)
    else:
        upstream = _upstream_fix_tex_path()
        for raw in cases:
            want = upstream(raw).replace('\\', '/').lstrip('/')
            got = pc.normalize_tex_path(raw)
            assert got == want, f"{raw!r}: 本地 {got!r}，上游 {want!r}"
        print("  贴图路径规范化 vs 上游       OK -> %d 条与上游 fixTexPath 一致" % len(cases))

    # 两处有意的不同：空路径留空（要单独归类），开头的 / 去掉
    assert pc.normalize_tex_path("") == "" and pc.normalize_tex_path("   ") == ""
    assert pc.normalize_tex_path("/Art/a.tex") == "Art/a.tex"
    print("  有意的两处不同               OK -> 空路径保持空，开头 / 去掉")


def pairing():
    pc = _harness.load_standalone("pre_export_check", "core/pre_export_check.py")
    P = pc.pair_unmatched

    # 大小写不同：配对
    pairs, rm, ru = P([("G0__Skin", "Skin")], ["skin", "Hair"])
    assert pairs == [("G0__Skin", "Skin", "skin")] and rm == [] and ru == ["Hair"]
    # 合法化后相同
    pairs, rm, ru = P([("G0__Mat Body", "Mat Body"), ("G1__X", "X")], ["Mat_Body", "Y", "Z"])
    assert ("G0__Mat Body", "Mat Body", "Mat_Body") in pairs
    assert rm == [("G1__X", "X")] and sorted(ru) == ["Y", "Z"], (rm, ru)
    # 两边各剩一个：认作改名改了一半
    pairs, rm, ru = P([("G0__Old", "Old")], ["New"])
    assert pairs == [("G0__Old", "Old", "New")] and not rm and not ru
    # 各剩多个时不瞎配
    pairs, rm, ru = P([("a", "A1"), ("b", "B1")], ["C", "D"])
    assert pairs == [] and len(rm) == 2 and len(ru) == 2
    print("  对不上的配对                 OK -> 大小写 / 合法化后相同 / 两边各剩一个；多对多不配")


if __name__ == "__main__":
    report()
    tex_path()
    pairing()
    print("PASS")
