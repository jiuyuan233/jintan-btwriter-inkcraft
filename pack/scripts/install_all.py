"""Install the verified BtWriter kit. No serial I/O or dependency installation."""
from __future__ import annotations

import argparse
from contextlib import closing
import datetime
import hashlib
import os
import re
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

import inkcraft_env as E
import registry_patch

BASE = E.pack_dir().parent
sys.path.insert(0, str(BASE / 'tools'))
from check_pack_fonts import verify_bundle
from _consistency_check import check_pack, check_installation


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(src, dst):
    with closing(sqlite3.connect(src.as_uri() + '?mode=ro', uri=True)) as db, \
         closing(sqlite3.connect(dst)) as out:
        require(db.execute('pragma integrity_check').fetchone() == ('ok',), '原数据库不完整，停止安装')
        db.backup(out)
        out.execute('pragma journal_mode=DELETE')


def prepare_database(root, stage, profile):
    from inkcraft.core.db import Database
    original = root / 'data/app.db'
    path = stage / 'app.db'
    if original.exists():
        snapshot(original, stage / 'original.db')
        shutil.copyfile(stage / 'original.db', path)
    with closing(Database(path, default_profiles_path=stage / 'defaults.json')) as db:
        active, profiles = db.list_profiles()
        if active != profile.profile_id or profile not in profiles:
            db.upsert_profile(profile, set_active=True)
        active, profiles = db.list_profiles()
        require(active == profile.profile_id and profile in profiles, '数据库预演未激活指定机型')
    with closing(sqlite3.connect(path)) as db:
        db.execute('pragma journal_mode=DELETE')
        require(db.execute('pragma integrity_check').fetchone() == ('ok',), '数据库预演失败')
        require(not db.execute('pragma foreign_key_check').fetchone(), '数据库外键不完整')
    return path


def require_idle(root, server_is_running):
    require(not server_is_running(root), '请先断开并退出墨迹工坊，再安装')
    # Some Windows builds do not keep the upstream PID marker. Refuse active DB handles.
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        open_file = kernel.CreateFileW
        open_file.restype = wintypes.HANDLE
        open_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        for suffix in ('', '-wal', '-shm', '-journal'):
            data = root / ('data/app.db' + suffix)
            if data.exists():
                handle = open_file(str(data), 0x80000000, 0, None, 3, 0, None)
                if handle == ctypes.c_void_p(-1).value:
                    raise RuntimeError('数据库已占用或不可访问，请先退出墨迹工坊：' + str(data))
                kernel.CloseHandle(handle)


def runtime(root):
    require((root / 'backend/inkcraft/__init__.py').is_file(), '未找到真实 InkCraft 后端')
    E.ensure_backend(root)
    import inkcraft
    from inkcraft.api.schemas import MachineProfile, LayoutConfig
    from inkcraft.update.bundle import server_is_running
    from inkcraft.core.db import Database
    from inkcraft.layout.composer import compose_document
    from inkcraft.gcode.compiler import compile_page_gcode
    from hwfont_sdk.reader import HwFontReader
    import serial, PIL.Image
    require(Path(inkcraft.__file__).resolve() == (root / 'backend/inkcraft/__init__.py').resolve(), 'InkCraft 加载路径错误')
    require(inkcraft.__version__ == '2.3.0' and hasattr(HwFontReader, 'detach'), '需要 InkCraft 2.3.0 和配套 SDK')
    require_idle(root, server_is_running)
    return MachineProfile, LayoutConfig, server_is_running


def font_plan(root):
    """Only touch the five legacy files with exact known hashes, never arbitrary user files."""
    old = E.read_json(BASE / 'pack/config/legacy_fonts.json')
    changes = {}
    for src in sorted((BASE / 'fonts').glob('*.hwfont')):
        rel = Path('fonts') / src.name
        dest = root / rel
        if dest.exists() and sha(dest) != sha(src):
            require(sha(dest) == old.get(src.name), f'同名字库内容不同，未覆盖：{dest}')
        if src.name in old:
            legacy = rel.with_name('\x7f' + src.name)
            if (root / legacy).exists():
                require(sha(root / legacy) in {old[src.name],sha(src)}, f'旧字库与发布版冲突，保留双方：{legacy!r}')
                changes[legacy] = None  # backed up before migration
        changes[rel] = src
    return changes


