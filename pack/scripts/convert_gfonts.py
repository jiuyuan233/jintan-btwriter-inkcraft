"""把奎享 .gfont 批量转换为 InkCraft 的 .hwfont。

用法:
  .venv\\Scripts\\python.exe convert_gfonts.py <gfont文件或目录> [--out-dir fonts] [--limit N]
                                           [--variants 1] [--max-chars N] [--dry-run]

要点:
- .gfont 是 zip 容器，成员名=Unicode 码点；单字: code(2)+00 00+nfloat(2) + 大端float32×nfloat + u32标志数 + 标志字节(0=新笔画,1=续画)
- gfont 坐标 y 向上、每字体尺度不同 → 用该字体“逐字框分位中位数”自动求字身框，映射到与参考字库一致的标准字框(y向下)
- 输出 hwfont: units_per_em=1000, baseline_y=800, advance=1000
"""
from __future__ import annotations
import argparse, struct, sys, zipfile, uuid, datetime, hashlib, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gfont_to_hwfont as G
from hwfont_sdk.schema import HwFontMeta, CoverageSummary
from hwfont_sdk.writer import HwFontWriter


def is_hanzi(cp): return 0x4E00 <= cp <= 0x9FFF
def classify(cp):
    if is_hanzi(cp): return "cjk"
    if 0x30 <= cp <= 0x39: return "digit"
    if 0x41 <= cp <= 0x5A or 0x61 <= cp <= 0x7A: return "latin"
    if cp in range(0x20, 0x7F): return "symbol"
    return "punct"


def auto_box(z: zipfile.ZipFile, sample=1500):
    """从该字体所有汉字的逐字框里取分位中位数，求字身框。"""
    names = [n for n in z.namelist() if n.isdigit() and is_hanzi(int(n))]
    if not names:
        names = [n for n in z.namelist() if n.isdigit()]
    rng = np.random.default_rng(1)
    if len(names) > sample:
        names = list(rng.choice(names, sample, replace=False))
    xmin_s, xmax_s, ymin_s, ymax_s = [], [], [], []
    for n in names:
        try:
            code, pts, flags = G.parse_glyph(z.read(n))
        except Exception:
            continue
        if not pts: continue
        a = np.array(pts)
        xmin_s.append(a[:,0].min()); xmax_s.append(a[:,0].max())
        ymin_s.append(a[:,1].min()); ymax_s.append(a[:,1].max())
    def q(arr,p): return float(np.percentile(arr,p))
    # gfont y 向下：字身顶 = ymax 的 50% 附近需用 ymin? 注意：y 小=顶
    # 逐字: ymin=该字最上(顶), ymax=该字最下(底)
    # 字身框: y_top = median(ymin)  (各字顶的中位数) ; y_bottom = median(ymax)
    return G.GFontBox(x0=q(xmin_s,50), x1=q(xmax_s,50), y_top=q(ymin_s,50), y_bottom=q(ymax_s,50))


def convert_one(gfont_path: Path, out_dir: Path, variants=1, max_chars=None, dry=False):
    name = gfont_path.stem
    work = out_dir / ".work"
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(gfont_path) as z:
        box = auto_box(z)
        members = [n for n in z.namelist() if n.isdigit()]
        members.sort(key=lambda n: int(n))
        if max_chars: members = members[:max_chars]

        # 临时文件放到 .work 子目录，避免被 fonts/*.hwfont 的热加载扫描到造成占用
        tmp = work / (name + ".hwfont")
        meta = HwFontMeta(
            writer_id=str(uuid.uuid4()),
            writer_name=name,
            writer_alias="奎享字库转换",
            author="奎享 gcodeFonts (转换)",
            version="1.0.0",
            style_tags=["手写", "gfont转换"],
            units_per_em=1000, baseline_y=800, x_height=440, cap_height=680,
            default_advance=1000,
            builder="convert_gfonts.py",
            model="gfont->hwfont",
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            license="Personal / Authorized Handwriting License",
            preview_text="永和九年岁在癸丑", preview_char="永",
        )
        w = HwFontWriter(tmp, meta, overwrite=True) if not dry else None
        cnt_cjk=cnt_latin=cnt_digit=cnt_punct=cnt_symbol=0
        ok=0; skipped=0
        for n in members:
            cp = int(n)
            # 跳过非法码点（代理区 0xD800-0xDFFF 及超范围），否则 chr() 会产生孤立代理导致写入崩溃
            if 0xD800 <= cp <= 0xDFFF or cp > 0x10FFFF or cp < 0x20:
                skipped += 1; continue
            try:
                code, pts, flags = G.parse_glyph(z.read(n))
            except Exception:
                skipped+=1; continue
            if not pts: skipped+=1; continue
            strokes = G.glyph_to_hwfont_strokes(pts, flags, box)
            # hwfont 限制单字最多 64 笔；超出则丢弃（极少数非常复杂的字）
            if not strokes or len(strokes) > 64:
                skipped+=1; continue
            if not dry:
                for _ in range(max(1,variants)):
                    w.add_variant(chr(cp), strokes, source="scan", quality=1.0)
            ok+=1
            c=classify(cp)
            if c=="cjk":cnt_cjk+=1
            elif c=="latin":cnt_latin+=1
            elif c=="digit":cnt_digit+=1
            elif c=="punct":cnt_punct+=1
            else:cnt_symbol+=1
        if not dry:
            w.finalize()
            final = out_dir / (name + ".hwfont")
            if final.exists():
                try: final.unlink()
                except PermissionError:
                    time.sleep(1.0); final.unlink()
            try:
                tmp.replace(final)
            except PermissionError:
                time.sleep(1.0); tmp.replace(final)
    cov=CoverageSummary(cjk=cnt_cjk,latin=cnt_latin,digit=cnt_digit,punct=cnt_punct,symbol=cnt_symbol)
    # 清掉临时工作目录（转换完就不再需要）
    try:
        if work.is_dir() and not any(work.iterdir()):
            work.rmdir()
    except Exception:
        pass
    print(f"[{'DRY' if dry else 'OK'}] {name}: 字={ok} 跳过={skipped} 覆盖={cov}")
    print(f"     字身框 {box}")
    return final if not dry else None


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent/"fonts"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--variants", type=int, default=1)
    ap.add_argument("--max-chars", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a=ap.parse_args()
    src=Path(a.src); out=Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    files = sorted(src.glob("*.gfont")) if src.is_dir() else [src]
    if a.limit: files=files[:a.limit]
    for f in files:
        try:
            convert_one(f, out, variants=a.variants, max_chars=(a.max_chars or None), dry=a.dry_run)
        except Exception as e:
            print(f"[ERR] {f.name}: {e}")

if __name__=="__main__":
    main()
