"""书写前检查 / 一键修复 $1=255（保持 Z 电机不松笔）。

背景：本机 Z 笔架有弹簧，$1=25 时 Z 电机到位后停 25ms 就断电，弹簧把笔缩回 → 写不出墨。
所以每次书写前应确保 $1=255。

用法（在 inkcraft-windows 目录）:
    .venv\\Scripts\\python.exe precheck.py          # 只检查，不改
    .venv\\Scripts\\python.exe precheck.py --fix     # 检查并自动设为 255（书写前用）
    .venv\\Scripts\\python.exe precheck.py --cool    # 用完后设回 25 让电机散热
    .venv\\Scripts\\python.exe precheck.py --port COM4   # 指定串口（默认自动找 CH340）
"""
from __future__ import annotations

import sys
import time

import sys, io
import serial
from serial.tools import list_ports

# 控制台编码保护（英文 Windows 的 GBK/cp1252 下也不崩）
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BAUD = 115200


def find_port(preferred: str | None = None) -> str:
    if preferred:
        return preferred
    ports = list(list_ports.comports())
    for p in ports:
        desc = (p.description or "").upper()
        if "CH340" in desc or "USB-SERIAL" in desc or "USB SERIAL" in desc:
            return p.device
    if ports:
        return ports[0].device
    raise SystemExit("没有找到串口设备：请确认写字机已通电、USB 已插好。")


def open_board(port: str):
    s = serial.Serial(port, BAUD, timeout=0.3, dsrdtr=False, rtscts=False, xonxoff=False)
    time.sleep(0.3)
    s.reset_input_buffer()

    def cmd(line: str, wait: float = 1.0) -> str:
        s.reset_input_buffer()
        s.write((line + "\n").encode())
        t = time.time()
        buf = b""
        while time.time() - t < wait:
            buf += s.read_all()
            time.sleep(0.02)
        return buf.decode("utf-8", "replace")

    settings = cmd("$$", 1.8)
    s.write(b"?")
    time.sleep(0.4)
    state = s.read_all().decode("utf-8", "replace").strip()
    return s, cmd, settings, state


def get_setting(settings_text: str, code: str) -> str | None:
    for line in settings_text.splitlines():
        line = line.strip()
        if line.startswith(code + "="):
            return line.split("=", 1)[1]
    return None


def parse_opt(name: str) -> str | None:
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def main():
    fix = "--fix" in sys.argv
    cool = "--cool" in sys.argv
    port = parse_opt("--port") or find_port()

    try:
        s, cmd, settings, state = open_board(port)
    except SystemExit as e:
        print(f"[错误] {e}")
        sys.exit(2)
    except Exception as e:
        print(f"[错误] 打不开 {port}: {e}")
        print("    如果墨迹工坊正在“已连接”状态，请先在里面点【断开】，再运行本检查。")
        sys.exit(2)

    try:
        cur = get_setting(settings, "$1")
        print(f"串口 {port} 已连上。")
        print(f"当前状态: {state}")
        print(f"当前 $1 = {cur}")
        print("")

        if cool:
            cmd("$1=25", 0.8)
            print("已设为 $1=25（散热模式）。下次书写前请再运行【书写前检查】改回 255。")
            return

        need = (cur != "255")
        if need and fix:
            cmd("$1=255", 0.8)
            time.sleep(0.2)
            chk = get_setting(cmd("$$", 1.8), "$1")
            print(f"已设为 $1={chk}  [OK]  可以开始书写了。")
        elif need and not fix:
            print("[!] $1 不是 255 —— 现在书写很可能写不出墨（笔会回弹缩回）。")
            print("    修复：加 --fix  或直接双击【书写前检查.bat】")
        else:
            print("[OK] $1=255，状态正常，可以开始书写。")

        print("")
        for code, expect in (("$100", "80"), ("$101", "80"), ("$102", "100")):
            v = get_setting(settings, code) or "?"
            flag = "OK" if v.startswith(expect) else f"⚠ 应为 {expect}"
            print(f"   {code} = {v}   {flag}")
    finally:
        s.close()


if __name__ == "__main__":
    main()
