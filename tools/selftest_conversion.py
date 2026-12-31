"""使用 InkCraft 的 Python 离线运行：python -B tools/selftest_conversion.py。

只在临时目录中创建合成样本，既不读取也不写入真实字库。
"""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pack/scripts'))
import convert_gfonts as conv
import normalize_font_names as norm
from hwfont_sdk.reader import HwFontReader


def glyph(cp=65):
    return struct.pack('>HHH4fI2B', cp, 0, 4, -1, -1, 1, 1, 2, 0, 1)


class Conversion(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.out = self.root / '输出'
        self.src = self.root / '\x7f字库.gfont'
        self.final = self.out / '字库.hwfont'
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))

    def archive(self, entries=None, path=None):
        with zipfile.ZipFile(path or self.src, 'w', zipfile.ZIP_DEFLATED) as z:
            for name, body in (entries if entries is not None else [('65', glyph())]):
                z.writestr(name, body)

    def convert(self, *args, src=None):
        return conv.main([str(src or self.src), '--out-dir', str(self.out), *args])

    def test_missing_empty_invalid(self):
        self.assertNotEqual(self.convert(), 0)
        self.assertNotEqual(self.convert(src=self.root), 0)
        self.src.write_bytes(b'invalid')
        self.assertNotEqual(self.convert(), 0)
        for entries in ([], [('127', glyph(127))], [('65', glyph()[:-1])],
                        [('65', glyph()), ('065', glyph())], [('65', glyph()[:-1] + b'\0')]):
            self.archive(entries)
            self.assertNotEqual(self.convert(), 0)
        self.assertFalse(self.final.exists())

    def test_partial_batch_exit_code(self):
        self.archive()
        (self.root / 'broken.gfont').write_bytes(b'broken')
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', conv.__file__, str(self.root),
                                 '--out-dir', str(self.out)], capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(self.final.is_file())

    def test_preflight_and_name_collision(self):
        self.archive()
        self.assertEqual(self.convert('--dry-run'), 0)
        self.assertFalse(self.out.exists())
        self.archive(path=self.root / '字库.gfont')
        self.archive(path=self.root / '\x7f.gfont')
        self.assertNotEqual(self.convert('--force', src=self.root), 0)
        self.assertFalse(self.out.exists())

    def test_preserve_and_backup(self):
        self.archive()
        self.assertEqual(self.convert(), 0)
        old = self.final.read_bytes()
        with HwFontReader(self.final) as reader:
            self.assertTrue(reader.verify().ok)
            self.assertEqual(reader.meta.writer_name, '字库')
            points = reader.variants('A')[0].strokes[0].pts
            self.assertLess(points[0, 1], points[1, 1])
        self.assertEqual(self.convert(), 0)
        self.assertNotEqual(self.convert('--variants', '2'), 0)
        self.assertEqual(self.convert('--variants', '2', '--overwrite', '--dry-run'), 0)
        self.assertEqual(self.final.read_bytes(), old)
        self.assertEqual(list(self.out.iterdir()), [self.final])
        self.assertEqual(self.convert('--variants', '2', '--overwrite'), 0)
        self.assertEqual([p.read_bytes() for p in self.out.glob('*.bak')], [old])
        with HwFontReader(self.final) as reader:
            self.assertTrue(reader.verify().ok)
            self.assertEqual(reader.meta.variant_count, 2)

    def test_unknown_existing_file_and_active_database(self):
        self.archive()
        self.out.mkdir()
        self.final.write_bytes(b'user data')
        self.assertNotEqual(self.convert(), 0)
        journal = self.out / (self.final.name + '-wal')
        journal.write_bytes(b'pending')
        self.assertNotEqual(self.convert('--overwrite'), 0)
        self.assertEqual(self.final.read_bytes(), b'user data')
        self.assertEqual(journal.read_bytes(), b'pending')
        journal.unlink()
        self.assertEqual(self.convert('--overwrite'), 0)
        self.assertEqual([p.read_bytes() for p in self.out.glob('*.bak')], [b'user data'])
        with HwFontReader(self.final) as reader:
            self.assertTrue(reader.verify().ok)

    def test_failed_verification_backup_and_replace(self):
        self.archive()
        self.assertEqual(self.convert(), 0)
        old = self.final.read_bytes()
        self.archive([('65', glyph()), ('66', b'bad')])
        self.assertNotEqual(self.convert('--overwrite'), 0)
        self.assertEqual(self.final.read_bytes(), old)
        self.archive()
        for obj, method in ((HwFontReader, 'verify'), (conv.shutil, 'copyfileobj'), (conv.os, 'replace')):
            with patch.object(obj, method, side_effect=OSError('模拟失败')) as failed:
                self.assertNotEqual(self.convert('--variants', '2', '--overwrite'), 0)
                failed.assert_called_once()
            self.assertEqual(self.final.read_bytes(), old)
            self.assertFalse(list(self.out.glob('.gfont-*')))
        self.assertEqual([p.read_bytes() for p in self.out.glob('*.bak')], [old])


class Normalization(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.enterContext(patch.multiple(norm, ROOT=root, FONTS=root / 'fonts'))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        for directory in ('fonts', 'docs', 'tests'):
            (root / directory).mkdir()
        self.old = norm.FONTS / '\x7f熊.hwfont'
        self.old.write_bytes(b'old')
        self.new = norm.FONTS / '熊.hwfont'
        self.refs = {
            root / 'docs/字库清单.md': '# 标题\r\n| \x7f熊 |\r\n\n\t\x7f其他\r\n',
            root / 'fonts/README.md': '文件 `\x7f熊.hwfont`\n\n尾行',
            root / 'fonts/font_report.csv': '\ufefffont,n\r\n"\x7f熊.hwfont","1"\r\n\x7f其他,2',
            root / 'tests/font_manifest.tsv': '\x7f熊.hwfont\t123\r\n\x7f其他\t456\r\n',
        }
        for path, text in self.refs.items():
            path.write_bytes(text.encode())

    def check_original(self):
        self.assertEqual(self.old.read_bytes(), b'old')
        for path, text in self.refs.items():
            self.assertEqual(path.read_bytes(), text.encode())

    def test_line_endings_and_fields(self):
        self.assertEqual(norm.main([]), 0)
        self.check_original()
        self.assertEqual(norm.main(['--apply']), 0)
        self.assertEqual(self.new.read_bytes(), b'old')
        for path, text in self.refs.items():
            self.assertEqual(path.read_bytes(), text.replace('\x7f熊', '熊').encode())

    def test_collisions(self):
        for p in (self.new, norm.FONTS / '熊\x7f.hwfont'):
            p.write_bytes(b'other')
            self.assertNotEqual(norm.main(['--apply']), 0)
            self.check_original()
            self.assertEqual(p.read_bytes(), b'other')
            p.unlink()

    def test_rollback(self):
        original = norm.replace_file

        def fail_markdown(path, data):
            if path.suffix == '.md':
                raise PermissionError('模拟目标被占用')
            original(path, data)

        with patch.object(norm, 'replace_file', fail_markdown):
            self.assertNotEqual(norm.main(['--apply']), 0)
        self.check_original()
        self.assertFalse(self.new.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
