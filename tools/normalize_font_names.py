"""清理 fonts/*.hwfont 文件名中的控制字符，并同步引用。

部分原始字库名开头带 0x7F（DEL），会影响解压、同步和跨平台 checkout。
仅更新确实要改名的字库；任何重名冲突都会取消整个计划。

    python tools/normalize_font_names.py [--apply]

默认只打印计划。
"""
from __future__ import annotations

import argparse
import csv
import io
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / 'fonts'


def name_key(name: str) -> str:
    return unicodedata.normalize('NFC', name).casefold()


def plan() -> dict[str, str]:
    files = sorted(FONTS.iterdir())
    occupied = {name_key(p.name) for p in files}
    mapping = {}
    for p in files:
        if p.suffix.lower() != '.hwfont':
            continue
        stem = ''.join(c for c in p.stem if unicodedata.category(c) not in {'Cc', 'Cf', 'Zl', 'Zp'})
        if stem == p.stem:
            continue
        clean = stem + p.suffix
        if (not stem.strip(' .') or PureWindowsPath(clean).is_reserved()
                or any(c in '<>:"/\\|?*' for c in stem) or not p.is_file() or p.is_symlink()):
            raise ValueError(f'文件名或文件类型无效：{p.name!r}')
        if name_key(clean) in occupied or (FONTS / clean).exists():
            raise ValueError(f'改名冲突：{p.name!r} -> {clean!r}')
        occupied.add(name_key(clean))
        mapping[p.name] = clean
    return mapping


def fix_csv(raw: str, mapping: dict[str, str]) -> str:
    # 按 CSV 记录读首列，只改该字段；保留 BOM、引用方式、嵌入换行和原始行尾。
    stream = io.StringIO(raw, newline='')
    rows = csv.reader(stream, strict=True)
    result = []
    start = 0
    for row in rows:
        end = stream.tell()
        record = raw[start:end]
        if row and row[0] in mapping:
            old = row[0]
            new = mapping[old]
            if record.startswith('"'):
                old = '"' + old.replace('"', '""') + '"'
                new = '"' + new.replace('"', '""') + '"'
            if not record.startswith(old):
                raise ValueError('无法确认 CSV 文件名字段')
            record = new + record[len(old):]
        result.append(record)
        start = end
    return ''.join(result)


def fix_tsv(raw: str, mapping: dict[str, str]) -> str:
    def replace(match):
        name = match.group(0)
        return mapping.get(name, name)
    return re.sub(r'^[^\t\r\n]+(?=\t)', replace, raw, flags=re.MULTILINE)


def fix_md(raw: str, mapping: dict[str, str]) -> str:
    # 清单中的字库名通常不含扩展名。绝不对全篇删除控制字符或跨行替换。
    names = {}
    for old, new in mapping.items():
        if '\n' not in old and '\r' not in old and '\t' not in old:
            names[old] = new
            names[Path(old).stem] = Path(new).stem
    if not names:
        return raw
    pattern = '|'.join(re.escape(s) for s in sorted(names, key=len, reverse=True))
    return re.sub(r'(?<!\w)(?:' + pattern + r')(?!\w)', lambda m: names[m.group()], raw)


def changes(mapping):
    for path, transform in (
        (FONTS / 'font_report.csv', fix_csv),
        (ROOT / 'tests' / 'font_manifest.tsv', fix_tsv),
        (ROOT / 'docs' / '字库清单.md', fix_md),
        (FONTS / 'README.md', fix_md),
    ):
        if not path.exists():
            continue
        if path.is_symlink():
            raise ValueError(f'拒绝更新符号链接：{path}')
        raw = path.read_bytes()
        text = raw.decode('utf-8')
        bom = '\ufeff' if text.startswith('\ufeff') else ''
        updated = bom + transform(text[len(bom):], mapping)
        if text != updated:
            yield path, raw, updated.encode('utf-8')


def move(src: Path, dst: Path) -> None:
    if os.name == 'nt':
        src.rename(dst)  # Windows: 目标若已存在则失败
    else:
        os.link(src, dst)  # POSIX 的 rename 会覆盖后来出现的目标
        src.unlink()


def replace_file(path: Path, data: bytes) -> None:
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def apply(mapping):
    updates = list(changes(mapping))  # 改名前先确认所有引用文件都可读、可解析
    renamed = []
    written = []
    try:
        for old, new in mapping.items():
            move(FONTS / old, FONTS / new)
            renamed.append((old, new))
        for path, raw, updated in updates:
            if path.read_bytes() != raw:
                raise ValueError(f'引用文件已被其他程序修改：{path}')
            replace_file(path, updated)
            written.append((path, raw))
    except BaseException:
        for path, raw in reversed(written):
            replace_file(path, raw)
        for old, new in reversed(renamed):
            move(FONTS / new, FONTS / old)
        raise


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args(argv)
    try:
        mapping = plan()
        if not mapping:
            print('没有需要清理的文件名。')
            return 0
        for old, new in mapping.items():
            print(f'{old!r} -> {new!r}')
        if not args.apply:
            print(f'共 {len(mapping)} 个待重命名（未执行，加 --apply 才会改）。')
            return 0
        apply(mapping)
    except (OSError, ValueError, csv.Error) as exc:
        print(f'[错误] {exc}', file=sys.stderr)
        return 1
    print('完成。请重新运行：python tools/check_pack_fonts.py')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
