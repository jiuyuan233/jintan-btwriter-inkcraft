"""把受支持的普通、未加密 ZIP .gfont 转换为 InkCraft 的 SQLite .hwfont。

在含 hwfont_sdk 的 InkCraft Python 环境中运行：
  python convert_gfonts.py <文件或目录> [--out-dir fonts] [--dry-run] [--overwrite]

成员名为十进制 Unicode 码点。单字为大端 code(u16)、00 00、nfloat(u16)、
交替的 x/y(float32)、标志数(u32) 和逐点标志(0=新笔画，1=续画)。
两种格式均为屏幕坐标，y 向下，不翻转；用逐字框的中位数估计字身框。
"""
from __future__ import annotations

import argparse
from contextlib import closing
import os
from pathlib import Path, PureWindowsPath
import shutil
import struct
import sys
import tempfile
import unicodedata
import zipfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gfont_to_hwfont as G


def output_name(path: Path) -> str:
    name = ''.join(c for c in path.stem if unicodedata.category(c) not in {'Cc', 'Cf', 'Zl', 'Zp'})
    if (not name.strip(' .') or PureWindowsPath(name + '.hwfont').is_reserved()
            or any(c in '<>:"/\\|?*' for c in name)):
        raise ValueError('清理控制字符后字库名为空或不是有效的 Windows 文件名')
    return name


def glyph_members(z: zipfile.ZipFile) -> dict[int, zipfile.ZipInfo]:
    members = {}
    for info in z.infolist():
        if info.flag_bits & 1:
            raise ValueError('不支持加密的 ZIP 成员')
        name = info.orig_filename
        if not (name.isascii() and name.isdecimal()):
            continue  # 目录或非字形的附加信息
        cp = int(name)
        if cp > 0x10FFFF or unicodedata.category(chr(cp)) in {'Cc', 'Cs', 'Cf'}:
            continue
        if cp in members:
            raise ValueError(f'重复码点 U+{cp:04X}')
        members[cp] = info
    if not members:
        raise ValueError('没有可转换的 Unicode 字形成员')
    return members


def read_glyph(z, cp, info):
    # 核心解析器对截断数据较宽容；批量发布前须检查完整记录，不能悄悄丢字。
    if not 10 <= info.file_size <= 10 + 65534 * 4 + 32767:
        raise ValueError(f'U+{cp:04X} 字形长度无效')
    data = z.read(info)
    code, reserved, nf = struct.unpack_from('>HHH', data)
    if (reserved or nf % 2 or (cp <= 0xFFFF and code != cp)
            or len(data) != 10 + 4 * nf + nf // 2):
        raise ValueError(f'U+{cp:04X} 字形头或长度无效')
    _, pts, flags = G.parse_glyph(data)
    if (len(flags) != nf // 2 or any(f > 1 for f in flags)
            or not np.isfinite(pts).all()):
        raise ValueError(f'U+{cp:04X} 坐标或标志无效')
    return pts, flags


def auto_box(z, members, sample=1500):
    codes = [cp for cp in members if 0x4E00 <= cp <= 0x9FFF] or list(members)
    if len(codes) > sample:
        codes = np.random.default_rng(1).choice(codes, sample, replace=False).tolist()
    bounds = []
    for cp in codes:
        pts, _ = read_glyph(z, cp, members[cp])
        if pts:
            x, y = np.asarray(pts).T
            bounds.append((x.min(), x.max(), y.min(), y.max()))
    if not bounds:
        raise ValueError('没有有效的字身框')
    return G.GFontBox(*np.median(bounds, axis=0))


def build_font(z, members, box, tmp, name, variants, max_chars):
    from hwfont_sdk.schema import HwFontMeta
    from hwfont_sdk.writer import HwFontWriter

    meta = HwFontMeta(
        writer_name=name, writer_alias='奎享字库转换', author='奎享 gcodeFonts (转换)',
        style_tags=['手写', 'gfont转换'], units_per_em=1000, baseline_y=800,
        x_height=440, cap_height=680, default_advance=1000,
        builder='convert_gfonts.py', model='gfont->hwfont',
        preview_text='永和九年岁在癸丑', preview_char='永',
    )
    count = skipped = 0
    with closing(HwFontWriter(tmp, meta, overwrite=False)) as writer:
        for cp in sorted(members)[:max_chars or None]:
            pts, flags = read_glyph(z, cp, members[cp])
            strokes = G.glyph_to_hwfont_strokes(pts, flags, box)
            if not strokes or len(strokes) > 64:  # 空字形或超过 hwfont 的笔画上限
                skipped += 1
                continue
            for _ in range(variants):
                writer.add_variant(chr(cp), strokes, source='scan', quality=1.0)
            count += 1
        if not count:
            raise ValueError('转换结果为空，未写入目标字库')
        writer.finalize()
    return count, skipped


def verify_font(path, count=None, variants=1):
    from hwfont_sdk.reader import HwFontReader

    with HwFontReader(path) as reader:
        report = reader.verify()
        meta = reader.meta
        if not report.ok:
            raise ValueError(f'字库校验失败: {report.errors[:3]}')
        if (not report.glyph_count or report.glyph_count != meta.glyph_count
                or report.variant_count != meta.variant_count
                or (count is not None and (report.glyph_count != count
                                           or report.variant_count != count * variants))):
            raise ValueError('字库字形或变体数量不符')
        return report.actual_sha256, meta.coverage


def backup_file(path: Path) -> Path:
    with path.open('rb') as src:
        dst = tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + '.', suffix='.bak', delete=False)
        try:
            with dst:
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        except BaseException:
            Path(dst.name).unlink(missing_ok=True)
            raise
    return Path(dst.name)


