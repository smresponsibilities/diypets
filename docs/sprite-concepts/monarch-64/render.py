#!/usr/bin/env python3
"""Independently authored Monarch study for DIYPets #64; review, not a pack."""
import argparse
from collections import deque
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

GRID, TILE = 32, 128
NN=Image.Resampling.NEAREST
INK="#261d2d"
DEEP="#55304a"
RUST="#983747"
AMBER="#e67635"
SUN="#f4a53c"
HONEY="#ffc766"
PALE="#ffe7ae"
BROWN="#8e4a47"
BODY="#54394b"
GLOW="#c99470"


def butterfly(clip="flutter", phase=0):
    """Rigid thorax anchor, distinct wing projection and contact offsets."""
    pix=Image.new("RGBA",(GRID,GRID))
    draw=ImageDraw.Draw(pix)
    hx=13
    if clip=="flutter":
        dy=(0,-1,1,0)[phase]
        spread=((1.0,1.0,0.0),(0.56,1.04,-0.18),(0.98,-0.68,0.05),(0.72,0.68,-0.03))[phase]
    else:
        dy=(0,2,5,5)[phase]
        spread=((1.0,1.0,0.0),(0.82,1.05,-0.10),(0.65,0.91,-0.24),(0.46,0.98,-0.39))[phase]
    hy=16+dy
    sx,sy,skew=spread

    def wing(pts, far=False):
        if far:
            return [(hx+round(x*sx*.69-1),hy+round(y*sy*.81+x*skew-1)) for x,y in pts]
        return [(hx+round(x*sx),hy+round(y*sy+x*skew)) for x,y in pts]

    def panel(c,pts,far=False):
        draw.polygon(wing(pts,far),fill=c)

    if clip=="land" and phase>=1:
        # Contact legs uncurl; touchdown and settle have the exact same tips.
        draw.line([(11,17+dy),(10,20+dy),(9,21+dy)],fill=INK)
        draw.line([(13,18+dy),(13,20+dy),(12,21+dy)],fill=INK)
        draw.line([(15,19+dy),(16,20+dy),(16,21+dy)],fill=INK)
        if phase>=2:
            draw.point((9,21+dy),fill=GLOW)
            draw.point((12,21+dy),fill=GLOW)
            draw.point((16,21+dy),fill=GLOW)
    else:
        draw.line([(12,18+dy),(11,20+dy),(11,21+dy)],fill=INK)
        draw.line([(14,18+dy),(13,20+dy),(14,20+dy)],fill=INK)

    # Forewing undersides sit visibly behind the top wing near its left/back edge.
    panel(INK,[(-2,0),(-4,-3),(-5,-7),(-4,-10),(-1,-11),(2,-10),
               (7,-8),(10,-6),(9,-3),(7,-1),(3,2)],True)
    panel(DEEP,[(-2,0),(-3,-3),(-4,-7),(-3,-9),(-1,-10),(2,-9),
                (7,-7),(9,-6),(8,-4),(6,-2),(3,0)],True)
    panel(RUST,[(-2,-7),(-1,-9),(2,-8),(6,-6),(6,-5),(4,-4),(1,-5)],True)
    panel(BROWN,[(-2,-5),(0,-5),(4,-3),(2,-1),(0,-1)],True)
    draw.point(wing([(-3,-8)],True)[0],fill=PALE)

    # Hindwing: distinct softer lobe with a rich orange panel and narrow scallops.
    panel(INK,[(0,-1),(3,-2),(8,-2),(11,0),(13,2),(13,4),(11,6),
               (9,7),(7,7),(6,6),(4,6),(2,4),(1,2)])
    panel(RUST,[(2,0),(5,-1),(7,-1),(10,0),(11,2),(11,4),(9,5),
                 (7,6),(5,5),(3,4)])
    panel(AMBER,[(4,0),(7,0),(8,1),(9,3),(8,4),(7,5),(5,4),(4,2)])
    panel(SUN,[(5,0),(6,0),(8,2),(8,3),(7,4),(6,3)])
    draw.line(wing([(3,1),(6,2),(10,4)]),fill=INK)
    for point in ((11,4),(9,6),(6,5)):
        draw.point(wing([point])[0],fill=PALE)

    # Upper wing: long angular forewing with two warm windows and black vein forks.
    panel(INK,[(0,1),(1,-3),(1,-6),(3,-10),(5,-12),(9,-12),(14,-10),
               (16,-8),(15,-6),(15,-5),(13,-4),(13,-3),(11,-2),(11,-1),
               (7,1),(4,2),(1,2)])
    panel(RUST,[(2,0),(2,-5),(4,-9),(6,-11),(9,-11),(13,-10),(14,-8),
               (14,-7),(11,-5),(11,-3),(9,-2),(6,0),(3,1)])
    panel(AMBER,[(3,-2),(3,-5),(5,-9),(7,-10),(9,-10),(11,-9),(12,-8),
                 (9,-6),(8,-4),(7,-3),(5,-1)])
    panel(SUN,[(4,-3),(4,-6),(6,-8),(8,-9),(10,-8),(8,-7),(7,-6),
               (6,-3),(5,-2)])
    panel(AMBER,[(5,0),(6,-2),(9,-4),(12,-5),(11,-3),(9,-2),(7,-1)])
    panel(HONEY,[(5,-5),(6,-7),(8,-8),(8,-7),(6,-5),(6,-4)])
    for branch in ([(2,0),(5,-3),(6,-6),(8,-10)],[(5,-3),(8,-4),(12,-7)],
                   [(5,-2),(8,-1),(11,-2)]):
        draw.line(wing(branch),fill=INK)
    # Guard spot placement: compressed projections can put a nominal spot outside
    # its polygon. Paint only into the existing wing footprint.
    for point in ((6,-11),(9,-11),(12,-10),(14,-9),(14,-7),(12,-5),(11,-3),(8,0)):
        x,y=wing([point])[0]
        if pix.getpixel((x,y))[3]:
            draw.point((x,y),fill=PALE)

    # Dark abdomen, thorax and club antennae; body does not scale with wings.
    poly=lambda c,p:draw.polygon([(x,y+dy) for x,y in p],fill=c)
    poly(INK,[(7,15),(9,14),(11,15),(13,15),(14,16),(17,16),(20,17),
              (21,18),(20,19),(18,20),(15,20),(13,19),(10,19),(8,18),(7,17)])
    poly(BODY,[(8,16),(10,15),(12,16),(15,17),(18,17),(20,18),(18,19),
               (15,19),(12,18),(10,18),(8,17)])
    poly(DEEP,[(15,17),(16,17),(16,18),(15,18)])
    draw.point((18,18+dy),fill=GLOW)
    draw.point((10,16+dy),fill=GLOW)
    draw.point((8,16+dy),fill=PALE)
    draw.line([(8,15+dy),(7,14+dy),(6,12+dy),(5,12+dy)],fill=INK)
    draw.line([(9,15+dy),(9,13+dy),(8,12+dy),(8,11+dy)],fill=INK)
    draw.point((5,12+dy),fill=BODY)
    draw.point((8,11+dy),fill=BODY)
    return pix


