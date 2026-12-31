from pathlib import Path
import argparse,json,re,sys
import inkcraft_env as E

if not __debug__:
    raise SystemExit("请关闭 Python 优化模式再运行自检，以免断言失效。")
from collections import Counter
base=E.pack_dir().parent
ap=argparse.ArgumentParser();ap.add_argument('--inkcraft');ap.add_argument('--preview',type=Path);ap.add_argument('--installed',action='store_true');args=ap.parse_args()
root=E.find_inkcraft_root(args.inkcraft);E.ensure_backend(root)
from inkcraft.docparse.service import parse_plain_text
from inkcraft.layout.composer import compose_document, LayoutConfig
from inkcraft.gcode.compiler import compile_page_gcode
from hwfont_sdk.reader import HwFontReader
from PIL import Image,ImageDraw
profile=E.load_profile(root)
config=LayoutConfig(**E.read_json((root if args.installed else E.pack_dir())/'data/presets/gaozhi_15.json')['config'])
from inkcraft.machine.alignment import AlignmentMark,solve_alignment,AlignmentError
from inkcraft.machine.geometry import page_to_machine
from math import cos,sin,dist,radians
for angle in (-1.5,0,1.5):
 def move(x,y):
  a=radians(angle);return 3+x*cos(a)-y*sin(a),2+y*cos(a)+x*sin(a)
 marks=tuple(AlignmentMark(p,move(*p)) for p in [(17,31),(17,227)])
 aligned=solve_alignment('offline',profile,190,265,marks).applied_to(profile)
 for i in range(15):
  for x in (17,173):
   y=31+14*i; assert dist(move(x,y),page_to_machine(x,y,190,265,aligned))<.01
try:solve_alignment('bad',profile,190,265,(AlignmentMark((17,31),(17,31)),AlignmentMark((17,227),(17,255))))
except AlignmentError:pass
else:raise AssertionError('wrong anchor distance not blocked')
print('套打平移、旋转和错点拦截通过')
def check(page):
 assert not page.missing_glyphs and not page.fallback_glyphs,(page.missing_glyphs[:3],page.fallback_glyphs[:3]);assert page.strokes
 lines=compile_page_gcode(page,profile,validate_bounds=True).lines
 zs=[float(z) for l in lines for z in re.findall(r'Z(-?[\d.]+)',l)];assert set(zs)=={0,8} and zs[-1]==0
 assert not any('$' in l or 'G92' in l for l in lines)
 for s in page.strokes:
  assert all(0<=v<=190 for v in s.pts[::2]) and all(0<=v<=265 for v in s.pts[1::2])
 return len(lines)
def render(page,name):
 im=Image.new('RGB',(1140,1590),'white');d=ImageDraw.Draw(im)
 for row in range(15):d.line((102,(31+row*14)*6,1038,(31+row*14)*6),'#e58d8d',1)
 for s in page.strokes:d.line([round(x*6) for x in s.pts],fill='#132741',width=2)
 args.preview.mkdir(exist_ok=True,parents=True);im.crop((60,80,1110,1410)).save(args.preview/(name+'.png'))
for fn in ['STEM_Kai','STEM_Xing']:
 with HwFontReader((root if args.installed else base)/'fonts'/(fn+'.hwfont')) as r:
  assert r.verify().ok
  def compose(t):return compose_document(parse_plain_text('',t,'offline'),r,config)
  n=len(r.variants('国')[0].strokes);pages=compose('国'*391);print(fn,'391 test',[(len(p.strokes)/n,p.bbox) for p in pages]);assert [len(p.strokes) for p in pages]==[390*n,n]
  points=[s.pts[:2] for s in pages[0].strokes[::n]]
  for i,(x,y) in enumerate(points):
   ox,oy=next((v.strokes[0].pts[0] for v in r.variants('国') if abs(x-17-6*(i%26)-v.strokes[0].pts[0][0]*.006)<.03 and abs(y-27.5-14*(i//26)-(v.strokes[0].pts[0][1]-800)*.006)<.03),(None,None))
   assert ox is not None,(i,x,y)
  for p in compose('数理化学光电磁场速度质量力热能'*26):check(p)
  for p in pages:check(p)
  text=(base/'examples/理科样张.txt').read_text(encoding='utf8').strip();pages=compose(text);print('sample',len(pages))
  for p in pages:
   if args.preview:render(p,fn+str(p.page_index))
   groups={}
   for s in p.strokes:groups.setdefault(s.block_id,[]).extend(s.pts[1::2])
   print('Y ranges',[(round(min(y),1),round(max(y),1)) for y in groups.values()]);print(Counter(s.kind for s in p.strokes),p.bbox,check(p))
  assert len(pages)==1 and len(groups)==15
  assert len({s.block_id for s in pages[0].strokes if s.kind=='formula'})==15
  for i,ys in enumerate(groups.values()):assert 17+14*i<min(ys)<max(ys)<31+14*i,(i,min(ys),max(ys))
  for q in compose('水 H₂O　硫酸根 SO₄²⁻　电阻 Ω　温度 ℃　箭头 ⇌ → ↑ ↓'):check(q)
  for line in (base/'examples/公式库.txt').read_text(encoding='utf8').splitlines():
   category,label,latex=line.split('|');qs=compose(label+' $'+latex+'$'); assert len(qs)==1 and any(s.kind=='formula' for s in qs[0].strokes),line
   try:check(qs[0]);assert qs[0].bbox[2]<=173.1 and qs[0].bbox[3]<=31.0 and qs[0].bbox[1]>=17
   except AssertionError as e:print('FAIL',line,qs[0].bbox);raise
  print(fn,'formula catalog OK')
