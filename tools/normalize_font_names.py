"""把文件名里夹带的控制字符（0x7F/DEL 等）清理掉，并把引用同步改掉。

背景：随包 5 套「熊仔字体」的原始文件名开头带一个 0x7F 控制字符（来自奎享 .gfont）。
这种文件名会让 ZIP 解压、网盘同步、Git 跨平台 checkout 出问题：
  - 部分解压工具直接拒绝或静默改名为 `_熊仔字体1.hwfont`
  - Windows 资源管理器里显示为空白方块
  - 与文档/清单里写的名字对不上

本工具：把 fonts/ 下这类文件重命名为去掉控制字符的名字，并同步
font_report.csv、tests/font_manifest.tsv、docs/字库清单.md 里的引用。

用法：
    python tools/normalize_font_names.py [--apply]
不加 --apply 时只打印计划。
"""
from __future__ import annotations

import argparse
import csv
import io
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
# 只清理「文件名里」的控制字符；绝不能碰 \n \r \t（否则会把整份 Markdown 压成一行）
CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
CTRL_IN_NAME = re.compile(r"[\x00-\x1f\x7f]")  # 文件名里连 \t\n 也不允许


def bad_names() -> list[Path]:
    return sorted(p for p in FONTS.glob("*.hwfont") if CTRL_IN_NAME.search(p.name))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    targets = bad_names()
    if not targets:
        print("没有需要清理的文件名。")
        return 0

    mapping: dict[str, str] = {}
    for p in targets:
        clean = CTRL_IN_NAME.sub("", p.name)
        if (FONTS / clean).exists():
            print(f"[跳过] 目标已存在：{clean}")
            continue
        mapping[p.name] = clean
        print(f"{p.name!r}  ->  {clean!r}")

    if not a.apply:
        print(f"\n共 {len(mapping)} 个待重命名（未执行，加 --apply 才会改）。")
        return 0

    for old, new in mapping.items():
        src, dst = FONTS / old, FONTS / new
        if dst.exists():
            print(f"[跳过] {new} 已存在")
            continue
        src.rename(dst)
        print(f"[改名] {old!r} -> {new}")

    # 同步引用：只替换「文件名字段」里的控制字符，不动别的
    def fix_text_file(path: Path, transform) -> None:
        if not path.exists():
            return
        raw = path.read_text(encoding="utf-8")
        new = transform(raw)
        if new != raw:
            path.write_text(new, encoding="utf-8")
            print("已更新", path.relative_to(ROOT))

    # CSV：第一列是文件名
    def fix_csv(raw: str) -> str:
        rows = list(csv.reader(io.StringIO(raw)))
        if not rows:
            return raw
        for row in rows[1:]:
            if row:
                row[0] = CTRL_IN_NAME.sub("", row[0])
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        return buf.getvalue()

    fix_text_file(ROOT / "fonts" / "font_report.csv", fix_csv)

    # TSV：第一列
    def fix_tsv(raw: str) -> str:
        out = []
        for line in raw.splitlines():
            if "\t" in line:
                name, rest = line.split("\t", 1)
                out.append(CTRL_IN_NAME.sub("", name) + "\t" + rest)
            else:
                out.append(line)
        return "\n".join(out) + ("\n" if raw.endswith("\n") else "")

    fix_text_file(ROOT / "tests" / "font_manifest.tsv", fix_tsv)

    # Markdown 表格里出现的字库名
    def fix_md(raw: str) -> str:
        return CTRL.sub("", raw)

    for p in [ROOT / "docs" / "字库清单.md", ROOT / "fonts" / "README.md"]:
        fix_text_file(p, fix_md)

    print("\n完成。请重新运行：python tools/check_pack_fonts.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
