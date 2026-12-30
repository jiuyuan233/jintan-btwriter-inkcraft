"""模拟「全新电脑」：构造一个最小假 InkCraft 目录（带 .venv 标记、backend/inkcraft 标记、空 config/db），
跑一键安装 + 三项自检，验证可移植性。

用法: python tools/simulate_fresh.py [--keep]
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(desc, args):
    print(f"\n--- {desc} ---")
    r = subprocess.run([PY] + args, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
    out = (r.stdout or "") + (r.stderr or "")
    print(out.strip()[:2000])
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="fake_inkcraft_"))
    # 造出 find_inkcraft_root 需要的标记
    (tmp / "backend" / "inkcraft").mkdir(parents=True)
    (tmp / ".venv").mkdir()
    (tmp / "config").mkdir()
    (tmp / "data").mkdir()
    (tmp / "fonts").mkdir()
    print("假 InkCraft 目录:", tmp)

    rc = run("install_all", ["pack/scripts/install_all.py", "--inkcraft", str(tmp)])
    ok_install = rc == 0

    # install_all 第4步需要 import inkcraft，这里会失败（假目录没有真包），属预期
    print("\n(说明：假目录没有真实 InkCraft Python 包，install_all 的环境自检会失败——这是预期的)")

    # 检查档案是否已合并
    import json
    defs = json.loads((tmp / "config" / "default_profiles.json").read_text(encoding="utf-8"))
    has_profile = any(p["profile_id"] == "jingan_btwriter_z" for p in defs)
    has_preset = (tmp / "data" / "presets" / "gaozhi_15.json").exists()
    print(f"\n档案已合并: {has_profile} | 模板已复制: {has_preset}")

    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print("保留目录:", tmp)

    assert has_profile, "档案未合并"
    assert has_preset, "模板未复制"
    print("\n可移植性检查通过。")


if __name__ == "__main__":
    main()