def color_change(a,b,box):
    x=a.crop(box).tobytes()
    y=b.crop(box).tobytes()
    return sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4))


def wing_stats(frame):
    assert frame.size == (GRID, GRID), frame.size
    lit = frame.getchannel("A")
    bbox=lit.getbbox()
    assert bbox and bbox[0]>=3 and bbox[1]>=1 and bbox[2]<=31 and bbox[3]<=30,bbox
    assert set(lit.tobytes())=={0,255}
    visited=set()
    visible={(x,y) for x in range(GRID) for y in range(GRID) if lit.getpixel((x,y))}
    first=next(iter(visible))
    todo=deque([first])
    while todo:
        x,y=todo.popleft()
        if (x,y) in visited:
            continue
        visited.add((x,y))
        # A 1px vein or antenna may intentionally use a diagonal connection.
        for i in (-1,0,1):
            for j in (-1,0,1):
                q=(x+i,y+j)
                if q in visible and q not in visited:
                    todo.append(q)
    assert visible==visited,"detached silhouette dots"
    host=frame.resize((TILE,TILE),NN)
    assert host.resize((GRID,GRID),NN).tobytes()==frame.tobytes()
    return bbox


def validate(clip, frames):
    bounds=[]; wing_delta=[]; eye_y=[]; spots=[]
    for i,frame in enumerate(frames):
        bounds.append(wing_stats(frame))
        amber=tuple(bytes.fromhex(PALE[1:]))+(255,)
        eye=[y for y in range(GRID) if frame.getpixel((8,y))==amber]
        assert len(eye)==1,eye
        eye_y.append(eye[0])
        wing_delta.append(color_change(frame,frames[(i+1)%4],(13,1,31,29)))
        spots.append(sum(frame.getpixel((x,y))==amber for x in range(14,31) for y in range(1,27)))
    assert all(n>=24 for n in wing_delta), "no actual wing movement on some transition"
    assert all(n>=4 for n in spots), spots
    if clip=="flutter":
        assert max(eye_y)-min(eye_y)<=2,"flutter anchor drift"
        assert min(x[1] for x in bounds)<=5 and bounds[2][1]>=8
    else:
        assert eye_y[2]-eye_y[0]>=4 and eye_y[3]==eye_y[2],"no settled landing"
        for frame in frames[2:]:
            assert frame.getchannel("A").getbbox()[3]==27,"landing toe line moved"
        assert color_change(frames[2],frames[3],(8,25,17,27))==0,"ground toes moved"
        assert bounds[3][2] < bounds[1][2],"no folded wing landing silhouette"
    return {"bounds_source_px":bounds,"left_eye_anchor_y":eye_y,
            "wing_changed_source_pixels_per_transition_including_wrap":wing_delta,
            "wing_spot_counts":spots}