def plan(root, stage):
    MachineProfile, LayoutConfig, idle_check = runtime(root)
    pack = BASE / 'pack'
    profile = MachineProfile(**check_pack(pack))
    cfg = LayoutConfig(**E.read_json(pack / 'data/presets/gaozhi_15.json')['config'])
    m = cfg.page.margins_mm
    require((cfg.page.width_mm,cfg.page.height_mm,m.left,m.right,m.top,m.bottom)==(190,265,17,16.85,15.6,39.4), '稿纸尺寸错误')
    require(not profile.auto_zero_on_start and profile.baud==115200, '机型配置无效')
    reg = Path(registry_patch.FILE)
    patched = registry_patch.patched_registry((root / reg).read_bytes())
    verify_bundle(BASE)
    files = font_plan(root)
    files[reg] = patched
    guide = Path('docs/machine_control.md')
    if (root / guide).is_file():
        data = (root / guide).read_bytes()
        if b'jingan_btwriter_z' not in data:
            files[guide] = data + '\n\n### 金干 BtWriter (`jingan_btwriter_z`)\n\n纸角设 XY 零前先核实 Z 参考。参见根目录「拿到机器先看.txt」。\n'.encode()
    defaults = Path('config/default_profiles.json')
    prev = root / defaults
    old = E.read_json(prev if prev.exists() else pack/'config/baseline_profiles.json')
    require(isinstance(old,list) and old, '出厂或用户档案为空')
    ids = [MachineProfile(**p).profile_id for p in old]
    require(len(ids)==len(set(ids)), '存在重复机型 ID，停止安装')
    items = [E.read_json(pack/'config/jingan_btwriter.json')] + [p for p in old if p['profile_id']!=profile.profile_id]
    E.write_json(stage/'defaults.json',items)
    if prev.exists() and not (root/'config/default_profiles.json.bak').exists():
        files[Path('config/default_profiles.json.bak')] = prev.read_bytes()
    files[defaults] = stage/'defaults.json'
    for rel in ['config/jingan_btwriter.json','data/presets/gaozhi_15.json']:
        files[Path(rel)] = pack/rel
    for p in [pack/'scripts/precheck.py', *sorted((pack/'daily').glob('*.bat'))]:
        files[Path(p.name)] = p
    required=['examples/公式库.txt','examples/理科样张.txt','examples/公式速查.html','docs/拿到机器先看.md','自检.bat','pack/scripts/stem_check.py']
    for item in required:require((BASE/item).is_file(), '发布包缺少 '+item)
    for p in (BASE/'examples').iterdir():
        if p.is_file():files[Path('理科资料')/p.name] = p
    renames = {'适配说明.md':'JINGAN_BTWRITER_适配说明.md','拿到机器先看.md':'拿到机器先看.txt'}
    def map_link(match):
        target=match.group(1)
        target=target.replace('../docs/','').replace('../examples/','理科资料/').replace('../fonts/README.md','字库说明.md').replace('../fonts/','fonts/')
        for folder in ('tools','tests','pack'):
            target=target.replace('../'+folder+'/', 'btwriter-pack/'+folder+'/')
        return ']('+renames.get(target,target)+')'
    for p in [*(BASE/'docs').glob('*.md'), BASE/'fonts/README.md']:
        if p==BASE/'docs/README.md':continue
        name = '字库说明.md' if p.name=='README.md' else renames.get(p.name,p.name)
        text = re.sub(r'\]\(([^)]+)\)',map_link,p.read_text(encoding='utf8'))
        files[Path(name)] = text.encode('utf-8-sig' if name.endswith('.txt') else 'utf8')
    # Carry a self-contained copy of the checks without a second 127 MB of fonts.
    tools = Path('btwriter-pack')
    for pattern in ['pack/scripts/*.py','pack/config/*.json','pack/daily/*.bat','pack/data/presets/*.json',
                    'tools/check_pack_fonts.py','tests/font_manifest.tsv','examples/*','自检.bat']:
        for p in BASE.glob(pattern):
            if p.is_file():files[tools / p.relative_to(BASE)] = p
    for name in ('_adapt_check','_e2e_check','_consistency_check','_db_insert','_install_profile','convert_gfonts'):
        wrapper = f'''# BtWriter compatibility launcher. Source of truth: btwriter-pack/pack/scripts.
import runpy,sys
from pathlib import Path
if __name__ == '__main__':
    root=Path(__file__).resolve().parent
    folder=root/'btwriter-pack/pack/scripts'
    sys.path.insert(0,str(folder))
    if '{name}' in ('_db_insert','_install_profile'):
        raise SystemExit('请使用完整发布包的一键安装.bat 来更新配置和数据库。')
    if '{name}' == 'convert_gfonts' and len(sys.argv)>1 and not any(a.split('=')[0]=='--out-dir' for a in sys.argv):
        sys.argv.extend(['--out-dir',str(root/'fonts')])
    if '{name}' != 'convert_gfonts' and len(sys.argv)==1:
        sys.argv.extend(['--inkcraft',str(root)])
    runpy.run_path(str(folder/'{name}.py'),run_name='__main__')
'''
        files[Path(name+'.py')] = wrapper.encode()
    files[Path('gfont_to_hwfont.py')] = pack/'scripts/gfont_to_hwfont.py'
    launcher = '@echo off\nsetlocal\ncd /d "%~dp0btwriter-pack"\ncall check.bat "%~dp0."\nexit /b %errorlevel%\n'
    files[tools/'check.bat'] = BASE/'自检.bat'
    files[Path('离线自检.bat')] = launcher.replace('\n','\r\n').encode('ascii')
    prepared = prepare_database(root,stage,profile)
    # Abort before writing if the server came up during validation.
    require_idle(root, idle_check)
    db = Path('data/app.db')
    for suffix in ['-wal','-shm','-journal']:
        side = Path(str(db)+suffix)
        if (root/side).exists():files[side] = None
    files[db] = prepared
    return files


