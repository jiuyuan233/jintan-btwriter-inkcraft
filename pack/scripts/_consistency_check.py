"""一致性自检（不连机器、不上纸）。默认同时检查安装；--pack-only 仅检查发布包。"""
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parents[1] / "tools"))
import inkcraft_env as E
from check_pack_fonts import FONT_COUNT, installation_from_args, verify_fonts

PROFILE = "config/jingan_btwriter.json"
PRESET = "data/presets/gaozhi_15.json"
EXPECT = {"profile_id": "jingan_btwriter_z", "origin": "top_left", "x_axis": "right", "y_axis": "down"}


def check_pack(pack: Path) -> dict:
    required = [PROFILE, PRESET, "scripts/convert_gfonts.py", "scripts/gfont_to_hwfont.py",
                "scripts/precheck.py", "daily/仅查看设备参数.bat", "daily/书写前检查.bat",
                "daily/用完散热.bat", "daily/准备书写并启动.bat"]
    for rel in required:
        if not (pack / rel).is_file():
            raise ValueError(f"缺少 {pack / rel}")

    profile = E.read_json(pack / PROFILE)
    for key, value in EXPECT.items():
        if profile[key] != value:
            raise ValueError(f"{PROFILE}: {key} 应为 {value}")
    pen = profile["pen"]
    if (pen["mode"], pen["z_up_mm"], pen["z_down_mm"]) != ("z", 0, 8):
        raise ValueError(f"{PROFILE}: 应为 Z 轴抬笔 0 / 落笔 8 mm")
    text = E.read_json(pack / PRESET)["config"]["text"]
    if (text["line_spacing_mm"], text["chars_per_line"], text["lines_per_page"]) != (14, 26, 15):
        raise ValueError(f"{PRESET}: 应为 14 mm 行距、每行 26 字、每页 15 行")
    print(f"[OK] 随包文件、档案与模板：{profile['name']}")
    return profile


def check_installation(pack: Path, root: Path, profile: dict) -> None:
    for rel in (PROFILE, PRESET):
        if E.read_json(root / rel) != E.read_json(pack / rel):
            raise ValueError(f"内容不一致：{root / rel}")
    for src in [pack / "scripts/precheck.py", *sorted((pack / "daily").glob("*.bat"))]:
        dst = root / src.name
        # Source ZIP and Windows checkouts can differ solely by CRLF/LF.
        if dst.read_bytes().replace(b"\r\n",b"\n") != src.read_bytes().replace(b"\r\n",b"\n"):
            raise ValueError(f"内容不一致：{dst}")

    defaults = E.read_json(root / "config/default_profiles.json")
    if not isinstance(defaults, list) or not all(isinstance(p, dict) for p in defaults):
        raise ValueError("default_profiles.json 格式错误")
    matches = [p for p in defaults if p.get("profile_id") == profile["profile_id"]]
    if matches != [profile]:
        raise ValueError("default_profiles.json 中目标机型缺失、重复或参数不一致")

    db = root / "data/app.db"
    if not db.is_file():
        raise ValueError(f"缺少 {db}")
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
        if con.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("app.db integrity_check 未通过")
        rows = con.execute("SELECT profile_id, is_active FROM machine_profiles").fetchall()
        duplicates = [key for key, n in Counter(r[0] for r in rows).items() if n > 1]
        if duplicates:
            raise ValueError(f"app.db 重复档案：{duplicates}")
        if [key for key, active in rows if active == 1] != [profile["profile_id"]]:
            raise ValueError("app.db 中目标机型应为唯一 active 档案")
        name, config = con.execute(
            "SELECT name, config_json FROM machine_profiles WHERE profile_id=?",
            (profile["profile_id"],),
        ).fetchone()
    params = json.loads(config)
    if name != profile["name"] or not isinstance(params, dict) or any(
        k not in params or params[k] != v for k, v in profile.items()
    ):
        raise ValueError("app.db 中机型名称或参数不一致")
    if not (root/'backend/inkcraft/__init__.py').is_file():
        raise ValueError('InkCraft 后端不完整')
    else:
        import registry_patch
        raw = (root / registry_patch.FILE).read_bytes()
        if registry_patch.patched_registry(raw) != raw:
            raise ValueError('Windows 适配补丁未安装')
        for rel in ('pack/scripts/precheck.py','pack/scripts/stem_check.py','tools/check_pack_fonts.py','tests/font_manifest.tsv'):
            source=pack.parent / rel
            target=root / 'btwriter-pack' / rel
            if source.read_bytes().replace(b'\r\n',b'\n') != target.read_bytes().replace(b'\r\n',b'\n'):
                raise ValueError(f'安装的自检工具不同：{rel}')
    print(f"[OK] 已安装文件、默认档案与 app.db：{root}（共 {len(rows)} 个档案）")


def main() -> int:
    try:
        installed = installation_from_args()
        pack = E.pack_dir()
        profile = check_pack(pack)
        verify_fonts(pack.parent, installed)
        print(f"[OK] {FONT_COUNT} 套字库与清单一致")
        if installed is None:
            print("发布包校验通过（--pack-only，未检查安装）")
        else:
            check_installation(pack, installed, profile)
            print("全部通过")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, sqlite3.Error) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
