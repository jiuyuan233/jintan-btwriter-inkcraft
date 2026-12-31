"""Independent smoke tests. A missing runtime must never cause a partial install."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pack/scripts'))
from install_all import apply, font_plan, sha


def main():
    with tempfile.TemporaryDirectory(prefix='模拟 安装 ') as td:
        app = Path(td).resolve()
        for sub in ['backend/inkcraft', 'fonts', '.venv', 'config']:
            (app/sub).mkdir(parents=True)
        marker=app/'backend/inkcraft/__init__.py'
        marker.write_text('__version__="2.3.0"',encoding='utf8')
        env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', JG_NO_PAUSE='1')
        ret = subprocess.run([sys.executable,'-S','pack/scripts/install_all.py','--inkcraft',td],
                             cwd=ROOT, env=env, capture_output=True)
        if ret.returncode == 0 or any(p.is_file() and p != marker for p in app.rglob('*')):
            raise RuntimeError('缺失依赖时安装未阻止或写入了文件')
        print('OK: rejected missing runtime before file writes')
        name='熊仔字体1.hwfont'
        legacy = app/'fonts'/('\x7f'+name)
        legacy.write_bytes(b'user-original')
        clean = app/'fonts'/name
        clean.write_bytes((ROOT/'fonts'/name).read_bytes())
        try:font_plan(app)
        except ValueError as exc:
            if '冲突' not in str(exc):raise
        else:raise RuntimeError('没有阻止迁移冲突')
        if legacy.read_bytes()!=b'user-original' or sha(clean)!=sha(ROOT/'fonts'/name):raise RuntimeError('冲突时数据被更改')
        print('OK: preserved both colliding fonts')
        test=app/'test';test.write_bytes(b'original')
        def fail():raise RuntimeError('injected failure')
        try:apply(app,{Path('test'):b'changed',Path('new'):b'new',legacy.relative_to(app):None},fail)
        except RuntimeError as exc:
            if str(exc)!='injected failure':raise
        else:raise RuntimeError('未触发回滚')
        if test.read_bytes()!=b'original' or (app/'new').exists() or legacy.read_bytes()!=b'user-original':
            raise RuntimeError('回滚失败')
        print('OK: rollback after injected post-install failure')


if __name__=='__main__':main()
