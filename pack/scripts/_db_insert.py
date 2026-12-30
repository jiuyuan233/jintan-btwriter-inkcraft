"""把 jingan_btwriter.json 写进 InkCraft 的 data/app.db 并设为当前机型。

健壮性：即使 app.db 不存在/为空（还没启动过 InkCraft），也会先按
default_profiles.json seed 全部档案，再写入并设为当前，不会只剩一个档案。

用法:
    python _db_insert.py [--inkcraft DIR]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    root = E.find_inkcraft_root(a.inkcraft)
    E.ensure_backend(root)
    from inkcraft.core.db import Database

    prof = E.load_profile(root)
    db = Database(root / "data" / "app.db",
                  default_profiles_path=root / "config" / "default_profiles.json")
    db.upsert_profile(prof, set_active=True)

    active_id, profiles = db.list_profiles()
    print("现在 active:", active_id)
    for p in profiles:
        mark = "  <== 当前" if p.profile_id == active_id else ""
        print(f"  - {p.profile_id} | {p.name}{mark}")

    assert active_id == prof.profile_id, "BtWriter 未设为当前"
    assert len(profiles) >= 1
    print(f"\n共 {len(profiles)} 个档案，BtWriter 已设为当前。")


if __name__ == "__main__":
    main()
