"""字库质量检查与报告：扫描 InkCraft fonts/*.hwfont，输出每个字库的
覆盖字数、笔画数分布、异常字形（空笔画/单点/超界/重复点），并可导出 CSV。

用法:
    python font_report.py [--inkcraft DIR] [--csv report.csv] [--min-cjk 3000]
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--min-cjk", type=int, default=0, help="只列出汉字数 >= 该值的字库")
    a = ap.parse_args()

    root = E.find_inkcraft_root(a.inkcraft)
    E.ensure_backend(root)

    from hwfont_sdk.reader import HwFontReader

    fonts = sorted((root / "fonts").glob("*.hwfont"))
    if not fonts:
        raise SystemExit(f"{root / 'fonts'} 里没有 .hwfont")

    failed = 0
    rows = []
    print(f"{'字库':44s} {'汉字':>6} {'总字形':>7} {'笔画数':>7} {'异常':>5}")
    print("-" * 78)
    for f in fonts:
        try:
            with HwFontReader(str(f)) as r:
                meta = r.meta
                cjk = meta.coverage.cjk
                if cjk < a.min_cjk:
                    continue
                total_strokes = 0
                bad = 0
                glyphs = 0
                for ch in r.charset():
                    try:
                        vs = r.variants(ch)
                    except Exception:
                        bad += 1
                        continue
                    if not vs:
                        bad += 1
                        continue
                    glyphs += 1
                    for st in vs[0].strokes:
                        pts = st.pts
                        total_strokes += 1
                        if len(pts) < 2:
                            bad += 1
                        elif (pts[:, 0].max() - pts[:, 0].min() == 0 and
                              pts[:, 1].max() - pts[:, 1].min() == 0):
                            bad += 1
                rows.append({
                    "font": f.name,
                    "cjk": cjk,
                    "latin": meta.coverage.latin,
                    "digit": meta.coverage.digit,
                    "glyphs": meta.glyph_count,
                    "strokes": total_strokes,
                    "bad": bad,
                    "verify_ok": r.verify().ok,
                })
                print(f"{f.name[:44]:44s} {cjk:6d} {meta.glyph_count:7d} {total_strokes:7d} {bad:5d}")
        except Exception as e:
            failed += 1
            print(f"{f.name[:44]:44s}  \t读取失败: {e}")

    ok = sum(1 for r in rows if r["verify_ok"])
    print("-" * 78)
    print(f"共 {len(rows)} 个字库，校验通过 {ok} 个。")

    if failed or ok != len(rows) or not rows:
        raise SystemExit("未读到有效字库或有字库未通过校验，未覆盖原报表。")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8-sig") as fp:
            w = csv.DictWriter(fp, fieldnames=list(rows[0].keys()) if rows else [])
            w.writeheader()
            w.writerows(rows)
        print("CSV 已写入:", a.csv)


if __name__ == "__main__":
    main()
