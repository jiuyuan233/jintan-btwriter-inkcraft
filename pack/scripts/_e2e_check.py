"""端到端：构造一页模拟方框，用 InkCraft 真实编译器生成 G-code，
检查坐标在工件区、Z 只有抬/落两档、越界会被拦截。

用法:
    python _e2e_check.py [--inkcraft DIR]
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E

if not __debug__:
    raise SystemExit("请关闭 Python 优化模式再运行自检，以免断言失效。")


def box(cx, cy, size=5.0):
    h = size / 2
    pts = []
    for dx, dy in [(-h, -h), (h, -h), (h, h), (-h, h), (-h, -h)]:
        pts += [cx + dx, cy + dy]
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    root = E.find_inkcraft_root(a.inkcraft)
    E.ensure_backend(root)
    from inkcraft.api.schemas import ComposedPage, StrokeItem, PageStats
    from inkcraft.gcode.compiler import compile_page_gcode, WorkspaceBoundsError

    p = E.load_profile(root)
    PW, PH = 190.0, 265.0

    strokes, sid = [], 0
    for row in range(15):
        for col in range(4):
            x = 15.0 + col * 6.0
            y = 10.0 + row * 14.0
            strokes.append(StrokeItem(id=sid, pts=box(x, y), pen=0))
            sid += 1

    page = ComposedPage(page_index=0, width_mm=PW, height_mm=PH, strokes=strokes,
                        stats=PageStats(stroke_count=len(strokes)))
    res = compile_page_gcode(page, p, validate_bounds=True)
    lines = res.lines if hasattr(res, "lines") else res["lines"]

    xs, ys, zs = [], [], []
    for l in lines:
        mx = re.search(r"X(-?\d+\.?\d*)", l)
        my = re.search(r"Y(-?\d+\.?\d*)", l)
        mz = re.search(r"Z(-?\d+\.?\d*)", l)
        if mx: xs.append(float(mx.group(1)))
        if my: ys.append(float(my.group(1)))
        if mz: zs.append(float(mz.group(1)))

    print(f"笔画数 {len(strokes)}，G-code {len(lines)} 行")
    print(f"X {min(xs):.2f}..{max(xs):.2f}  Y {min(ys):.2f}..{max(ys):.2f}  Z={sorted(set(round(z,3) for z in zs))}")
    ok_x = min(xs) >= -0.01 and max(xs) <= p.workspace_mm.x + 0.01
    ok_y = min(ys) >= -0.01 and max(ys) <= p.workspace_mm.y + 0.01
    ok_z = set(round(z, 3) for z in zs) == {p.pen.z_up_mm, p.pen.z_down_mm}
    print("坐标在工件区:", ok_x and ok_y, "| Z 仅抬/落:", ok_z)

    print("\n越界保护测试：")
    bad = ComposedPage(page_index=0, width_mm=PW, height_mm=PH,
                       strokes=[StrokeItem(id=0, pts=[400.0, 400.0, 500.0, 500.0], pen=0)],
                       stats=PageStats(stroke_count=1))
    blocked = False
    try:
        compile_page_gcode(bad, p, validate_bounds=True)
    except WorkspaceBoundsError as e:
        blocked = True
        print("  已拦截:", type(e).__name__)
    assert blocked, "越界未被拦截"
    assert ok_x and ok_y and ok_z, "校验未通过"
    print("\nE2E 通过")


if __name__ == "__main__":
    main()
