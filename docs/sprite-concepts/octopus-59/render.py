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

CLIPS={"pulse-drift":[140]*8,"settled-pulse":[280,280,420,280]}
GROUND={}
MASTER=("pulse-drift",0)
INK="#422b48"
ARM="#ac5c78"
GLOW="#ffe3ba"
SUCKER="#e4a9ad"
# Arms are individual continuous paths, layered back to front. Curl amplitude
# is phased by arm and declines toward the buried root, so the mantle stays stable.
ARMS=[
[(11,16),(8,17),(6,20),(5,22),(3,23),(2,21)],
[(12,17),(10,20),(9,24),(7,26),(5,25),(5,23)],
[(13,18),(12,22),(11,25),(10,28),(8,28),(7,26)],
[(15,18),(14,22),(14,26),(14,29),(12,29),(11,27)],
[(17,18),(18,22),(18,25),(20,28),(21,27),(20,25)],
[(19,18),(20,20),(22,22),(23,25),(25,25),(25,23)],
[(20,17),(23,18),(25,20),(26,23),(28,22),(27,20)],
[(20,16),(24,16),(27,17),(28,19),(29,18),(29,16)],
]
WAVE=(0,1,2,1,0,-1,-2,-1)
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p)
    rest=name=="settled-pulse"
    for i,pts in enumerate(ARMS):
        v=WAVE[(k+2*i)%8] if not rest else (0,1,0,-1)[(k+i)%4]
        route=[(min(28,max(3,x)),min(29,y+int(v*j/5)-(2 if rest and j>=3 else 0))) for j,(x,y) in enumerate(pts)]
        c=ARM if i in (1,2,4,5,7) else "#795475"
        d.line(route,INK,4,joint="curve"); d.line(route,c,2,joint="curve")
        if i in (1,2,4,5):
            d.point(route[2],SUCKER);d.point(route[4],SUCKER)
    h=(0,0,1,1,0,-1,-1,0)[k] if not rest else (0,1,1,0)[k]
    d.polygon([(7,16),(7,11),(9,8+h),(12,6+h),(16,5+h),(20,6+h),
        (23,9+h),(24,13),(22,17),(19,20),(14,21),(10,19)],"#cd7488",outline=INK)
    d.polygon([(8,11),(11,8+h),(15,7+h),(18,7+h),(19,9+h),(15,9+h),
        (13,10+h),(11,13),(9,14)],"#e99898")
    d.line([(19,19),(22,16),(23,13)],ARM)
    for x,y in [(13,8+h),(15,8+h),(17,8+h),(19,11),(21,12)]:d.point((x,y),GLOW if x<18 else SUCKER)
    if rest and k in (1,2): d.line([(10,13),(11,14),(12,14)],INK)
    else:
        d.rectangle((10,12,12,14),INK);d.point((10,12),GLOW)
    d.point((12,16),"#a74965")
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

