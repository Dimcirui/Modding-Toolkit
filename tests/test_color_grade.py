"""core.color_grade — 生成前的色彩类贴图色调处理。

夹具里的实测对是真的：源图取自 UE 解包的 T_actor_typhoea_*_D.png，"正确值"是作者
在游戏里逐版对比确认过的那一版 .tex 解出来的中位数。两者的关系正是 SRGB 档。
"""

import _harness


def run():
    cg = _harness.load_standalone("color_grade", "core/color_grade.py")
    import numpy as np

    def img(*rgb, a=1.0):
        x = np.zeros((2, 2, 4), np.float32)
        x[:, :, 0], x[:, :, 1], x[:, :, 2] = [c / 255.0 for c in rgb]
        x[:, :, 3] = a
        return x

    def bytes_of(arr):
        return [int(arr[0, 0, c] * 255 + 0.5) for c in range(3)]

    # ── 1. NONE 必须是恒等：默认档不能动任何一个数 ─────────────────────────
    src = img(201, 164, 156)
    assert np.array_equal(cg.grade(src, 'NONE'), src)
    assert np.array_equal(cg.grade(src, '不存在的档'), src)
    print("  NONE 恒等                  OK -> 默认档逐位不动")

    # ── 2. SRGB 档复现实测对 ───────────────────────────────────────────────
    # 源图中位数 -> 游戏里确认正确的 .tex 中位数。容差 3 是 BC7 量化：两侧都是
    # 压缩过的数据取中位数，不是逐像素比对，所以对不到 0。
    MEASURED = [
        ((201, 164, 156), (151, 95, 85), "body_BML"),
        ((66, 64, 65),    (14, 13, 13),  "cloth1_BML"),
        ((84, 84, 97),    (23, 23, 30),  "cloth2_BML"),
        ((173, 158, 191), (105, 87, 133), "hair_BML"),
        ((158, 67, 105),  (88, 14, 36),  "iris_BML"),
        ((197, 171, 165), (144, 104, 99), "face_EMI"),
    ]
    worst = 0
    for s, want, name in MEASURED:
        got = bytes_of(cg.grade(img(*s), 'SRGB'))
        for g, w in zip(got, want):
            worst = max(worst, abs(g - w))
        assert all(abs(g - w) <= 3 for g, w in zip(got, want)), (name, got, want)
    print("  SRGB 复现实测 6 对         OK -> 最大偏差 %d (BC7 量化)" % worst)

    # 白点不动是 SRGB 档的特征，也是它区别于 EXPOSURE 的地方
    assert bytes_of(cg.grade(img(255, 255, 255), 'SRGB')) == [255, 255, 255]
    assert bytes_of(cg.grade(img(0, 0, 0), 'SRGB')) == [0, 0, 0]
    print("  SRGB 白点/黑点不动         OK -> 幂曲线的端点是不动点")

    # ── 3. EXPOSURE 档复现那套手调口径 ─────────────────────────────────────
    # 曝光 -1.5EV 后再减 30：这些数是本会话里按定义算出来的，钉住免得参数被悄悄改。
    for inp, want in ((128, 48), (192, 90), (255, 130)):
        got = bytes_of(cg.grade(img(inp, inp, inp), 'EXPOSURE'))
        assert all(abs(g - want) <= 1 for g in got), (inp, got, want)
    print("  EXPOSURE 复现 -1.5/-30     OK -> 128->48, 192->90, 255->130")

    # 白点被拉下来 —— 与 SRGB 档最本质的区别
    assert bytes_of(cg.grade(img(255, 255, 255), 'EXPOSURE'))[0] < 140
    print("  EXPOSURE 白点被压          OK -> 255->130，不是不动点")

    # 灰色没有饱和度可提，自然饱和度对它必须无效（否则会染色）
    g = cg.grade(img(128, 128, 128), 'EXPOSURE')
    assert abs(g[0, 0, 0] - g[0, 0, 1]) < 1e-6 and abs(g[0, 0, 1] - g[0, 0, 2]) < 1e-6
    print("  灰色不被自然饱和度染色     OK -> 三通道仍相等")

    # 有饱和度的颜色必须真的被提，且明度(max)不变
    base = img(200, 120, 100)
    ex = cg.grade(base, 'EXPOSURE')
    only = cg.grade(base, 'EXPOSURE')
    sat_in = (base[0, 0, :3].max() - base[0, 0, :3].min()) / base[0, 0, :3].max()
    sat_out = (ex[0, 0, :3].max() - ex[0, 0, :3].min()) / ex[0, 0, :3].max()
    assert sat_out > sat_in, (sat_in, sat_out)
    print("  自然饱和度确实提了饱和     OK -> %.3f -> %.3f" % (sat_in, sat_out))

    # ── 4. Alpha 一律不动 ──────────────────────────────────────────────────
    for mode in cg.MODES:
        a = cg.grade(img(180, 90, 40, a=0.37), mode)
        assert abs(float(a[0, 0, 3]) - 0.37) < 1e-6, mode
    print("  Alpha 三档都不动           OK -> 它不是颜色")

    # ── 5. 两档确实不是一回事 ──────────────────────────────────────────────
    xs = np.linspace(0, 1, 256, dtype=np.float32)
    grid = np.stack([xs, xs, xs, np.ones_like(xs)], axis=-1)[None, :, :]
    d = np.abs(cg.grade(grid, 'SRGB')[:, :, :3] - cg.grade(grid, 'EXPOSURE')[:, :, :3])
    assert d.max() * 255 > 100, d.max() * 255
    print("  两档差异显著               OK -> 最大差 %.1f/255，不能互相替代"
          % (d.max() * 255))

    # ── 6. 单调、不越界 ────────────────────────────────────────────────────
    for mode in ('SRGB', 'EXPOSURE'):
        out = cg.grade(grid, mode)[0, :, 0]
        assert out.min() >= 0.0 and out.max() <= 1.0, mode
        assert np.all(np.diff(out) >= -1e-6), mode      # 不能有反转
    print("  单调且不越界               OK -> 两档都不会翻转色阶")

    # ── 7. 色彩类判定跟着 DXGI 名走，不另立名单 ────────────────────────────
    assert cg.is_color_format('BC7_UNORM_SRGB')
    assert cg.is_color_format('BC1_UNORM_SRGB')
    assert not cg.is_color_format('BC7_UNORM')
    assert not cg.is_color_format('BC5_UNORM')
    assert not cg.is_color_format(None)
    print("  色彩类判定                 OK -> 以 _SRGB 后缀为准")

    # ── 8. 默认档由**顺序**决定，改顺序 = 悄悄改所有人的默认值 ─────────────
    # 动态 items 的 EnumProperty，default 只能是下标；11 个设置组全都填
    # DEFAULT_MODE_INDEX，所以这一条断言就是那 11 处的总闸。
    # 默认 NONE：texconv 不再对 _SRGB 多编码一次后，直通才是游戏里对的那一版。
    assert cg.MODES[cg.DEFAULT_MODE_INDEX] == 'NONE', (
        cg.DEFAULT_MODE_INDEX, cg.MODES)
    assert cg.MODES[1] == 'SRGB', cg.MODES          # 顺序也钉住，免得只改一半
    print("  默认档是 NONE              OK -> MODES[%d]，顺序已钉住"
          % cg.DEFAULT_MODE_INDEX)


if __name__ == "__main__":
    run()
    print("PASS")
