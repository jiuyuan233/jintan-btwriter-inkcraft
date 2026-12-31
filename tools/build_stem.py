"""Local InkCraft 2.3 font builder. Keep source fonts intact."""
from pathlib import Path
import uuid, numpy as np, datetime, tempfile
from contextlib import ExitStack
from hwfont_sdk.reader import HwFontReader as R
from hwfont_sdk.writer import HwFontWriter as W
ROOT=Path(__file__).resolve().parents[1]; F=ROOT/'fonts'
SYMS='αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ℃°→⇌↑↓±×÷∫∞√≥≤≈≠∑∏∠⊥∥∈∩∪∴∵∝∇∂∉⊂⊆∅∀∃−⇒↔△∽≡‰′″·πμΩρλθΦσΔ'
custom={'−':[[(170,510),(830,510)]],'∇':[[(150,210),(850,210),(500,820),(150,210)]], '∂':[[(250,235),(375,180),(545,185),(669,281),(719,445),(688,656),(569,788),(380,821),(247,730),(240,567),(328,456),(505,410),(643,470),(692,545)]], '⊂':[[(794,216),(405,216),(262,268),(173,399),(170,594),(256,729),(400,788),(794,788)]], '∀':[[(160,175),(500,843),(835,175)],[(300,443),(698,443)]], '∃':[[(185,180),(801,180),(801,820),(185,820)],[(801,500),(245,500)]], '∅':[[(round(500+282*np.cos(t)),round(500+282*np.sin(t))) for t in np.linspace(0,2*np.pi,33)],[(225,850),(775,150)]]}
custom['⊆']=[[(x,int(y*.84)) for x,y in custom['⊂'][0]],[(170,826),(814,826)]]
custom['∉']=custom['⊂']+[[(180,500),(756,500)],[(308,887),(688,100)]]
for key,y in [('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾',60),('₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎',535)]:
 for a,b in zip(key,'0123456789+-=()'): custom[a]=(b,y)
if __name__=='__main__':
 output=ROOT/'build'/'stem'
 output.mkdir(parents=True,exist_ok=True)
 if any(output.glob('*.hwfont')): raise SystemExit('请先移走 build/stem 内的旧生成文件')
 with ExitStack() as es:
  def load(p):return es.enter_context(R(next(F.glob(p+'*.hwfont'))))
  sym=load('如果梦'); regular=load('陈墨白_补写'); sources=[load('田英章'),regular]; shared=set(SYMS+''.join(custom)+'。，、；：（）！？【】《》“”'+''.join(chr(i) for i in range(33,127)))
  shared.update(c for src in [sym,*sources] for c in src.charset() if 0x4e00<=ord(c)<=0x9fff)
  for base,name,fn in zip(sources,['理科楷书 · 田英章增强','理科行书 · 陈墨白增强'],['STEM_Kai','STEM_Xing']):
   meta=base.meta.model_copy(update=dict(writer_name=name,writer_alias=name,writer_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'local:jingan/'+fn)),author='本地合成 / '+base.meta.writer_name+' + 如果梦 + 陈墨白',builder='build_stem.py',preview_text='数学物理化学πΩ',created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),style_tags=['理科','中文'],model='STEM'))
   with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
    path=Path(tmp)/(fn+'.hwfont');w=W(path,meta,overwrite=True)
    for c in sorted(base.charset()|shared):
     if c in custom:
      v=custom[c];adv=1000
      if isinstance(v,tuple):
       b,y=v;g=regular.variants(b)[0];x0,y0,x1,y1=g.bbox;scale=min(370/max(y1-y0,1),390/max(x1-x0,1),.65);adv=530
       v=[np.rint((s.pts.astype(float)-[(x0+x1)/2,(y0+y1)/2])*scale+[265,y+185]).astype('int16') for s in g.strokes]
      w.add_variant(c,v,advance=adv);continue
     src=next(t for t in ([regular,base,sym] if 33<=ord(c)<=126 else [base,sources[0],sym,regular]) if t.has(c))
     for g in src.variants(c):w.add_variant(c,[s.pts for s in g.strokes],advance=1000 if 0x4e00<=ord(c)<=0x9fff else g.advance,quality=g.quality,weight=g.weight,source=g.source)
    w.finalize()
    with R(path) as rr:
     assert rr.verify().ok and not shared-rr.charset();print(fn,len(rr.charset()),len(rr.charset()-base.charset()),rr.meta.coverage)
    path.rename(output/path.name)
