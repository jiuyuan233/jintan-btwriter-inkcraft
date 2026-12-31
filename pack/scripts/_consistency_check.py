"""一致性自检（不连机器、不上纸）。

检查：
 A. pack 里的关键文件是否齐全
 B. 档案名在 json / InkCraft default_profiles.json / app.db 三处是否一致（若已安装）
 C. 关键参数是否为预期值
 D. app.db 有无重复行、是否只有一个 active

用法:
    python _consistency_check.py [--inkcraft DIR]
"""
import argparse,json,filecmp
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E

EXPECT = {"origin": "top_left", "x_axis": "right", "y_axis": "down"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    fail = []
    pack = E.pack_dir()

    print("=== A. pack 文件齐全性 ===")
    required = [
        pack / "config" / "jingan_btwriter.json",
        pack / "data" / "presets" / "gaozhi_15.json",
        pack / "scripts" / "convert_gfonts.py",
        pack / "scripts" / "gfont_to_hwfont.py",
        pack / "scripts" / "precheck.py",
    ]
    for f in required:
        ok = f.exists()
        print(f"  {f.relative_to(pack)}  存在={ok}")
        if not ok:
            fail.append(f"缺少 {f}")

    print("\n=== B/C. 档案名字与关键参数 ===")
    prof_json = E.read_json(pack / "config" / "jingan_btwriter.json")
    print("  档案名:", prof_json["name"])
    for k, v in EXPECT.items():
        got = prof_json[k]
        print(f"  {k} = {got}（期望 {v}）")
        if got != v:
            fail.append(f"{k} 不是 {v}")
    pen = prof_json["pen"]
    print(f"  pen: mode={pen['mode']} up={pen['z_up_mm']} down={pen['z_down_mm']}")
    if pen["mode"] != "z":
        fail.append("pen.mode 不是 z")
    if (pen["z_up_mm"],pen["z_down_mm"]) != (0,8):
        fail.append("本机参考值应为 0/8")

    # 若找到 InkCraft，则核对三处一致性
    root = None
    try:
        root = E.find_inkcraft_root(a.inkcraft)
    except SystemExit:
        print("  (未找到 InkCraft 安装，跳过三处一致性检查)")
    if root:
        for rel in ['config/jingan_btwriter.json','data/presets/gaozhi_15.json']:
            if not (root/rel).exists() or E.read_json(root/rel)!=E.read_json(pack/rel):fail.append('缺少或不同: '+rel)
        for src in [pack/'scripts/precheck.py',*list((pack/'daily').glob('*.bat')),*list((pack.parent/'fonts').glob('*.hwfont'))]:
            dst=(root/'fonts' if src.suffix=='.hwfont' else root)/src.name
            if not dst.exists() or not filecmp.cmp(src,dst,shallow=False):fail.append('文件内容不一致: '+str(dst))
        for rel in ('config/default_profiles.json','data/app.db'):
            if not (root/rel).exists():fail.append('缺少 '+rel)
        defs_path = root / "config" / "default_profiles.json"
        names = {prof_json["name"]}
        if defs_path.exists():
            defs = E.read_json(defs_path)
            hit = next((x for x in defs if x.get("profile_id") == prof_json["profile_id"]), None)
            if hit:
                print("  default_profiles.json:", hit["name"])
                names.add(hit["name"])
                if hit!=prof_json or sum(p["profile_id"]==prof_json["profile_id"] for p in defs)!=1:fail.append("默认档案参数不一致或重复")
            else:
                fail.append("default_profiles.json 里没有该档案")
        db_path = root / "data" / "app.db"
        if db_path.exists():
            con = sqlite3.connect(db_path.as_uri()+"?mode=ro",uri=True)
            row = con.execute("SELECT name, is_active, config_json FROM machine_profiles WHERE profile_id=?",
                              (prof_json["profile_id"],)).fetchone()
            cnt = con.execute("PRAGMA integrity_check").fetchone()[0]
            rows = con.execute("SELECT profile_id, is_active FROM machine_profiles").fetchall()
            con.close()
            if row:
                print("  app.db:", row[0], "| active=", row[1])
                names.add(row[0])
                if any(json.loads(row[2]).get(k)!=v for k,v in prof_json.items()):fail.append("数据库机型参数不一致")
                if row[1] != 1:
                    fail.append("app.db 里该档案不是 active")
            else:
                fail.append("app.db 里没有该档案")
            print("  app.db integrity:", cnt)
            dup = [k for k, v in Counter(r[0] for r in rows).items() if v > 1]
            print("  档案数:", len(rows), "| 重复:", dup or "无")
            if cnt != "ok":
                fail.append("app.db integrity 非 ok")
            if dup:
                fail.append(f"app.db 重复档案: {dup}")
            if sum(1 for r in rows if r[1] == 1) != 1:
                fail.append("active 档案不是恰好 1 个")
        if len(names) != 1:
            fail.append(f"档案名不一致: {names}")

    print("\n" + ("全部通过" if not fail else "存在问题:\n  - " + "\n  - ".join(fail)))
    sys.exit(0 if not fail else 1)


if __name__ == "__main__":
    main()
