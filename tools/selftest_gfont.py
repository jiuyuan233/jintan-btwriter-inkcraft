"""离线自测：不需要真实字库，用合成 .gfont 验证解析器与坐标映射。

用法:
    python tools/selftest_gfont.py
"""
import io
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pack" / "scripts"))
import gfont_to_hwfont as G


def build_gfont():
    """构造最小 gfont：一个「一」字，3 个点，标志 0/1/1。"""
    pts = [(-100.0, 0.0), (0.0, 0.0), (100.0, 0.0)]
    body = struct.pack(">H", 0x4E00) + b"\x00\x00" + struct.pack(">H", len(pts) * 2)
    for x, y in pts:
        body += struct.pack(">ff", x, y)
    flags = bytes([0, 1, 1])
    body += struct.pack(">I", len(flags)) + flags
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("19968", body)
    return buf.getvalue()


def main():
    data = build_gfont()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        code, pts, flags = G.parse_glyph(z.read("19968"))

    assert code == 0x4E00, f"码点错误: {code:#x}"
    assert len(pts) == 3, f"点数错误: {len(pts)}"
    assert flags == [0, 1, 1], f"标志错误: {flags}"

    strokes = G.split_strokes(pts, flags)
    assert len(strokes) == 1, f"应切成 1 笔: {len(strokes)}"
    assert len(strokes[0]) == 3, f"该笔应有 3 点"

    box = G.GFontBox(-100, 100, -10, 10)   # y_top=-10, y_bottom=10
    out = G.glyph_to_hwfont_strokes(pts, flags, box)
    assert len(out) == 1 and len(out[0]) >= 2, "转换结果为空"

    arr = out[0]
    # 不翻转检查：gfont y 小=顶 → hwfont y 小=顶；三点 y 相同，x 应递增
    xs = arr[:, 0]
    assert xs[0] < xs[-1], f"x 方向异常: {xs}"

    print("gfont 解析自测通过：", arr.tolist())


if __name__ == "__main__":
    main()
