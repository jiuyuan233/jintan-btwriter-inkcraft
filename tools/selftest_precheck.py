"""离线串口模拟：python -B tools/selftest_precheck.py；不导入真实 pyserial。"""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

script = Path(__file__).resolve().parents[1] / 'pack/scripts/precheck.py'
spec = importlib.util.spec_from_file_location('precheck', script)
pc = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'serial': NS(), 'serial.tools': NS(list_ports=NS())}):
    spec.loader.exec_module(pc)

CH = NS(device='COM4', description='USB-SERIAL CH340 (COM4)', vid=0x1A86, pid=0x7523)
OTHER = NS(device='COM1', description='USB Serial Port')
CH2 = NS(device='COM5', description='USB-SERIAL CH340')
ID = '[VER:1.3a.20221114:]\r\n[MSG:Using machine:BtWriter]\r\nok\r\n'
IDLE = '<Idle|MPos:0.000,0.000,0.000|FS:0,0|Pn:XY>\r\n'
SET = '$1=25\r\n$32=0\r\n$100=80.000\r\n$101=80\r\n$102=100.000\r\nok\r\n'
READY = SET.replace('$1=25', '$1=255')


class Board:
    def __init__(self, info=ID, settings=SET, states=None, ack='ok\r\n', back=READY):
        self.responses = {'$I\n': [info], '$$\n': [settings, back], '?': states or [IDLE] * 3,
                          '$1=255\n': [ack], '$1=25\n': [ack]}
        self.writes = []
        self.open = Mock()
        self.close = Mock()
        self.reset_input_buffer = Mock()
        self.buf = b''

    def write(self, data):
        line = data.decode('ascii')
        self.writes.append(line)
        response = self.responses[line].pop(0)
        if isinstance(response, Exception):
            raise response
        self.buf = response.encode()
        return len(data)

    def read_all(self):
        part, self.buf = self.buf[:13], self.buf[13:]
        return part


class Precheck(unittest.TestCase):
    def check(self, args, expected, board=None, ports=(OTHER, CH), changes=()):
        board = board or Board()
        pc.serial.Serial = Mock(return_value=board)
        pc.list_ports.comports = lambda: ports
        pc.time = NS(monotonic=iter(i / 100 for i in range(5000)).__next__, sleep=lambda _: None)
        log = io.StringIO()
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                rc = pc.main(args.split())
            except SystemExit as exc:
                rc = exc.code
        self.assertEqual(rc, expected, log.getvalue())
        self.assertEqual('[OK]' in log.getvalue(), expected == 0, log.getvalue())
        self.assertEqual([s for s in board.writes if s.startswith('$1=')], list(changes))
        if board.open.called:
            board.close.assert_called_once()
        return board

    def test_port_and_cli(self):
        for args, ports in [('', []), ('--fix', [OTHER]), ('--fix', [CH, CH2]),
                            ('--port COM1 --fix', [OTHER, CH]), ('--port COM7', [CH]),
                            ('--fix --cool', [CH]), ('--port', [CH]), ('--fi', [CH]),
                            ('--port COM4 --port COM4', [CH])]:
            with self.subTest(args=args, ports=ports):
                self.check(args, 2, ports=ports)
                pc.serial.Serial.assert_not_called()
        b = self.check('--port com5', 1, ports=[CH, CH2])
        self.assertEqual(b.port, 'COM5')

    def test_read_only_and_idempotent(self):
        self.assertEqual(self.check('', 1).writes, ['$I\n', '$$\n', '?'])
        self.check('', 0, Board(settings=READY))
        self.check('--fix', 0, Board(settings=READY))
        self.check('--cool', 0)

    def test_view_is_read_only(self):
        b = self.check('--view', 0, Board(settings=SET))
        self.assertEqual(b.writes, ['$I\n', '$$\n', '?'])
        b = self.check('--view', 0, Board(settings=READY))
        self.assertEqual(b.writes, ['$I\n', '$$\n', '?'])

    def test_write_and_verify_both_modes(self):
        for flag, before, after, cmd in [('--fix', SET, READY, '$1=255\n'),
                                         ('--cool', READY, SET, '$1=25\n')]:
            b = self.check(flag, 0, Board(settings=before, back=after), changes=[cmd])
            self.assertEqual(b.writes, ['$I\n', '$$\n', '?', '?', cmd, '$$\n', '?'])
            self.check(flag, 2, Board(settings=before, back=before), changes=[cmd])
            self.check(flag, 2, Board(settings=before, ack='error:3\nok\n'), changes=[cmd])
            self.check(flag, 2, Board(settings=before, ack='ok'), changes=[cmd])
            self.check(flag, 2, Board(settings=before, back=after, states=[IDLE, IDLE, 'ALARM:1\n']), changes=[cmd])

    def test_mismatch_or_incomplete(self):
        for info in ['', OSError('disconnect'), ID.replace('BtWriter', 'BtWriterPlus'),
                     '[MSG:Mode=BT:Name=BtWriter]\nok\n', ID.replace('ok', 'error:1')]:
            self.check('--fix', 2, Board(info=info))
        for old, new in [('80.000', '800'), ('=80\r', '=80.0001\r'), ('100.000', '1000'),
                         ('$1=25', ''), ('$1=25', '$1=255\n$1=25'), ('$32=0', '$32=1'), ('$32=0', ''),
                         ('100.000', 'nan'), ('ok', '')]:
            with self.subTest(new=new):
                self.check('--fix', 2, Board(settings=SET.replace(old, new)))

    def test_real_firmware_shape(self):
        info='[VER:1.3a.20221114:]\r\n[OPT:MPHB]\r\n[MSG:Mode=BT:Name=BtWriter(00:11:22:33:44:55):Status=Not connected]\r\nok\r\n'
        self.check('',0,Board(info=info,settings=READY))
        for wrong in ('Other','BtWriterPlus'):
            self.check('--fix',2,Board(info=info.replace('BtWriter',wrong)))
        self.check('--fix',2,Board(info=info.replace('Not connected','Connected')))
        self.check('--fix',2,Board(info=info.replace('MPHB','XXX')))

    def test_not_idle(self):
        for status in ['', 'Idle\n', 'ALARM:1\n', '<Idle|?>\n', IDLE.replace('Idle', 'Run'),
                       IDLE.replace('Idle', 'Hold:0'), IDLE.replace('Idle', 'Alarm')]:
            self.check('--fix', 2, Board(states=[status]))
            self.check('--cool', 2, Board(settings=READY, states=[IDLE, status]))


if __name__ == '__main__':
    unittest.main()
