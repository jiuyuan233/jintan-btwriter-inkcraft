"""在临时副本里验证发布包、清单及安装自检的成功和失败路径。不使用真实安装。"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from check_pack_fonts import ROOT, verify_bundle

CHECKS = ("tools/check_pack_fonts.py", "pack/scripts/_consistency_check.py")


def cli(repo: Path, app: Path, *args: str, success: bool, checks=CHECKS) -> None:
    # 即使调用者有自己的 InkCraft，测试进程也只允许看到指定的临时路径。
    env = dict(os.environ, INKCRAFT_ROOT=str(app), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for script in checks:
        result = subprocess.run([sys.executable, str(repo / script), *args], cwd=repo,
                                env=env, capture_output=True, text=True, encoding="utf-8")
        output = result.stdout + result.stderr
        if (result.returncode == 0) != success or "Traceback" in output:
            raise AssertionError(f"{script} {args} 返回 {result.returncode}：\n{output}")


def reject(repo: Path, message: str) -> None:
    try:
        verify_bundle(repo)
    except ValueError as exc:
        if message not in str(exc):
            raise AssertionError(f"预期报错 {message!r}，实际：{exc}") from exc
    else:
        raise AssertionError(f"未拒绝：{message}")


def check_manifest(repo: Path) -> None:
    manifest = repo / "tests/font_manifest.tsv"
    original = manifest.read_bytes()
    rows = [line.split("\t") for line in original.decode("utf-8-sig").splitlines()]
    first = repo / "fonts" / rows[0][0]
    other = repo / "fonts" / rows[1][0]
    data = first.read_bytes()

    def write(entries):
        manifest.write_text("".join("\t".join(row) + "\n" for row in entries), encoding="utf-8")

    verify_bundle(repo)
    manifest.unlink()
    reject(repo, "font_manifest.tsv")
    write([])
    reject(repo, "76")
    write(rows[1:])
    reject(repo, "76")
    write([rows[0], *rows[:-1]])
    reject(repo, "重复文件名")
    for index, value, message in ((0, "换名不换数量.hwfont", "缺少字库"), (1, "1", "大小不符"),
                                  (2, "0" * 64, "与清单不符"), (2, "0" * 15, "非法 SHA-256"),
                                  (3, "zip=True", "文件类型"), (4, "sqlite=False", "文件类型")):
        changed = rows[0].copy()
        changed[index] = value
        write([changed, *rows[1:]])
        reject(repo, message)
    write([[n, size, h[:16], z, s] for n, size, h, z, s in rows])
    verify_bundle(repo)
    moved = first.rename(first.with_name("改名.hwfont"))
    reject(repo, "缺少字库")
    moved.rename(first)
    with closing(sqlite3.connect(other)) as con:
        other_id = con.execute("SELECT value FROM meta WHERE key='writer_id'").fetchone()[0]
    # 更新临时清单的摘要，确保失败来自内部字段检查，而不是摘要不一致。
    for key, value, message in (("writer_name", json.dumps("坏\x7f名字"), "writer_name"),
                                ("writer_id", other_id, "writer_id 重复")):
        with closing(sqlite3.connect(first)) as con:
            con.execute("UPDATE meta SET value=? WHERE key=?", (value, key))
            con.commit()
        edited = first.read_bytes()
        write([[first.name, str(len(edited)), hashlib.sha256(edited).hexdigest(), *rows[0][3:]], *rows[1:]])
        reject(repo, message)
        first.write_bytes(data)
    manifest.write_bytes(original)
    print("[OK] 清单完整性、旧摘要、同数改名、writer_name 控制字符、重复 writer_id")


def fake_install(repo: Path, app: Path) -> None:
    # The fixture has no vendor sources. Pin its tiny registry in the temporary kit only.
    fixture = b'# simulated patched registry\n'
    stub = app / 'backend/inkcraft/writers/registry.py'
    stub.parent.mkdir(parents=True)
    stub.write_bytes(fixture)
    patch = repo/'pack/scripts/registry_patch.py'
    import re
    patch.write_text(re.sub(r"^PATCHED = '.*'$", "PATCHED = '" + hashlib.sha256(fixture).hexdigest() + "'",
                            patch.read_text(encoding='utf8'), flags=re.M),encoding='utf8')
    for folder in ("backend/inkcraft", ".venv", "config", "data/presets"):
        (app / folder).mkdir(parents=True, exist_ok=True)
    (app / "backend/inkcraft/__init__.py").write_text("raise AssertionError('do not import inkcraft')")
    for rel in ("config/jingan_btwriter.json", "data/presets/gaozhi_15.json"):
        shutil.copyfile(repo / "pack" / rel, app / rel)
    for src in [repo / "pack/scripts/precheck.py", *(repo / "pack/daily").glob("*.bat")]:
        shutil.copyfile(src, app / src.name)
    config = (app / "config/jingan_btwriter.json").read_text(encoding="utf-8")
    profile = json.loads(config)
    (app / "config/default_profiles.json").write_text(f"[{config}]", encoding="utf-8")
    with closing(sqlite3.connect(app / "data/app.db")) as con:
        con.execute("CREATE TABLE machine_profiles(profile_id, name, is_active, config_json)")
        con.execute("INSERT INTO machine_profiles VALUES(?, ?, 1, ?)",
                    (profile["profile_id"], profile["name"], config))
        con.commit()
    shutil.copytree(repo / "fonts", app / "fonts")
    (app / "fonts/额外用户字体.hwfont").write_bytes(b"user file")
    shutil.copytree(repo, app / "btwriter-pack", ignore=shutil.ignore_patterns("fonts"))


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="一致性 测试_") as tmp:
        repo = Path(tmp) / "发布包"
        app = Path(tmp) / "模拟安装"
        invalid = Path(tmp) / "不存在"
        shutil.copytree(ROOT / "pack", repo / "pack", ignore=shutil.ignore_patterns("__pycache__"))
        for rel in (CHECKS[0], "tests/font_manifest.tsv"):
            (repo / rel).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / rel, repo / rel)
        (repo / "fonts").mkdir()
        for font in (ROOT / "fonts").glob("*.hwfont"):
            shutil.copyfile(font, repo / "fonts" / font.name)
        check_manifest(repo)
        fake_install(repo, app)
        cli(repo, invalid, success=False)
        cli(repo, invalid, "--pack-only", success=True)
        cli(repo, app, "--inkcraft", str(invalid), success=False)
        cli(repo, app, "--pack-only", "--inkcraft", str(app), success=False)
        cli(repo, app, success=True)
        cli(repo, invalid, "--inkcraft", str(app), success=True)
        installed = app / 'precheck.py'
        original = installed.read_bytes()
        installed.write_bytes(original.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))
        cli(repo, app, success=True, checks=CHECKS[1:])
        installed.write_bytes(original + b'changed')
        cli(repo, app, success=False, checks=CHECKS[1:])
        installed.write_bytes(original)
        tools = app / "btwriter-pack"
        cli(tools, app, success=True)
        cli(tools, app, "--pack-only", success=False)
        font = app / "fonts/STEM_Kai.hwfont"
        data = font.read_bytes()
        font.unlink()
        cli(repo, app, success=False)
        font.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        cli(repo, app, success=False)
        cli(tools, app, success=False)
        font.write_bytes(data)
        stub = app / 'backend/inkcraft/writers/registry.py'
        original = stub.read_bytes()
        stub.write_bytes(b'changed')
        cli(repo, app, success=False, checks=CHECKS[1:])
        stub.write_bytes(original)
        (app / "data/app.db").unlink()
        cli(repo, app, success=False, checks=CHECKS[1:])
        print("[OK] 默认/显式路径、仅发布包、额外字体、安装工具副本、缺失/等长损坏字体、缺失 DB")


if __name__ == "__main__":
    main()
