"""Authoring sheets only: exact 2×2 cells and review loops for Shiba #48."""
from argparse import ArgumentParser
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image, ImageDraw, ImageSequence
from render import pose, tile, INK, RUST, CREAM, SHADOW

N=32
K=Image.Resampling.NEAREST
Y=28
SUN="#e7a569"

def quick(k):
    im=pose("trot",0); d=ImageDraw.Draw(im)
    d.rectangle((5,22,28,29),fill=(0,0,0,0))
    # The near limb pair and the far pair transfer weight out of phase.
    # Higher swing + greater reach than the earlier six-frame relaxed trot.
    leads=[
      ((-3,2,2,-2),(28,26,26,28)),
      ((0,3,-2,-1),(28,27,25,28)),
      ((2,-3,-3,2),(26,28,28,26)),
      ((-1,1,1,-2),(27,28,28,25)),
    ]
    shifts, soles=leads[k]
    for i,(x,dx,y) in enumerate(zip((12,23,13,22),shifts,soles)):
        xx=x+dx
        d.polygon([(x,20),(x+2,21),(xx+2,y-1),(xx+1,y),(xx-2,y),
                   (xx-3,y-1),(xx-1,y-3)], fill=CREAM if i>1 else SHADOW, outline=INK)
        if i>1:d.point((xx,y-1),SUN)
    return im

def look(k):
    if k==0:return pose("trot",0)
    if k==1:
        # Shift attention in the head first; retain the recorded flank and
        # planted paws rather than switching the whole silhouette in one step.
        im=pose("trot",0);d=ImageDraw.Draw(im)
        d.rectangle((0,0,15,18),fill=(0,0,0,0))
        d.polygon([(6,16),(6,9),(7,6),(9,6),(12,10),(15,10),(17,7),
            (19,8),(20,11),(20,16),(18,20),(15,21),(11,21),(7,19),
            (5,18),(4,17)],fill=RUST,outline=INK)
        d.line([(8,8),(10,10),(11,12)],fill="#a66c65")
        d.line([(16,10),(18,9),(18,11)],fill="#a66c65")
        d.polygon([(8,15),(11,14),(13,14),(16,16),(16,18),(13,20),
                   (10,19),(6,18),(5,17)],fill=CREAM)
        d.rectangle((9,14,10,15),fill=INK);d.point((9,14),"#fff0d4")
        d.point((15,15),fill=INK)
        d.rectangle((6,16,7,17),fill=INK)
        return im
    f=k-2
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    def p(v,c):d.polygon(v,fill=c,outline=INK)
    p([(18,23),(20,18),(25,16),(27,14),(27,12),(25,11),(23,12),(23,14),
       (25,13),(26,14),(24,17),(21,18),(20,22)],RUST)
    d.line([(26,12),(27,13),(27,14)],CREAM)
    p([(9,19),(13,17),(17,17),(22,18),(24,20),(23,24),(20,26),(12,26),(9,23)],RUST)
    d.polygon([(9,22),(13,21),(17,22),(18,24),(16,25),(12,25),(10,24)],CREAM)
    for x in (11,19):
        p([(x,24),(x+2,24),(x+3,26),(x+2,Y),(x-2,Y),(x-3,26)],CREAM)
        d.point((x,26),SUN)
    p([(7+f,15),(7+f,8),(8+f,6),(10+f,6),(13+f,11),(17+f,11),(20+f,6),
       (22+f,6),(23+f,8),(23+f,15),(21+f,19),(18+f,21),(13+f,21),(9+f,19)],RUST)
    d.line([(8+f,8),(10+f,9),(11+f,11)],"#a66c65")
    d.line([(19+f,10),(21+f,8),(22+f,9)],"#a66c65")
    d.polygon([(11+f,16),(13+f,14),(16+f,14),(19+f,16),(20+f,18),
               (17+f,20),(14+f,20),(11+f,18)],CREAM)
    for x in (11+f,18+f):d.rectangle((x,14,x+1,15),INK);d.point((x,14),"#fff0d4")
    x=15+f*2
    d.rectangle((x-1,17,x,18),INK)
    d.point((x+1,19),SHADOW)
    return im

