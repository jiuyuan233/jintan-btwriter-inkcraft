"""只用标准库核对字体清单、字库内容及安装副本。

    python tools/check_pack_fonts.py                 # 自动定位 InkCraft
    python tools/check_pack_fonts.py --inkcraft DIR  # 指定安装目录
    python tools/check_pack_fonts.py --pack-only     # 仅校验完整发布包
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import zipfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_ID = 0x48574654  # 'HWFT'
FONT_COUNT = 76
STEM = {"STEM_Kai.hwfont", "STEM_Xing.hwfont"}
STEM_MIN_CJK = 10000
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _manifest(root: Path) -> dict[str, tuple[int, str]]:
    path = root / "tests" / "font_manifest.tsv"
    entries = {}
    seen = set()
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            fields = line.rstrip("\n").split("\t")
            where = f"{path.name}:{number}"
            if len(fields) != 5 or fields[3:] != ["zip=False", "sqlite=True"]:
                raise ValueError(f"{where} 清单格式或文件类型错误")
            name, size, digest = fields[:3]
            if (not name.endswith(".hwfont") or CONTROL.search(name)
                    or any(c in name for c in "/\\:")):
                raise ValueError(f"{where} 非法文件名 {name!r}")
            if name.casefold() in seen:
                raise ValueError(f"{where} 重复文件名 {name!r}")
            seen.add(name.casefold())
            if not re.fullmatch(r"[1-9][0-9]*", size):
                raise ValueError(f"{where} 非法文件大小 {size!r}")
            # 旧版清单使用 SHA-256 的前 16 个十六进制字符。
            if not re.fullmatch(r"[0-9a-fA-F]{16}|[0-9a-fA-F]{64}", digest):
                raise ValueError(f"{where} 非法 SHA-256 {digest!r}")
            entries[name] = int(size), digest.lower()
    if len(entries) != FONT_COUNT:
        raise ValueError(f"{path.name} 应有 {FONT_COUNT} 套字库，实际 {len(entries)} 套")
    if missing := STEM.difference(entries):
        raise ValueError(f"{path.name} 缺少理科字库 {sorted(missing)}")
    return entries


def _check_names(folder: Path, expected: set[str], *, allow_extra: bool) -> None:
    actual = {p.name for p in folder.iterdir() if p.suffix.lower() == '.hwfont' and p.is_file()}
    if missing := expected - actual:
        raise ValueError(f"{folder} 缺少字库：{sorted(missing)}")
    if not allow_extra and actual != expected:
        raise ValueError(f"{folder} 有清单外字库：{sorted(actual - expected)}")


def _digest(path: Path, size: int) -> str:
    actual = path.stat().st_size
    if actual != size:
        raise ValueError(f"{path} 大小不符：应为 {size}，实际 {actual}")
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def read_meta(conn: sqlite3.Connection) -> dict:
    meta = {}
    for key, value in conn.execute("SELECT key, value FROM meta"):
        if key in meta:
            raise ValueError(f"meta 重复字段 {key!r}")
        meta[key] = json.loads(value)
    return meta


def check_one(path: Path) -> dict:
    """按只读、不可变的独立 SQLite 文件检查，不创建数据库或日志。"""
    if zipfile.is_zipfile(path):
        raise ValueError("字库不能是 ZIP")
    with path.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\x00":
            raise ValueError("不是 SQLite 文件")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        if conn.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
            raise ValueError("application_id 不是 HWFT")
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("SQLite quick_check 未通过")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if missing := {"meta", "glyphs", "variants"} - tables:
            raise ValueError(f"缺少表 {sorted(missing)}")
        meta = read_meta(conn)
        for key in ("writer_name", "writer_id"):
            value = meta.get(key)
            if not isinstance(value, str) or not value.strip() or CONTROL.search(value):
                raise ValueError(f"{key} 为空、类型错误或含控制字符：{value!r}")
        for table, key in (("glyphs", "glyph_count"), ("variants", "variant_count")):
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if count <= 0 or type(meta.get(key)) is not int or meta[key] != count:
                raise ValueError(f"{key} 非法：实际 {count}，meta {meta.get(key)!r}")
        coverage = meta.get("coverage")
        if not isinstance(coverage, dict) or any(type(n) is not int or n < 0 for n in coverage.values()):
            raise ValueError(f"coverage 非法：{coverage!r}")
        if path.name in STEM and coverage.get("cjk", 0) < STEM_MIN_CJK:
            raise ValueError(f"理科字库汉字覆盖不足 {STEM_MIN_CJK}")
    return meta


def verify_fonts(root: Path, installed: Path | None) -> None:
    """安装的自检工具不重复携带字库；只有此布局允许直接对照清单查安装目录。"""
    try:
        root = root.resolve()
        entries = _manifest(root)
        source = root / "fonts"
        target = installed.resolve() / "fonts" if installed is not None else None
        installed_tools = (target is not None and root == target.parent / "btwriter-pack"
                           and not source.exists())
        if installed_tools:
            source = target
        _check_names(source, set(entries), allow_extra=installed_tools)
        if target is not None and not installed_tools:
            _check_names(target, set(entries), allow_extra=True)

        writers = {}
        for name, (size, expected) in entries.items():
            path = source / name
            digest = _digest(path, size)
            if not digest.startswith(expected):
                raise ValueError(f"{path} SHA-256 与清单不符")
            # 即使清单是旧版短摘要，也逐字库比较源文件与安装副本的完整摘要。
            if target is not None and not installed_tools and _digest(target / name, size) != digest:
                raise ValueError(f"{target / name} 内容与包内字库不符")
            try:
                meta = check_one(path)
            except (ValueError, TypeError, sqlite3.Error, RecursionError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            writer_id = meta["writer_id"].strip().casefold()
            if writer_id in writers:
                raise ValueError(f"writer_id 重复：{writers[writer_id]} 和 {name}")
            writers[writer_id] = name
    except OSError as exc:
        raise ValueError(f"读取字库或清单失败：{exc}") from exc


def verify_bundle(root: Path) -> None:
    """安装前只检查发布包，完全不探测 InkCraft。校验失败抛出 ValueError。"""
    verify_fonts(root, None)


def installation_from_args() -> Path | None:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inkcraft", metavar="DIR", help="InkCraft 安装目录（默认自动定位）")
    mode.add_argument("--pack-only", action="store_true", help="仅检查发布包，不检查安装")
    args = parser.parse_args()
    if args.pack_only:
        return None
    if args.inkcraft is not None and not args.inkcraft.strip():
        parser.error("--inkcraft 目录不能为空")
    sys.path.insert(0, str(ROOT / "pack" / "scripts"))
    from inkcraft_env import find_inkcraft_root

    return find_inkcraft_root(args.inkcraft)


def main() -> int:
    try:
        installed = installation_from_args()
        verify_fonts(ROOT, installed)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    scope = f"安装目录 {installed}" if installed is not None else "仅发布包，未检查安装"
    print(f"[OK] {FONT_COUNT} 套字库清单、内容和内部数据校验通过（{scope}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
