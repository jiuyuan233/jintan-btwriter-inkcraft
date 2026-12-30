"""把 config/jingan_btwriter.json 合并进 InkCraft 的 config/default_profiles.json。

- 首次运行会把原文件备份为 .bak
- 幂等：重复运行只更新同 profile_id 的项
用法:
    python _install_profile.py [--inkcraft DIR]
"""
import argparse
import shutil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    root = E.find_inkcraft_root(a.inkcraft)
    cfg = root / "config" / "default_profiles.json"
    src = E.pack_dir() / "config" / "jingan_btwriter.json"
    if not src.exists():
        src = root / "config" / "jingan_btwriter.json"
    bak = cfg.with_suffix(".json.bak")

    if cfg.exists() and not bak.exists():
        shutil.copy2(cfg, bak)
        print("已备份原文件 ->", bak.name)
    if not cfg.exists():
        # 全新/未初始化：用随包附带的 InkCraft 出厂基线档案（4 个），避免只剩我们的一个
        cfg.parent.mkdir(parents=True, exist_ok=True)
        baseline = []
        for cand in (E.pack_dir() / "config" / "baseline_profiles.json",
                     root / "config" / "default_profiles.json.default"):
            if cand.exists():
                baseline = E.read_json(cand)
                break
        E.write_json(cfg, baseline)
        print("新建", cfg, f"（内置基线 {len(baseline)} 个档案）")

    profiles = E.read_json(cfg)
    if not isinstance(profiles, list):
        raise SystemExit(f"{cfg} 不是数组")
    new = E.read_json(src)
    profiles = [p for p in profiles if p.get("profile_id") != new["profile_id"]]
    profiles.insert(0, new)
    E.write_json(cfg, profiles)

    print(f"已写入 {cfg}")
    print(f"共 {len(profiles)} 个档案：")
    for p in profiles:
        print("  -", p["profile_id"], "|", p["name"])


if __name__ == "__main__":
    main()
