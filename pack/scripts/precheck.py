"""金干 BtWriter 书写前检查（默认只读）。

precheck.py [--port COM4] [--fix | --cool]
--fix 保持 Z 电机通电（$1=255）；--cool 用完散热（$1=25）。
退出码：0 目标已确认，1 只读检查发现未就绪，2 参数、串口或设备核验失败。
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import re
import sys
import time

import serial
from serial.tools import list_ports

BAUD = 115200
STEPS = {"$100": 80, "$101": 80, "$102": 100}


def is_ch340(p) -> bool:
    vid, pid = getattr(p, 'vid', None), getattr(p, 'pid', None)
    if vid is not None or pid is not None:
        return (vid, pid) == (0x1A86, 0x7523)
    return bool(re.search(r'\bCH340[A-Z]?\b', p.description or '', re.I))


def find_port(preferred: str | None = None) -> str:
    choices = [p.device for p in list_ports.comports() if is_ch340(p)]
    if preferred is not None:
        choices = [p for p in choices if p.casefold() == preferred.casefold()]
    if not choices:
        raise ValueError(f"未找到匹配的 CH340 串口 {preferred or ''}，请检查供电和 USB。")
    if len(choices) != 1:
        raise ValueError(f"多个 CH340 串口：{', '.join(choices)}，请确认并用 --port 指定。")
    return choices[0]


def get_setting(settings_text: str, code: str) -> str | None:
    values = [line.strip().split('=', 1)[1].strip() for line in settings_text.splitlines()
              if line.strip().startswith(code + '=')]
    if len(values) > 1:
        raise ValueError(f"重复参数 {code}")
    return values[0] if values else None


def check_settings(settings: str) -> int:
    if get_setting(settings, '$32') not in (None, '0'):
        raise ValueError('激光模式 $32 必须为 0')
    for code, expected in STEPS.items():
        value = get_setting(settings, code) or ''
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value) or Decimal(value) != expected:
            raise ValueError(f"步数 {code}={value or '?'}，应为 {expected}")
    cur = get_setting(settings, '$1') or ''
    if not re.fullmatch(r'[0-9]{1,3}', cur) or int(cur) > 255:
        raise ValueError(f"$1 缺失或无效：{cur!r}")
    return int(cur)


def check_model(info: str) -> None:
    models = []
    for line in info.splitlines():
        msg = line[5:-1].strip() if line.startswith('[MSG:') and line.endswith(']') else line
        if msg.startswith('Using machine:'):
            models.append(msg.partition(':')[2].strip())
    # BtWriter 1.3a reports the model via its BT name in $I, not the boot banner.
    bt = [line for line in info.splitlines() if 'Mode=BT:Name=' in line]
    if bt:
        if (len(bt)!=1 or not re.fullmatch(r'\[MSG:Mode=BT:Name=BtWriter\((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\):Status=Not connected\]',bt[0])
                or '[VER:1.3a.20221114:]' not in info.splitlines() or '[OPT:MPHB]' not in info.splitlines()):
            raise ValueError('BtWriter 版本、机型或蓝牙占用状态异常，拒绝操作。')
    if (models and models != ['BtWriter']) or (not models and not bt):
        raise ValueError('$I 未唯一确认 BtWriter，拒绝操作。')


def open_board(port: str):
    # 在打开前设置控制线，减少 ESP32 自动复位的风险。不发送复位、解锁或运动指令。
    s = serial.Serial(port=None, baudrate=BAUD, timeout=0.3, write_timeout=1.0)

    def cmd(line: str, wait: float = 1.0) -> str:
        realtime = line == '?'
        data = b'?' if realtime else (line + '\n').encode('ascii')
        if s.read_all():
            raise ValueError('收到非预期串口数据，请重新检查。')
        if s.write(data) != len(data):
            raise OSError(f'{line} 发送不完整')
        deadline = time.monotonic() + wait
        buf = bytearray()
        while time.monotonic() < deadline:
            chunk = s.read_all()
            if not chunk:
                time.sleep(0.01)
                continue
            buf.extend(chunk)
            if len(buf) > 65536:
                raise ValueError(f'{line} 回应过长')
            if not buf.endswith(b'\n'):
                continue
            text = buf.decode('utf-8').strip()
            lines = text.splitlines()
            if not lines:
                continue
            if any(x.strip().lower().startswith(('error', 'alarm', 'grbl')) for x in lines):
                raise ValueError(f'{line} 设备报错或重启：{text[:200]}')
            if realtime:
                if not re.fullmatch(r'<Idle\|[MW]Pos:-?[0-9]+(?:\.[0-9]+)?'
                                    r'(?:,-?[0-9]+(?:\.[0-9]+)?){2}(?:\|[^<>\r\n]+)?>', text):
                    raise ValueError(f'设备非空闲或状态无效：{text[:150]}')
                return text
            if 'ok' in lines:
                if lines[-1] != 'ok' or lines.count('ok') != 1 or '<' in text:
                    raise ValueError(f'{line} 回应不明确')
                if line.startswith('$1=') and lines != ['ok']:
                    raise ValueError(f'{line} 写入回应异常：{text[:150]}')
                return text
        raise TimeoutError(f'{line} 未收到完整回应，操作未确认。')

    try:
        s.dtr = s.rts = False
        s.port = port
        s.open()
        time.sleep(0.3)
        s.reset_input_buffer()
        check_model(cmd('$I', 1.8))
        settings = cmd('$$', 1.8)
        check_settings(settings)
        state = cmd('?')
        return s, cmd, settings, state
    except BaseException:
        s.close()
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fix', action='store_true')
    mode.add_argument('--cool', action='store_true')
    mode.add_argument('--view', action='store_true', help='只读查看机型/步数/状态，不改任何参数')
    parser.add_argument('--port', action='append', metavar='COM4')
    args = parser.parse_args(argv)
    if args.port and len(args.port) != 1:
        parser.error('只能指定一个 --port')
    target = 25 if args.cool else 255
    try:
        port = find_port(args.port[0] if args.port else None)
        s, cmd, settings, state = open_board(port)
        try:
            cur = check_settings(settings)
            if args.view:
                print(f'{port} BtWriter，$1={cur}，$100/$101/$102=80/80/100，状态 {state}')
                print('[OK] 只读查看完成，未修改任何参数。')
                return 0
            print(f'{port} BtWriter，步数 80/80/100，状态 {state}，当前 $1={cur}')
            if cur != target:
                if not (args.fix or args.cool):
                    print('[!] 未就绪：请确认设备后运行 precheck.py --fix。')
                    return 1
                cmd('?')  # 在真正写入前再次确认空闲
                cmd(f'$1={target}', 1.8)
                actual = check_settings(cmd('$$', 1.8))
                if actual != target:
                    raise ValueError(f'写入未确认：期望 $1={target}，回读 $1={actual}')
                cmd('?')
        finally:
            s.close()
    except Exception as exc:
        print(f'[错误] {exc}\n请确认墨迹工坊已断开，检查机器并重新读取参数。', file=sys.stderr)
        return 2
    print('[OK] $1=25，散热模式。下次书写前请运行 --fix。' if args.cool
          else '[OK] $1=255，书写前参数检查通过。')
    return 0


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