def atomic(target, src):
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp=Path(folder)/'write.tmp'
        if isinstance(src,bytes):temp.write_bytes(src)
        else:shutil.copyfile(src,temp)
        temp.replace(target)


def apply(root, changes, validate):
    changed = {}
    for rel, src in changes.items():
        path=root/rel
        require(path.resolve().is_relative_to(root) and not path.is_symlink(),f'路径异常：{path}')
        if path.exists() and src is not None and path.read_bytes()==(src if isinstance(src,bytes) else src.read_bytes()):continue
        changed[rel]=src
    if not changed:
        validate();return
    backup=root/'data/btwriter-backups'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True)
    print('备份目录',backup,flush=True)
    undo=[]
    for rel in changed:
        if (root/rel).exists():
            (backup/rel).parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(root/rel,backup/rel)
    journal=backup/'changes.json'
    E.write_json(journal,{str(k):(backup/k).exists() for k in changed})
    try:
        for rel,src in changed.items():
            if src is None:(root/rel).unlink()
            else:atomic(root/rel,src)
            undo.append(rel)
        validate()
    except BaseException:
        errors=[]
        for rel in reversed(undo):
            try:
                if (backup/rel).exists():atomic(root/rel,backup/rel)
                else:(root/rel).unlink(missing_ok=True)
            except Exception as exc:errors.append(str(exc))
        if errors:raise RuntimeError(f'回滚未完成，请保留备份 {backup}: {errors}')
        print('已恢复安装前的文件。',file=sys.stderr)
        raise


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--inkcraft')
    args=parser.parse_args()
    if args.inkcraft is not None and not args.inkcraft.strip():parser.error('目标目录不能为空')
    root=E.find_inkcraft_root(args.inkcraft)
    require(BASE != root / 'btwriter-pack', '请从完整解压的发布包安装')
    require(__debug__,'请关闭 Python 优化模式后重新安装')
    print('正在检查环境、机型、模板与 76 套字库…',root,flush=True)
    E.ensure_backend(root)
    from inkcraft.update.bundle import install_lock
    def busy():
        raise RuntimeError('另一个安装正在进行')
    runtime(root)
    with install_lock(root,busy), tempfile.TemporaryDirectory(prefix='BtWriter-') as td:
        changes=plan(root,Path(td))
        def validate():
            from check_pack_fonts import verify_fonts
            verify_fonts(BASE,root)
            check_installation(BASE/'pack',root,check_pack(BASE/'pack'))
            for rel,src in changes.items():
                if rel.as_posix().startswith('data/app.db'):continue
                if src is None:require(not (root/rel).exists(),str(rel))
                else:require((root/rel).read_bytes()==(src if isinstance(src,bytes) else src.read_bytes()),str(rel))
        from inkcraft.update.bundle import server_is_running
        require_idle(root,server_is_running)
        apply(root,changes,validate)
    print('安装及回读通过。请阅读「拿到机器先看.txt」。未发出任何串口指令。')


if __name__=='__main__':
    try:main()
    except Exception as exc:raise SystemExit(f'安装失败：{exc}')
