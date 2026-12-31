"""公共模块：定位 InkCraft 安装目录、导入其 Python 包、读写档案/数据库。

所有 pack 脚本都从这里取路径，保证在任意目录下都能跑通。

定位顺序：
1. 环境变量 INKCRAFT_ROOT
2. 本文件所在目录向上若干级（若直接放在 InkCraft 目录内）
3. 常见安装位置：%USERPROFILE%\\Documents\\miyu\\inkcraft-windows 等
"""
from __future__ import annotations
import json, os, sys, tempfile
from pathlib import Path

CANDIDATE_NAMES = ("inkcraft-windows", "InkCraft", "inkcraft")


def _looks_like_inkcraft(p: Path) -> bool:
    return (p / "backend" / "inkcraft" / "__init__.py").is_file() and (p / ".venv").is_dir()


def find_inkcraft_root(explicit: str | None = None) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if _looks_like_inkcraft(p):
            return p
        raise SystemExit(f"不是有效的 InkCraft 目录：{p}")
    env = os.environ.get("INKCRAFT_ROOT")
    if env:
        p = Path(env).expanduser().resolve()
        if _looks_like_inkcraft(p):
            return p
        raise SystemExit(f"INKCRAFT_ROOT 指向的目录无效：{p}")

    here = Path(__file__).resolve().parent
    for base in [here, *here.parents]:
        if _looks_like_inkcraft(base):
            return base
        for name in CANDIDATE_NAMES:
            if _looks_like_inkcraft(base / name):
                return base / name

    home = Path.home()
    for base in (home / "Documents", home / "Documents" / "miyu", home / "Desktop", home / "Downloads"):
        for name in CANDIDATE_NAMES:
            if _looks_like_inkcraft(base / name):
                return base / name

    raise SystemExit(
        "找不到 InkCraft 安装目录。请设置环境变量 INKCRAFT_ROOT 指向它，例如：\n"
        "  set INKCRAFT_ROOT=C:\\Users\\你\\Documents\\miyu\\inkcraft-windows"
    )


def ensure_backend(root: Path) -> None:
    b = str(root / "backend")
    if b in sys.path:
        sys.path.remove(b)
    sys.path.insert(0, b)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / 'pending.json'
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)


def pack_dir() -> Path:
    """本 pack 的根（包含 config/ 与 data/presets/）。"""
    return Path(__file__).resolve().parent.parent


def load_profile(root: Path):
    """读取 jingan_btwriter.json（先从 pack 的 config，再退回 InkCraft 的 config）。"""
    ensure_backend(root)
    from inkcraft.api.schemas import MachineProfile
    for p in (pack_dir() / "config" / "jingan_btwriter.json", root / "config" / "jingan_btwriter.json"):
        if p.exists():
            return MachineProfile(**read_json(p))
    raise SystemExit("找不到 jingan_btwriter.json")


def font_path(root: Path) -> Path:
    """HN2000 字库路径（转换后放在 InkCraft 的 fonts 目录）。"""
    return root / "fonts" / "田英章楷书_kvenjoy_瑞瑞.hwfont"