def publish(tmp, final, digest, overwrite, dry):
    if final.is_symlink() or any(Path(str(final) + s).exists() for s in ('-wal', '-shm', '-journal')):
        raise ValueError('目标是符号链接或存在 SQLite 辅助文件，请先检查目标并关闭占用程序')
    if final.exists():
        if not final.is_file():
            raise ValueError('目标不是普通文件')
        try:
            same = verify_font(final)[0] == digest
        except Exception:
            same = False  # 未能识别或已损坏的旧文件同样视为用户数据
        if same:
            return 'SKIP 同字形，保留原文件'
        if not overwrite:
            raise FileExistsError(f'{final} 已存在且内容不同或无法验证；如需备份后覆盖，请加 --overwrite')
        if dry:
            return 'DRY 将备份并覆盖'
        backup = backup_file(final)
        print(f'[备份] {backup}')
        os.replace(tmp, final)  # 绝不先删除原文件；失败时原文件仍在
    elif dry:
        return 'DRY'
    elif os.name == 'nt':
        os.rename(tmp, final)  # Windows 上目标若在检查后出现，rename 会失败而非覆盖
    else:
        os.link(tmp, final)  # 同样地原子创建，临时链接随工作目录清理
    return 'OK'


def convert_one(gfont_path: Path, out_dir: Path, variants=1, max_chars=None, dry=False, overwrite=False):
    if gfont_path.suffix.lower() != '.gfont' or not gfont_path.is_file():
        raise ValueError('需要存在的 .gfont 文件')
    if variants < 1 or (max_chars is not None and max_chars < 0):
        raise ValueError('变体数必须为正，字数限制不能为负')
    name = output_name(gfont_path)
    final = out_dir / (name + '.hwfont')
    with zipfile.ZipFile(gfont_path) as z:
        members = glyph_members(z)
        box = auto_box(z, members)
        if not dry:
            out_dir.mkdir(parents=True, exist_ok=True)
        # 独立子目录避开热加载；实写时与目标同卷，预演时不动输出目录。
        with tempfile.TemporaryDirectory(prefix='.gfont-', dir=None if dry else out_dir) as work:
            tmp = Path(work) / 'new.hwfont'
            count, skipped = build_font(z, members, box, tmp, name, variants, max_chars)
            digest, coverage = verify_font(tmp, count, variants)
            status = publish(tmp, final, digest, overwrite, dry)
    print(f'[{status}] {name}: 字={count} 跳过={skipped} 覆盖={coverage} 字身框={box}')
    return None if dry else final


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='批量转换普通未加密 ZIP .gfont，需要 InkCraft 的 hwfont_sdk')
    ap.add_argument('src', type=Path)
    ap.add_argument('--out-dir', type=Path, default=Path(__file__).resolve().parent / 'fonts')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--variants', type=int, default=1)
    ap.add_argument('--max-chars', type=int, default=0)
    ap.add_argument('--dry-run', action='store_true', help='仅在临时目录转换校验，不写入目标目录')
    ap.add_argument('--overwrite', '--force', action='store_true', help='覆盖不同内容前在同目录保留 .bak 备份')
    a = ap.parse_args(argv)
    if a.limit < 0 or a.max_chars < 0 or a.variants < 1:
        ap.error('--limit 和 --max-chars 不能为负；--variants 至少为 1')
    try:
        if a.src.is_dir():
            files = sorted(p for p in a.src.iterdir() if p.suffix.lower() == '.gfont')
        else:
            files = [a.src]
        files = files[:a.limit or None]
        if not files:
            raise ValueError('目录中没有 .gfont 文件')
        if a.out_dir.exists() and not a.out_dir.is_dir():
            raise ValueError('输出路径不是目录')
    except (OSError, ValueError) as exc:
        print(f'[ERR] {a.src}: {exc}', file=sys.stderr)
        return 1

    # 先规划全批，重名双方都不能发布，即使设置了 --overwrite。
    failed = 0
    groups = {}
    for path in files:
        try:
            key = unicodedata.normalize('NFC', output_name(path)).casefold()
            groups.setdefault(key, []).append(path)
        except ValueError as exc:
            failed += 1
            print(f'[ERR] {path.name!r}: {exc}', file=sys.stderr)
    for paths in groups.values():
        if len(paths) > 1:
            failed += len(paths)
            print(f'[ERR] 输出重名冲突: {[p.name for p in paths]}', file=sys.stderr)
            continue
        path = paths[0]
        try:
            convert_one(path, a.out_dir, a.variants, a.max_chars, a.dry_run, a.overwrite)
        except Exception as exc:
            failed += 1
            print(f'[ERR] {path.name!r}: {exc}', file=sys.stderr)
    print(f'共 {len(files)} 个文件，失败 {failed} 个')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
