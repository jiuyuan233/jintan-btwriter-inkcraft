"""档案校验 + 坐标映射抽查（不连机器、不上纸）。

用法:
    python _adapt_check.py [--inkcraft DIR]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E

if not __debug__:
    raise SystemExit("请关闭 Python 优化模式再运行自检，以免断言失效。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    root = E.find_inkcraft_root(a.inkcraft)
    E.ensure_backend(root)
    from inkcraft.api.schemas import MachineProfile
    from inkcraft.machine.geometry import page_to_machine, machine_to_page, machine_bounds, axis_signs
    from inkcraft.gcode.compiler import pen_up_command, pen_down_command

    p = E.load_profile(root)

    print("=== 1. 档案通过 MachineProfile 校验 ===")
    print("profile_id :", p.profile_id)
    print("name       :", p.name)
    print("pen.mode   :", p.pen.mode, "| up=", p.pen.z_up_mm, "down=", p.pen.z_down_mm, "feed=", p.pen.z_feed)
    print("origin     :", p.origin, "| x_axis=", p.x_axis, "| y_axis=", p.y_axis)
    print("workspace  :", p.workspace_mm.x, "x", p.workspace_mm.y)
    print("axis_signs :", axis_signs(p), "| machine_bounds:", machine_bounds(p))

    print("\n=== 2. 笔控指令 ===")
    print("抬笔:", pen_up_command(p))
    print("落笔:", pen_down_command(p))

    print("\n=== 3. 页 -> 机器坐标抽查（页 = 190x265）===")
    PW, PH = 190.0, 265.0
    ok_all = True
    for label, (x, y) in {
        "纸张左上角(0,0)": (0.0, 0.0),
        "第一行左端": (17.,31.), "第一行末尾": (173.,31.),
        "第15行末尾": (173.,227.),
        "纸张右下角(190,265)": (190.0, 265.0),
    }.items():
        mx, my = page_to_machine(x, y, PW, PH, p)
        ok = 0 <= mx <= p.workspace_mm.x and 0 <= my <= p.workspace_mm.y
        ok_all = ok_all and ok
        print(f"  {label:22s} -> 机器({mx:7.2f}, {my:7.2f})  在工件区:{ok}")

    print("\n=== 4. 往返一致性 ===")
    max_err = 0.0
    for mx, my in [(0, 0), (120.0, 33.0), (156.0, 196.0)]:
        x, y = machine_to_page(mx, my, PW, PH, p)
        mx2, my2 = page_to_machine(x, y, PW, PH, p)
        err = abs(mx - mx2) + abs(my - my2)
        max_err = max(max_err, err)
        print(f"  机器({mx},{my}) -> 页({x:.2f},{y:.2f}) -> 机器({mx2:.2f},{my2:.2f})  误差={err:.1e}")

    assert ok_all, "坐标映射超出工件区"
    assert max_err < 1e-6, "往返映射误差过大"
    print("\n全部检查完成。")


if __name__ == "__main__":
    main()
