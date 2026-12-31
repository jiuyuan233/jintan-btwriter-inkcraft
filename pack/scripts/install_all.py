"""一键安装：把金干 BtWriter 相关配置装进本机 InkCraft。

做的事（全部可重复执行，幂等）：
 1. 找到 InkCraft 目录（--inkcraft / INKCRAFT_ROOT / 自动搜索）
 2. 把 config/jingan_btwriter.json 并入 config/default_profiles.json
 3. 写进 data/app.db 并设为当前机型
 4. 把 data/presets/gaozhi_15.json 复制到 InkCraft 的 data/presets/
 5. 检查 InkCraft Python 环境可用，并打印下一步

用法:
    python install_all.py [--inkcraft DIR]
"""
import argparse, filecmp, tempfile, datetime
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inkcraft_env as E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inkcraft", default=None)
    a = ap.parse_args()

    print("=" * 60)
    print("  金干 BtWriter - InkCraft 一键安装")
    print("=" * 60)

    root = E.find_inkcraft_root(a.inkcraft)
    print("InkCraft 目录:", root)

    E.ensure_backend(root)
    from inkcraft.api.schemas import LayoutConfig
    from inkcraft.core.db import Database
    from hwfont_sdk.reader import HwFontReader
    E.load_profile(root)
    pack=E.pack_dir()
    LayoutConfig(**E.read_json(pack/'data/presets/gaozhi_15.json')['config'])
    files=list((pack.parent/'fonts').glob('*.hwfont'))
    if len(files)<76 or not {'STEM_Xing.hwfont','STEM_Kai.hwfont'} <= {f.name for f in files}:
        raise SystemExit('字库不完整，请检查解压目录')
    backup=root/'data'/'btwriter-backups'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    def copy(src,dst):
        if dst.exists():
            if filecmp.cmp(src,dst,shallow=False):return False
            bak=backup/dst.relative_to(root);bak.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,bak)
            print('保留旧版:',bak)
        with tempfile.TemporaryDirectory(dir=dst.parent) as folder:
            temp=Path(folder)/'pending.tmp';shutil.copy2(src,temp);temp.replace(dst)
        return True
    for f in files:
        with HwFontReader(f) as reader:
            if not reader.verify().ok:raise SystemExit('损坏的字库: '+f.name)
        dst=root/'fonts'/f.name
        if dst.exists() and not filecmp.cmp(f,dst,shallow=False):raise SystemExit('同名字库内容不同，未覆盖，请先备份并移出：'+str(dst))
    (root/'data').mkdir(exist_ok=True)
    for f in [pack/'scripts/precheck.py',*sorted((pack/'daily').glob('*.bat'))]:copy(f,root/f.name)
    copy(pack/'config/jingan_btwriter.json',root/'config/jingan_btwriter.json')
    # 1) 机型档案
    print("\n[1/5] 合并机型档案...")
    import _install_profile
    sys.argv = ["_install_profile.py", "--inkcraft", str(root)]
    _install_profile.main()

    # 2) 写库并设为当前
    print("\n[2/5] 写入数据库并设为当前机型...")
    import _db_insert
    sys.argv = ["_db_insert.py", "--inkcraft", str(root)]
    _db_insert.main()

    # 3) 排版模板
    print("\n[3/5] 安装稿纸模板...")
    src = E.pack_dir() / "data" / "presets" / "gaozhi_15.json"
    dst = root / "data" / "presets" / "gaozhi_15.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    copy(src,dst)
    print("  已复制 ->", dst)

    # 4) 字库
    print("\n[4/5] 安装字库...")
    font_src = E.pack_dir().parent / "fonts"
    font_dst = root / "fonts"
    font_dst.mkdir(parents=True, exist_ok=True)
    copied = skipped = 0
    if font_src.is_dir():
        for f in sorted(font_src.glob("*.hwfont")):
            target = font_dst / f.name
            if target.exists() and filecmp.cmp(f,target,shallow=False):
                skipped += 1
                continue
            copy(f,target)
            copied += 1
    print(f"  字库：新增/更新 {copied} 套，跳过 {skipped} 套（已存在）")

    # 5) 环境自检
    print("\n[5/5] 环境自检...")
    try:
        E.ensure_backend(root)
        import inkcraft  # noqa: F401
        from hwfont_sdk.reader import HwFontReader  # noqa: F401
        print("  InkCraft Python 包: OK")
    except Exception as e:
        print("  !! InkCraft 环境不可用:", e)
        print("     请先在 InkCraft 目录双击【安装Windows环境.bat】，再重新运行本安装。")
        sys.exit(1)

    fonts = list((root / "fonts").glob("*.hwfont"))
    print(f"  字库文件数: {len(fonts)} 个")

    print("\n" + "=" * 60)
    print("安装完成。")
    print("下一步：")
    print("  1. 双击 InkCraft 目录里的【启动墨迹工坊.bat】")
    print(f"  2. 浏览器打开后，机型选「金干 BtWriter」")
    print("  3. 先在废纸上做：连接 -> 设为 0 点 -> 外框试跑")
    print("如需更多字库样式，见 docs/字库与模板说明.md")
    print("=" * 60)


if __name__ == "__main__":
    main()
