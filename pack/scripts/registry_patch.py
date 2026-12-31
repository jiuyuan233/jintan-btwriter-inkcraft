"""Small, version-locked edits for the official InkCraft 2.3.0 distribution."""
from hashlib import sha256

FILE = 'backend/inkcraft/writers/registry.py'
ORIGINAL = 'f1c3e17cb21b8cdb32a455bb2edaceceae8b4e9ffa289a316f630c1b9c0ba431'
PATCHED = 'f5e886411fd5b2c8c54c414ef1a6b6c7dd47f514dfef80d73c18f4f12b8b0ba2'
DEFAULT = 'd8caa6ce-f1f4-5ff8-b24a-e5c588b59937'


def patched_registry(raw):
    text = raw.decode('utf-8').replace('\r\n', '\n')
    digest = sha256(text.encode()).hexdigest()
    if digest == PATCHED:
        return raw
    if digest != ORIGINAL:
        raise ValueError('registry.py 与支持的 InkCraft 2.3.0 源码不匹配，保留现有文件。')
    text = text.replace('self._active_writer_id: str | None = None',
                        f'self._active_writer_id: str | None = "{DEFAULT}"  # BtWriter: STEM Kai, if installed')
    text = text.replace('        reader = HwFontReader(path)\n        self._stamps', '''        reader = HwFontReader(path)
        # BtWriter Windows: keep a readable snapshot without locking the source file.
        if os.name == "nt":
            try:
                reader.detach()
            except Exception:
                reader.close()
                raise
        self._stamps''')
    compile(text, FILE, 'exec')
    if sha256(text.encode()).hexdigest() != PATCHED:
        raise ValueError('registry.py 补丁结果校验失败')
    return text.encode()