def tail_signal(k):
    # Tail path swings relative to a fixed hip pivot. Only rear pixels may
    # differ by phase; toes, head, eye and chest stay byte-identical.
    im=pose("trot",0);d=ImageDraw.Draw(im)
    d.rectangle((21,8,30,13),fill=(0,0,0,0))
    d.rectangle((26,14,30,17),fill=(0,0,0,0))
    profiles=[
      [(23,19),(25,17),(26,14),(25,12),(23,12),(22,11),(23,9),(25,9),(27,11),(28,14),(27,17),(26,19)],
      [(23,19),(25,17),(27,14),(27,12),(25,11),(24,11),(24,9),(26,8),(28,10),(29,13),(28,16),(27,19)],
      [(23,19),(25,17),(28,15),(29,13),(28,12),(26,13),(25,11),(26,10),(28,10),(30,12),(30,15),(27,18)],
      [(23,19),(25,18),(27,16),(28,14),(26,13),(25,14),(24,12),(25,10),(27,10),(29,12),(29,15),(27,18)],
    ]
    d.polygon(profiles[k],fill=RUST,outline=INK)
    glint=[[(26,11),(27,13)],[(27,10),(28,12)],[(28,11),(29,13)],[(27,11),(28,13)]][k]
    d.line(glint,fill=CREAM)
    return im

def tuck_land(k):
    # Four contact poses: forepaw absorbs the step, belly compresses,
    # hind paw loads next, then chest recovers. Tail stays recognizably curled.
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    z=(3,4,2,1)[k]
    def p(q,c):d.polygon(q,fill=c,outline=INK)
    p([(22,19+z//2),(25,17),(27,15),(26,12),(24,11),(22,12),
       (22,14),(24,14),(25,13),(26,14),(25,16),(23,17)],RUST)
    d.line([(25,12),(26,13),(26,14)],CREAM)
    for i,x in enumerate((11,19,13,23)):
        dx=[(-2,1,0,1),(-1,0,-2,1),(0,0,-1,2),(0,-1,0,1)][k][i]
        p([(x,23),(x+2,23),(x+dx+2,27),(x+dx+1,28),(x+dx-2,28),(x+dx-3,27)],
          CREAM if i>1 else SHADOW)
    p([(9,18+z//2),(14,15+z),(21,15+z),(25,17+z//2),(26,21),
       (24,24),(20,25),(14,25),(10,23)],RUST)
    d.polygon([(12,22),(16,24),(20,24),(24,22),(22,24),(20,25),(15,25),(12,24)],CREAM)
    d.line([(16,16+z),(19,16+z),(22,17+z)],SUN)
    p([(5,13+z),(5,8+z),(6,6+z),(9,10+z),(11,10+z),(13,7+z),
       (14,8+z),(14,12+z),(15,15+z),(13,18+z),(10,20+z),(6,18+z),
       (3,17+z),(2,16+z),(4,15+z)],RUST)
    d.line([(6,8+z),(7,10+z)],"#a66c65")
    d.polygon([(6,14+z),(8,13+z),(9,15+z),(12,16+z),(11,18+z),
               (9,18+z),(5,17+z),(4,16+z)],CREAM)
    d.point((3,16+z),INK)
    if k==1:d.line([(7,13+z),(8,14+z),(9,14+z)],INK)
    else:d.rectangle((7,12+z,9,14+z),INK);d.point((7,12+z),"#fff0d4")
    return im

def gather(k):
    if k==0:return pose("trot",0)
    if k==3:return pose("curl-rest",2)
    im=tuck_land(3-k)
    d=ImageDraw.Draw(im)
    # Distinct mid-transition: sit back, then curl muzzle toward the wrist.
    if k==2:
        d.rectangle((10,24,17,28),fill=(0,0,0,0))
        d.polygon([(11,22),(14,23),(16,26),(15,28),(10,28),(9,27)],fill=CREAM,outline=INK)
        d.line([(8,16),(9,16)],fill=INK)
    return im

SHEETS={
    "01-fast-trot":(quick,[140]*4,True),
    "02-look-back":(look,[220,180,180,220],False),
    "03-curl-settle":(gather,[180,180,180,420],False),
    "04-tail-signal":(tail_signal,[140]*4,True),
    "05-soft-landing":(tuck_land,[140,140,140,280],False),
}

def connected(f):
    points={(x,y) for x in range(32) for y in range(32) if f.getpixel((x,y))[3]}
    todo=[points.pop()]
    while todo:
        x,y=todo.pop()
        for a in (-1,0,1):
            for z in (-1,0,1):
                p=(x+a,y+z)
                if p in points:points.remove(p);todo.append(p)
    return not points

def changed(a,b):
    x,y=a.tobytes(),b.tobytes()
    return sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4))

