"""一键安装：把金干 BtWriter 相关配置装进本机 InkCraft。

做的事（全部可重复执行，幂等）：
 1. 找到 InkCraft 目录（--inkcraft / INKCRAFT_ROOT / 自动搜索）
 2. 校验随包档案、模板、字库（有 InkCraft 包时用它的 schema，否则只做 JSON 校验）
 3. 把 config/jingan_btwriter.json 并入 config/default_profiles.json
 4. 写进 data/app.db 并设为当前机型
 5. 复制模板、字库、日常脚本
 6. 检查 InkCraft Python 环境可用，并打印下一步

用法:
    python install_all.py [--inkcraft DIR] [--no-runtime-check]

`--no-runtime-check` 只用于离线冒烟测试：跳过“必须能 import inkcraft”。
"""
import argparse
import datetime
import filecmp
import re
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E


def _validate_with_schema(pack: Path) -> None:
    """有 InkCraft 时，用它的 pydantic 模型校验档案与模板。"""
    from inkcraft.api.schemas import LayoutConfig

    E.load_profile(pack.parent / "inkcraft-windows")
    LayoutConfig(**E.read_json(pack / "data" / "presets" / "gaozhi_15.json")["config"])


def _validate_json_only(pack: Path) -> None:
    """没有 InkCraft 时（CI、只校验发布包），退化为纯 JSON 断言。"""
    profile = E.read_json(pack / "config" / "jingan_btwriter.json")
    assert profile["pen"]["mode"] == "z", "pen.mode 必须是 z"
    assert profile["origin"] == "top_left", "origin 必须是 top_left"
    assert (profile["x_axis"], profile["y_axis"]) == ("right", "down"), "轴方向错误"
    preset = E.read_json(pack / "data" / "presets" / "gaozhi_15.json")["config"]
    text = preset["text"]
    assert text["line_spacing_mm"] == 14.0, "行距必须是 14mm"
    assert text["chars_per_line"] == 26 and text["lines_per_page"] == 15, "行列数错误"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    ap.add_argument("--no-runtime-check", action="store_true")
    a = ap.parse_args()

    print("=" * 60)
    print("  金干 BtWriter - InkCraft 一键安装")
    print("=" * 60)

    root = E.find_inkcraft_root(a.inkcraft)
    print("InkCraft 目录:", root)

    pack = E.pack_dir()

    # 0) 校验随包内容
    print("\n[0/5] 校验随包档案与模板...")
    runtime_ok = True
    try:
        E.ensure_backend(root)
        _validate_with_schema(pack)
        print("  用 InkCraft schema 校验：通过")
    except ImportError:
        runtime_ok = False
        _validate_json_only(pack)
        print("  InkCraft 包不可导入（离线环境），已做 JSON 级校验：通过")
    except Exception:  # pydantic 校验失败要明确报错，不能静默降级
        raise

    files = list((pack.parent / "fonts").glob("*.hwfont"))
    if len(files) < 76 or not {"STEM_Xing.hwfont", "STEM_Kai.hwfont"} <= {f.name for f in files}:
        raise SystemExit("字库不完整，请检查解压目录")

    backup = root / "data" / "btwriter-backups" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def copy(src: Path, dst: Path) -> bool:
        """内容不同才覆盖；覆盖前把旧文件备份到 btwriter-backups。"""
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            if filecmp.cmp(src, dst, shallow=False):
                return False
            bak = backup / dst.relative_to(root)
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak)
            print("  保留旧版:", bak)
        with tempfile.TemporaryDirectory(dir=dst.parent) as folder:
            temp = Path(folder) / "pending.tmp"
            shutil.copy2(src, temp)
            temp.replace(dst)
        return True

    if runtime_ok:
        from hwfont_sdk.reader import HwFontReader

        print("\n  校验 76 套字库...")
        for f in files:
            with HwFontReader(f) as reader:
                if not reader.verify().ok:
                    raise SystemExit("损坏的字库: " + f.name)
            dst = root / "fonts" / f.name
            if dst.exists() and not filecmp.cmp(f, dst, shallow=False):
                raise SystemExit("同名字库内容不同，未覆盖，请先备份并移出：" + str(dst))
        print("  76 套字库校验通过")

    (root / "data").mkdir(exist_ok=True)
    for f in [pack / "scripts" / "precheck.py", *sorted((pack / "daily").glob("*.bat"))]:
        copy(f, root / f.name)
    copy(pack / "config" / "jingan_btwriter.json", root / "config" / "jingan_btwriter.json")

    # 1) 机型档案
    print("\n[1/5] 合并机型档案...")
    import _install_profile

    sys.argv = ["_install_profile.py", "--inkcraft", str(root)]
    _install_profile.main()

    # 2) 写库并设为当前（需要真实 InkCraft 的 Database 类）
    print("\n[2/5] 写入数据库并设为当前机型...")
    if runtime_ok:
        import _db_insert

        sys.argv = ["_db_insert.py", "--inkcraft", str(root)]
        _db_insert.main()
    else:
        print("  跳过：当前目录没有可导入的 InkCraft（离线/冒烟测试），仅合并了 default_profiles.json")

    # 3) 排版模板
    print("\n[3/5] 安装稿纸模板...")
    copy(pack / "data" / "presets" / "gaozhi_15.json", root / "data" / "presets" / "gaozhi_15.json")
    print("  已复制 ->", root / "data" / "presets" / "gaozhi_15.json")

    # 4) 字库（先迁移历史遗留的控制字符文件名，避免新旧两份同时存在）
    print("\n[4/5] 安装字库...")
    font_dst = root / "fonts"
    font_dst.mkdir(parents=True, exist_ok=True)
    ctrl = re.compile(r"[\x00-\x1f\x7f]")
    migrated = 0
    for old in sorted(font_dst.glob("*.hwfont")):
        if not ctrl.search(old.name):
            continue
        clean = font_dst / ctrl.sub("", old.name)
        if clean.exists():
            old.unlink()
            migrated += 1
        else:
            old.rename(clean)
            migrated += 1
    if migrated:
        print(f"  迁移历史文件名 {migrated} 个（去掉控制字符）")

    copied = skipped = 0
    for f in files:
        if copy(f, font_dst / f.name):
            copied += 1
        else:
            skipped += 1
    print(f"  字库：新增/更新 {copied} 套，跳过 {skipped} 套（内容相同）")

    # 5) 环境自检
    print("\n[5/5] 环境自检...")
    if a.no_runtime_check:
        print("  已跳过运行环境检查（--no-runtime-check）")
    else:
        try:
            E.ensure_backend(root)
            import inkcraft  # noqa: F401
            from hwfont_sdk.reader import HwFontReader  # noqa: F401

            print("  InkCraft Python 包: OK")
        except Exception as exc:  # noqa: BLE001
            print("  !! InkCraft 环境不可用:", exc)
            print("     请先在 InkCraft 目录双击【安装Windows环境.bat】，再重新运行本安装。")
            sys.exit(1)

    print(f"  字库文件数: {len(list((root / 'fonts').glob('*.hwfont')))} 个")

    print("\n" + "=" * 60)
    print("安装完成。")
    print("下一步：")
    print("  1. 双击 InkCraft 目录里的【启动墨迹工坊.bat】")
    print("  2. 浏览器打开后，机型选「金干 BtWriter」")
    print("  3. 先读 docs/拿到机器先看.md，再在废纸上试写")
    print("=" * 60)


if __name__ == "__main__":
    main()
