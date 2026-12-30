"""gfont(奎享) -> hwfont(InkCraft) 转换核心。

修正要点（2026-12-30 实测）：
- gfont 坐标是**屏幕坐标：y 向下为正**（y 小=上方/字顶，y 大=下方/字底），与 hwfont 一致，**不翻转**。
- 之前误当 y 向上做了翻转，导致字形上下颠倒，已改正。
- 每字体尺度不同 → 用该字体“逐字框分位的中间值”求字身框，映射到与参考字库一致的标准字框。

gfont 单字二进制：code(2BE) 00 00 nfloat(2BE) + nfloat 个大端 float32(x,y 交替) + u32 标志数 + 标志字节(0=新笔画起点,1=续画)
"""
from __future__ import annotations
import struct
import numpy as np

# 目标标准字框（hwfont 单位）——与参考字库实测中位一致
TARGET_LEFT = 134.0
TARGET_RIGHT = 895.0
TARGET_TOP = 165.0      # 字身顶（y 小）
TARGET_BOTTOM = 833.0   # 字身底（y 大）
ADVANCE = 1000


def parse_glyph(b: bytes):
    if len(b) < 6:
        return None
    code = struct.unpack(">H", b[:2])[0]
    nf = struct.unpack(">H", b[4:6])[0]
    need = 6 + 4 * nf
    if need > len(b) or nf < 2:
        return code, [], []
    fl = struct.unpack(">" + "f" * nf, b[6:need])
    pts = [(fl[i], fl[i + 1]) for i in range(0, nf - 1, 2)]
    flags = []
    if need + 4 <= len(b):
        fc = struct.unpack(">I", b[need:need + 4])[0]
        if need + 4 + fc <= len(b):
            flags = list(b[need + 4:need + 4 + fc])
    return code, pts, flags


def split_strokes(pts, flags):
    strokes, cur = [], []
    for i, p in enumerate(pts):
        f = flags[i] if i < len(flags) else 1
        if i == 0:
            cur = [p]; continue
        if f == 0:
            if len(cur) >= 2: strokes.append(cur)
            cur = [p]
        else:
            cur.append(p)
    if len(cur) >= 2: strokes.append(cur)
    return strokes


class GFontBox:
    """gfont 字身框（屏幕坐标：y 向下）。"""
    __slots__ = ("x0", "x1", "y_top", "y_bottom")
    def __init__(self, x0, x1, y_top, y_bottom):
        self.x0 = float(x0); self.x1 = float(x1)
        self.y_top = float(y_top); self.y_bottom = float(y_bottom)
    def __repr__(self):
        return f"GFontBox(x[{self.x0:.0f},{self.x1:.0f}] y_top={self.y_top:.0f} y_bottom={self.y_bottom:.0f})"


def map_point(x, y, box: GFontBox):
    gw = max(1e-6, box.x1 - box.x0)
    gh = max(1e-6, box.y_bottom - box.y_top)
    sx = (TARGET_RIGHT - TARGET_LEFT) / gw
    sy = (TARGET_BOTTOM - TARGET_TOP) / gh
    nx = TARGET_LEFT + (x - box.x0) * sx
    ny = TARGET_TOP + (y - box.y_top) * sy   # 不翻转：y 小=顶
    return nx, ny


def glyph_to_hwfont_strokes(pts, flags, box: GFontBox):
    out = []
    for st in split_strokes(pts, flags):
        mapped = [map_point(x, y, box) for (x, y) in st]
        arr = np.array([[int(round(px)), int(round(py))] for px, py in mapped], dtype=np.int16)
        # 去掉相邻重复点（hwfont 不喜欢零长度段）
        if len(arr) >= 2:
            keep = [arr[0]]
            for row in arr[1:]:
                if abs(int(row[0]) - int(keep[-1][0])) or abs(int(row[1]) - int(keep[-1][1])):
                    keep.append(row)
            if len(keep) >= 2:
                out.append(np.array(keep, dtype=np.int16))
    return out
