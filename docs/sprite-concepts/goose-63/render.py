from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageSequence
import sys
N=32
ROOT=Path(__file__).resolve().parent
K=Image.Resampling.NEAREST
C=("#293343","#39485b")
def tile(f,s):
    p=Image.new("RGB",(N*s,N*s),C[0]); d=ImageDraw.Draw(p)
    for y in range(8):
        for x in range(8):
            if (x+y)%2: d.rectangle((4*x*s,4*y*s,4*(x+1)*s-1,4*(y+1)*s-1),C[1])
    a=f.resize(p.size,K); p.paste(a,(0,0),a.getchannel("A")); return p
def render(out):
    m=pose(*MASTER); m.save(out/"master-32.png"); m.resize((128,128),K).save(out/"master-128.png")
    g=Image.new("RGB",(128*max(map(len,CLIPS.values())),128*len(CLIPS)),C[0])
    for j,(name,durations) in enumerate(CLIPS.items()):
        frames=[pose(name,k) for k in range(len(durations))]
        strip=Image.new("RGBA",(32*len(frames),32))
        for k,f in enumerate(frames): strip.paste(f,(32*k,0)); g.paste(tile(f,4),(128*k,128*j))
        strip.save(out/(name+"-strip.png"))
        for s in (1,2,4):
            f=[tile(fr,s) for fr in frames]
            f[0].save(out/f"{name}-{N*s}px.gif",save_all=True,append_images=f[1:],duration=durations,loop=0,disposal=2,optimize=False)
    g.save(out/"contact-sheet.png")
def verify():
    for name,durations in CLIPS.items():
        a=[pose(name,k) for k in range(len(durations))]
        blobs=[f.tobytes() for f in a]
        assert len(set(blobs))==len(a),(name,"duplicate pose")
        diff=[sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4)) for x,y in zip(blobs,blobs[1:]+blobs[:1])]
        assert diff[-1]<=max(diff[:-1])+8,(name,"wrap jump",diff)
        for f in a:
            l,t,r,b=f.getbbox()
            assert 0<l<r<N and 0<t<b<N and set(f.getchannel("A").tobytes())=={0,255}
            if name in GROUND: assert b==GROUND[name],(name,"ground",b)
        for s in (1,2,4):
            with Image.open(ROOT/f"{name}-{N*s}px.gif") as g:
                assert (g.n_frames,g.info["loop"])==(len(a),0)
                for k,fr in enumerate(ImageSequence.Iterator(g)):
                    assert fr.info["duration"]==durations[k]
                    assert fr.convert("RGB").tobytes()==tile(a[k],s).tobytes()
        print(name, "PASS",len(a),"poses, 3 decoded GIFs; adjacent + seam pixel changes:",diff)
    with TemporaryDirectory() as p:
        t=Path(p); render(t)
        for f in t.iterdir():
            with Image.open(f) as a,Image.open(ROOT/f.name) as b:
                assert (a.size,a.n_frames)==(b.size,b.n_frames)
                for k in range(a.n_frames):
                    a.seek(k); b.seek(k)
                    assert a.convert("RGBA").tobytes()==b.convert("RGBA").tobytes()
    print("PASS pixel-exact regeneration of every asset")

CLIPS={"waddle":[140]*6,"honk":[140]*4,"tucked-rest":[420,280,560,280]}
GROUND={name:29 for name in CLIPS}
MASTER=("waddle",0)
INK="#34404a"
WARM="#fff1cd"
SHADE="#bac8c2"
DARK="#839da2"
ORANGE="#ef9354"
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p)
    rest=name=="tucked-rest"; honk=name=="honk"
    def poly(x,c):d.polygon(x,c,outline=INK)
    def feet(x,y,c):
        poly([(x,y-2),(x+3,y-3),(x+4,y-2),(x+3,y),(x-1,y)],c)
        d.point((x,y-1),"#ffc677")
    walk=[(-3,2),(0,1),(2,0),(3,-2),(0,0),(-2,1)][k] if not (rest or honk) else (0,0)
    feet(18+walk[0],28-int(not rest and not honk and k in (1,2,4)),"#b96d4e")
    head=((1,2),(0,3),(-2,3),(-1,2))[k] if rest else ((0,0),(-1,-1),(-2,-2),(-1,0))[k] if honk else ((0,0),(0,-1),(1,0),(0,0),(-1,-1),(-1,0))[k]
    hx,hy=head
    poly([(12,19),(17,17),(21,17),(24,18),(28,16),(27,21),
        (25,24),(21,26),(16,26),(11,23)],WARM)
    d.polygon([(15,24),(20,24),(24,23),(25,24),(21,25),(17,25)],DARK)
    d.polygon([(15,20),(20,19),(23,20),(22,22),(17,23),(15,22)],SHADE)
    d.line([(17,21),(21,20)],"#f7eaca")
    if not rest:
        poly([(13,24),(10,22),(10,18),(11,14),(10+hx,12+hy),(7+hx,12+hy),
            (5+hx,11+hy),(5+hx,8+hy),(7+hx,6+hy),(10+hx,6+hy),(12+hx,8+hy),
            (14,13),(14,17),(13,20),(15,21)],WARM)
        d.line([(12,19),(13,15),(12,13)],SHADE)
    else:
        poly([(13,23),(10+hx,21),(9+hx,16+hy),(10+hx,14+hy),
            (14+hx,14+hy),(17+hx,16+hy),(15+hx,19+hy),(14,21),(16,22)],WARM)
    beak_y=(10+hy) if not rest else (17+hy)
    bx=(5+hx) if not rest else (10+hx)
    poly([(bx,beak_y-2),(bx-3,beak_y-1),(bx-4,beak_y),(bx,beak_y+1)],ORANGE)
    if honk and k in (1,2):
        d.line([(bx,beak_y),(bx-2,beak_y+2+(k-1)),(bx-3,beak_y+2+(k-1))],"#9b513f",2)
    x=(8+hx) if not rest else (12+hx);y=(8+hy) if not rest else (16+hy)
    if rest and k!=0:d.line([(x,y),(x+1,y+1),(x+2,y)],INK)
    else:d.rectangle((x,y,x+1,y+1),INK);d.point((x,y),"#fff8e4")
    feet(13+walk[1],28-int(not rest and not honk and k in (0,3,5)),ORANGE)
    frame=Image.new("RGBA",(32,32));frame.paste(p,(2,0));return frame

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