def matte(frame,target):
    pic=Image.new("RGBA",(target,target),"#292735")
    draw=ImageDraw.Draw(pic)
    step=target//8
    for y in range(0,target,step):
        for x in range(0,target,step):
            if (x//step+y//step)%2:
                draw.rectangle((x,y,x+step-1,y+step-1),fill="#3c394a")
    pic.alpha_composite(frame.resize((target,target),NN))
    return pic.convert("RGB")


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    butterfly().save(out/"master-32.png")
    butterfly().resize((TILE,TILE),NN).save(out/"master-128.png")
    titles={"flutter":["open","lift","press down","recover"],
            "land":["approach","brake","touch","wings fold"]}
    report={"source_px":GRID,"host_tile_px":TILE,"alpha":[0,255],"diagonal_antenna_connections_allowed":True,"clips":{}}
    contact=Image.new("RGB",(512,296),"#24232f")
    for row,(name,labels) in enumerate(titles.items()):
        frames=[butterfly(name,i) for i in range(4)]
        result=validate(name,frames)
        atlas=Image.new("RGBA",(TILE*2,TILE*2))
        for i,frame in enumerate(frames):
            atlas.paste(frame.resize((TILE,TILE),NN),(i%2*TILE,i//2*TILE))
            x,y=i*128,row*148
            ImageDraw.Draw(contact).text((x+5,y+5),f"{name} / {labels[i]}",fill=PALE)
            contact.paste(matte(frame,128),(x,y+20))
        atlas.save(out/f"{name}-sheet-128.png")
        for size in (32,64,128,256):
            views=[matte(f,size) for f in frames]
            dst=out/f"{name}-{size}px.gif"
            views[0].save(dst,save_all=True,append_images=views[1:],duration=140,loop=0,disposal=2)
            with Image.open(dst) as gif:
                assert gif.n_frames==4 and gif.info["loop"]==0
                for i,fr in enumerate(ImageSequence.Iterator(gif)):
                    assert fr.info["duration"]==140
                    assert fr.convert("RGB").tobytes()==views[i].tobytes()
        report["clips"][name]={**result,"frame_ms":140,"gif_sizes_px":[32,64,128,256]}
    contact.save(out/"contact-sheet.png")
    (out/"validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out)
