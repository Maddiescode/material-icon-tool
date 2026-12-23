import json,re,subprocess,tarfile,os,datetime,tempfile
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
import pathops
sh=lambda *a:subprocess.run(a,check=True,capture_output=True,text=True).stdout
HERE=os.path.dirname(os.path.abspath(__file__))
OUT,OLD=(os.path.join(HERE,f) for f in ('icons.json','legacy.json'))
os.chdir(tempfile.mkdtemp()); os.makedirs("src")
# 1. Google's current icon list and font (npm mirror of the Google Fonts release)
for p in ('@material-symbols/metadata','material-symbols'):
    tarfile.open(sh('npm','pack',p,'--silent').split()[-1]).extractall('src/'+p.split('/')[-1],filter='data')
names=sorted(json.load(open('src/metadata/package/versions.json')))
version=json.load(open('src/metadata/package/package.json'))['version']
font=TTFont('src/material-symbols/package/material-symbols-rounded.woff2')
glyphs=font.getGlyphSet(location={'FILL':0,'GRAD':0,'opsz':24,'wght':300})
# 2. Google's official SVG files: Rounded, weight 300, grade 0, 24px
if not os.path.isdir('src/g'):
    sh('git','clone','-q','--depth','1','--filter=blob:none','--no-checkout','https://github.com/google/material-design-icons.git','src/g')
sh('git','-C','src/g','sparse-checkout','set','--no-cone','symbols/web/*/materialsymbolsrounded/*_wght300_24px.svg')
sh('git','-C','src/g','checkout','-q','HEAD')
def official(n):
    f=f'src/g/symbols/web/{n}/materialsymbolsrounded/{n}_wght300_24px.svg'
    if os.path.exists(f):
        m=re.search(r' d="([^"]+)"',open(f).read())
        return m and m[1]
def drawn(n):
    if n not in glyphs: return None
    p=pathops.Path(); glyphs[n].draw(TransformPen(p.getPen(glyphSet=glyphs),(1,0,0,-1,0,0))); p.simplify()
    s=SVGPathPen(None,ntos=lambda v:f'{v:.2f}'.rstrip('0').rstrip('.')); p.draw(s); return s.getCommands()
# The repository can lag behind the font: use its file only if it draws the same shape
def current(n,g=None):
    a,b=official(n),drawn(g or n)
    if not a or not b: return b or a
    try:
        q=[pathops.Path(),pathops.Path()]
        for d,x in zip((a,b),q): parse_path(d,x.getPen()); x.simplify()
        return a if abs(pathops.op(*q,pathops.PathOp.XOR).area)<500 else b
    except Exception: return b
# 3. What changed in each recent Google release, from the per-icon version numbers
def history(keep=25):
    os.makedirs('h',exist_ok=True); prev=None; out=[]
    t=json.loads(sh('npm','view','@material-symbols/metadata','time','--json'))
    for d,v in sorted((d,v) for v,d in t.items() if v[0].isdigit() and '-' not in v)[-keep-1:]:
        f=sh('npm','pack','@material-symbols/metadata@'+v,'--silent','--pack-destination','h').split()[-1]
        m=json.load(tarfile.open('h/'+f).extractfile('package/versions.json'))
        if prev is not None:
            e={'date':d[:10],'added':sorted(set(m)-set(prev)),'changed':sorted(n for n in m if n in prev and m[n]!=prev[n]),'removed':sorted(set(prev)-set(m))}
            if e['added'] or e['changed'] or e['removed']: out.insert(0,e)
        prev=m
    return out
# 4. Names that Google no longer lists stay findable, so no Figma status gets lost
def retired(live):
    load=lambda f:json.load(open(f)) if os.path.exists(f) else {}
    old={**load(OLD),**load(OUT).get('icons',{})}
    code={l.split()[0]:int(l.split()[1],16) for l in sh('git','-C','src/g','show','HEAD:variablefont/MaterialSymbolsRounded[FILL,GRAD,opsz,wght].codepoints').splitlines()}
    out={}
    for n in sorted(set(old)-set(live)):
        g=font.getBestCmap().get(code.get(n))
        d=(current(n,g) if official(n) else current(g)) if g else official(n)
        if d or n in old: out[n]=d or old[n]
    return out
if __name__=='__main__':
    icons,font_only,missing={},[],[]
    for n in names:
        d=current(n)
        if not d: missing.append(n); continue
        if d!=official(n): font_only.append(n)
        icons[n]=d
    assert len(icons)>3900 and len(missing)<20,'too few icons, do not publish'
    out={'version':version,'updated':datetime.date.today().isoformat(),'updates':history(),'icons':icons}
    old=retired(icons)
    json.dump(old,open(OLD,'w'),separators=(',',':'))
    json.dump(out,open(OUT,"w"),separators=(',',':'))
    print('last update:',out['updates'][0]['date'],len(out['updates']),'releases;',version,len(icons),'icons,',len(old),'retired; from font:',len(font_only),'missing:',missing,os.path.getsize(OUT),'bytes')