def build(out):
    out.mkdir(parents=True,exist_ok=True)
    overview=Image.new("RGB",(512,128*len(SHEETS)),"#293343")
    for j,(name,(f,holds,cycles)) in enumerate(SHEETS.items()):
        frames=[f(i) for i in range(4)]
        assert len({x.tobytes() for x in frames})==4
        for art in frames:
            l,t,r,b=art.getbbox()
            assert 0<l<r<32 and 0<t<b<32 and b==Y+1,(name,l,t,r,b)
            assert set(art.getchannel("A").tobytes())=={0,255}
            assert connected(art),(name,"detached component")
        jumps=[changed(a,b) for a,b in zip(frames,frames[1:]+frames[:1])]
        if cycles:assert jumps[-1]<=max(jumps[:-1])+8,(name,jumps)
        if name=="04-tail-signal":
            locked=frames[0].crop((0,0,21,32)).tobytes()
            assert all(a.crop((0,0,21,32)).tobytes()==locked for a in frames)
        for s in (1,4):
            n=32*s
            strip=Image.new("RGBA",(2*n,2*n))
            for i,art in enumerate(frames):strip.paste(art.resize((n,n),K),((i%2)*n,(i//2)*n))
            path=out/f"{name}-{s}x-2by2.png"
            strip.save(path)
            with Image.open(path) as img:
                for i,f0 in enumerate(frames):
                    x=(i%2)*n;y=(i//2)*n
                    assert img.crop((x,y,x+n,y+n)).resize((32,32),K).tobytes()==f0.tobytes()
        for i,art in enumerate(frames):overview.paste(tile(art,4),(i*128,j*128))
        # Staged sheets have no logical continuous engine cycle; show the
        # four actual poses and reverse intermediates in a labelled review loop.
        order=[0,1,2,3] if cycles else [0,1,2,3,2,1]
        timed=[holds[i] for i in order]
        for s in (1,2,4):
            panel=[tile(frames[i],s) for i in order]
            path=out/f"{name}-{32*s}px.gif"
            panel[0].save(path,save_all=True,append_images=panel[1:],duration=timed,
                          optimize=False,disposal=2,loop=0)
            with Image.open(path) as dec:
                assert (dec.n_frames,dec.info.get("loop"))==(len(order),0)
                for k,a in enumerate(ImageSequence.Iterator(dec)):
                    assert a.info["duration"]==timed[k]
                    assert a.convert("RGB").tobytes()==panel[k].tobytes()
        print(name,"cyclic" if cycles else "staged ping-pong",timed,"adjacent and raw wrap",jumps)
    overview.save(out/"contact-sheet.png")

def verify(checked):
    """Build into an empty folder, compare actual pixels/geometry/timing."""
    with TemporaryDirectory() as folder:
        clean=Path(folder)
        build(clean)
        expected={p.name for p in clean.iterdir()}
        seen={p.name for p in checked.iterdir() if p.is_file() and p.suffix in (".png",".gif")}
        if seen!=expected:
            raise AssertionError(f"Missing or extra check-in assets: {seen^expected}")
        for name in sorted(expected):
            with Image.open(clean/name) as fresh,Image.open(checked/name) as saved:
                assert (fresh.format,fresh.size,fresh.n_frames)==(saved.format,saved.size,saved.n_frames),name
                assert fresh.info.get("loop")==saved.info.get("loop"),name
                for i in range(fresh.n_frames):
                    fresh.seek(i);saved.seek(i)
                    assert fresh.info.get("duration")==saved.info.get("duration"),(name,i)
                    assert fresh.convert("RGBA").tobytes()==saved.convert("RGBA").tobytes(),(name,i)
    print(f"PASS: clean regeneration matches {len(expected)} checked-in RGBA/timing assets")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--verify",action="store_true")
    args=p.parse_args()
    if args.verify: verify(args.out)
    else: build(args.out)

