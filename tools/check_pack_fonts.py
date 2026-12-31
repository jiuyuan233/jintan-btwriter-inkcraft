"""离线校验本仓库随包的 .hwfont 是否完好——只用标准库，不需要 InkCraft。

CI 与用户机器都能跑：
    python tools/check_pack_fonts.py
    python tools/check_pack_fonts.py --inkcraft D:\\...\\inkcraft-windows   # 顺便核对已安装

检查项：
 1. 文件是 SQLite 格式，application_id = 0x48574654（'HWFT'）
 2. meta / glyphs / variants 表存在，且 glyph 数与 meta 记录一致
 3. 每个字库至少有 1 个字形，coverage 分类非负
 4. 两套理科字库存在，且汉字覆盖 >= 10000（本机实测 10237）
 5. 与 tests/font_manifest.tsv 记录的数量一致（防止漏提交）
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
APP_ID = 0x48574654  # 'HWFT'
STEM_MIN_CJK = 10000


def read_meta(conn: sqlite3.Connection) -> dict:
    meta = {}
    for key, value in conn.execute("SELECT key, value FROM meta"):
        try:
            meta[key] = json.loads(value)
        except (TypeError, ValueError):
            meta[key] = value
    return meta


def check_one(path: Path) -> tuple[dict, list[str]]:
    problems: list[str] = []
    uri = f"{path.as_uri()}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    try:
        header = path.open("rb").read(16)
        if header != b"SQLite format 3\x00":
            problems.append("不是 SQLite 文件")
        app_id = conn.execute("PRAGMA application_id").fetchone()[0]
        if app_id != APP_ID:
            problems.append(f"application_id={app_id:#x}，应为 {APP_ID:#x}")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for need in ("meta", "glyphs", "variants"):
            if need not in tables:
                problems.append(f"缺少表 {need}")
        meta = read_meta(conn)
        glyphs = conn.execute("SELECT COUNT(*) FROM glyphs").fetchone()[0]
        variants = conn.execute("SELECT COUNT(*) FROM variants").fetchone()[0]
        if glyphs != meta.get("glyph_count"):
            problems.append(f"glyph 数 {glyphs} 与 meta {meta.get('glyph_count')} 不一致")
        if variants != meta.get("variant_count"):
            problems.append(f"variant 数 {variants} 与 meta {meta.get('variant_count')} 不一致")
        if glyphs <= 0 or variants <= 0:
            problems.append("字库为空")
        coverage = meta.get("coverage") or {}
        for key, value in coverage.items():
            if not isinstance(value, int) or value < 0:
                problems.append(f"coverage.{key} 非法: {value!r}")
    finally:
        conn.close()
    return meta, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None, help="另有 InkCraft 目录时，核对已安装的字体是否与包内一致")
    args = ap.parse_args()

    files = sorted(FONTS.glob("*.hwfont"))
    if not files:
        print("[错误] fonts/ 里没有 .hwfont")
        return 1

    manifest = ROOT / "tests" / "font_manifest.tsv"
    expected_rows = 0
    expected_names: set[str] = set()
    if manifest.exists():
        lines = [line for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
        expected_rows = len(lines)
        expected_names = {line.split("\t", 1)[0] for line in lines}

    bad = 0
    total_cjk = 0
    for f in files:
        try:
            meta, problems = check_one(f)
        except Exception as exc:  # noqa: BLE001 - 报告而不是崩溃
            print(f"[FAIL] {f.name}: 读取失败 {exc}")
            bad += 1
            continue
        cjk = (meta.get("coverage") or {}).get("cjk", 0)
        total_cjk += cjk
        tag = "OK  " if not problems else "FAIL"
        print(f"[{tag}] {f.name:44s} 汉字={cjk:6d} 字形={meta.get('glyph_count')}")
        for p in problems:
            print(f"        - {p}")
        bad += 1 if problems else 0

    print("-" * 72)
    print(f"共 {len(files)} 套，异常 {bad} 套，汉字合计 {total_cjk}")
    if expected_rows and expected_rows != len(files):
        print(f"[错误] 清单记录 {expected_rows} 套，实际 {len(files)} 套——请重新生成 tests/font_manifest.tsv")
        bad += 1
    if expected_names:
        actual_names = {f.name for f in files}
        only_manifest = sorted(expected_names - actual_names)
        only_disk = sorted(actual_names - expected_names)
        if only_manifest:
            print(f"[错误] 清单里有但文件缺失: {only_manifest[:8]}")
            bad += 1
        if only_disk:
            print(f"[错误] 文件里有但清单没记录: {only_disk[:8]}")
            bad += 1

    for need in ("STEM_Kai.hwfont", "STEM_Xing.hwfont"):
        path = FONTS / need
        if not path.exists():
            print(f"[错误] 缺少理科字库 {need}")
            bad += 1
            continue
        meta, _ = check_one(path)
        cjk = (meta.get("coverage") or {}).get("cjk", 0)
        if cjk < STEM_MIN_CJK:
            print(f"[错误] {need} 汉字只有 {cjk}，应 >= {STEM_MIN_CJK}")
            bad += 1

    if args.inkcraft:
        target = Path(args.inkcraft) / "fonts"
        missing = [f.name for f in files if not (target / f.name).exists()]
        if missing:
            print(f"[提示] 尚未安装到 {target}: {len(missing)} 套（运行一键安装.bat）")
        else:
            print(f"[OK  ] 已安装到 {target} 的字库齐全")

    print("\n全部通过" if not bad else f"\n存在问题：{bad} 项")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
