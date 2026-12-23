"""Build a review-only 128 px Corgi eSheep pack from #125 coordinate art."""
from argparse import ArgumentParser
from pathlib import Path
from xml.etree import ElementTree as ET
import base64
import io
from PIL import Image, ImageDraw, ImageSequence
from render import pose, tile

K=Image.Resampling.NEAREST
INK="#40313b"
GOLD="#d89159"
CREAM="#f5e7c8"
SHADOW="#9b5a43"
BROW="#efb276"
GROUND=112

def turn(k):
    if not k:return pose("trot",0)
    f=k-2
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    def p(q,c):d.polygon(q,fill=c,outline=INK)
    for x in (11,19):
        p([(x,24),(x+2,24),(x+3,26),(x+2,27),(x-2,27),(x-3,26)],CREAM)
        d.point((x,26),GOLD)
    p([(10,19),(14,17),(19,17),(23,19),(23,24),(19,26),(12,25),(9,23)],GOLD)
    d.polygon([(11,22),(14,21),(20,21),(22,23),(19,25),(14,25),(11,24)],CREAM)
    p([(7+f,16),(7+f,10),(8+f,7),(10+f,7),(13+f,11),
       (17+f,11),(20+f,7),(22+f,7),(23+f,10),(23+f,16),
       (21+f,20),(17+f,22),(12+f,21),(9+f,19)],GOLD)
    d.line([(8+f,9),(10+f,10),(11+f,12)],"#ad6a62")
    d.line([(20+f,10),(21+f,9),(22+f,10)],"#ad6a62")
    d.polygon([(13+f,13),(16+f,13),(18+f,15),(20+f,18),
               (18+f,20),(15+f,21),(12+f,20),(10+f,18)],CREAM)
    for x in (11+f,18+f):
        d.rectangle((x,15,x+1,16),INK);d.point((x,15),"#fff2cd")
    x=15+f*2
    d.rectangle((x-1,17,x,18),INK)
    d.line([(x,19),(x+1,20)],SHADOW)
    return im

def side(kind,k):
    idle=kind=="alert";air=kind=="fall"
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    y=[0,-1,0,1][k] if idle else [0,1,2][k] if air else [4,2,0][k]
    tail=[0,1,2,1][k] if idle else [1,2,1][k]
    floor=([22,24,25][k] if air else 27)
    def p(q,c):d.polygon(q,fill=c,outline=INK)
    for i,x in enumerate((12,22,10,24)):
        f=floor-((i+k)%2 if air else 0)
        dx=(k-1 if i%2==0 else 1-k) if air else 0
        p([(x, f-4),(x+2,f-4),(x+1+dx,f-2),(x+2+dx,f-1),(x+1+dx,f),
           (x-2+dx,f),(x-3+dx,f-1)],CREAM if i>=2 else SHADOW)
    p([(10,floor-6),(15,floor-10),(21,floor-11),(25,floor-10),
       (27,floor-9-tail),(29,floor-8-tail),(29,floor-7),(27,floor-5),
       (24,floor-4),(17,floor-3),(12,floor-4),(9,floor-5)],GOLD)
    d.polygon([(13,floor-5),(16,floor-6),(25,floor-6),(24,floor-5),
       (21,floor-4),(17,floor-4)],CREAM)
    d.line([(17,floor-9),(20,floor-10),(23,floor-9)],BROW)
    p([(5,16+y),(5,10+y),(6,7+y),(8,8+y),(11,12+y),(13,8+y),
       (14,9+y),(15,12+y),(14,16+y),(15,19+y),(13,21+y),
       (9,22+y),(6,20+y),(3,20+y),(2,18+y),(3,17+y)],GOLD)
    d.line([(6,9+y),(7,10+y),(8,12+y)],"#ac645a")
    d.line([(13,10+y),(13,12+y)],"#ad6453")
    d.polygon([(6,16+y),(8,15+y),(9,17+y),(12,19+y),(13,20+y),(10,21+y),
               (7,20+y),(4,19+y),(3,18+y)],CREAM)
    d.point((3,18+y),INK)
    if idle and k==2:d.line([(7,15+y),(8,16+y),(9,15+y)],INK)
    else:d.rectangle((7,14+y,9,16+y),INK);d.point((7,14+y),"#fff3d1")
    return im

def loaf(k):
    f=pose("loaf",k)
    if k in (1,2):
        # Move only the two disconnected rump highlight pixels down onto
        # the retained warm silhouette. Do not alter the base concept art.
        for p in ((26,18),(27,19)):f.putpixel(p,(0,0,0,0))
        for p in ((26,22),(27,23)):f.putpixel(p,(245,231,200,255))
    return f

def connected(f):
    points={(x,y) for x in range(32) for y in range(32) if f.getpixel((x,y))[3]}
    queue=[points.pop()]
    while queue:
        x,y=queue.pop()
        for a in (-1,0,1):
            for b in (-1,0,1):
                p=(x+a,y+b)
                if p in points:points.remove(p);queue.append(p)
    return not points

CLIPS={
    "trot":[pose("trot",k) for k in range(6)],
    "loaf":[loaf(k) for k in range(4)],
    "alert":[side("alert",k) for k in range(4)],
    "turn":[turn(k) for k in range(4)],
    "fall":[side("fall",k) for k in range(3)],
    "land":[side("land",k) for k in range(3)],
}
STATES={
    "1":("trot",140,-2,0,"1","7","5"),
    "13":("loaf",320,0,0,"1",None,"5"),
    "12":("loaf",280,0,0,"1",None,"5"),
    "2":("alert",280,0,0,"1",None,"5"),
    "7":("turn",140,0,0,"1",None,"5"),
    "4":("fall",150,0,0,"4",None,None),
    "5":("fall",100,0,5,"5","9",None),
    "9":("land",100,0,0,"1",None,None),
    "10":("land",160,0,0,"1",None,None),
}
def sub(parent,tag,value):
    child=ET.SubElement(parent,tag); child.text=str(value); return child

def build(out):
    index={}; frames=[]
    for name,seq in CLIPS.items():
        assert len({f.tobytes() for f in seq})==len(seq),name
        index[name]=range(len(frames),len(frames)+len(seq))
        for f in seq:
            l,t,right,b=f.getbbox()
            assert 0<l<right<32 and 0<t<b<32,(name,(l,t,right,b))
            assert set(f.getchannel("A").tobytes())=={0,255}
            assert connected(f),(name,"detached alpha")
            assert b*4==GROUND if name!="fall" else b*4<GROUND,(name,b)
        frames.extend(seq)
    assert len(frames)==24
    atlas=Image.new("RGBA",(6*128,4*128))
    for i,f in enumerate(frames):
        atlas.paste(f.resize((128,128),K),(128*(i%6),128*(i//6)))
    b=io.BytesIO();atlas.save(b,format="PNG")
    data=b.getvalue()
    x=ET.Element("AnimationXML");head=ET.SubElement(x,"Header")
    sub(head,"Title","Toffee Socks (review)");sub(head,"Author","SM concept / AI-assisted coordinate art")
    img=ET.SubElement(x,"Image")
    for key,v in (("TilesX",6),("TilesY",4),("GroundY",GROUND),("Png",base64.b64encode(data).decode("ascii"))):sub(img,key,v)
    spawn=ET.SubElement(ET.SubElement(x,"Spawns"),"Spawn",id="1",probability="100")
    sub(spawn,"X","screenW/2");sub(spawn,"Y","areaH-112");sub(spawn,"Next","1")
    for name,(clip,ms,dx,dy,next_state,border,gravity) in STATES.items():
        a=ET.SubElement(x,"Animation",id=name);sub(a,"Name",clip)
        for anchor in ("Start","End"):
            p=ET.SubElement(a,anchor)
            for key,v in (("X",dx),("Y",dy),("Interval",ms)):sub(p,key,v)
        seq=ET.SubElement(a,"Sequence")
        for i in index[clip]:sub(seq,"Frame",i)
        if name=="7":sub(seq,"Action","flip")
        sub(seq,"Next",next_state)
        for event,child in (("Border",border),("Gravity",gravity)):
            if child:sub(ET.SubElement(a,event),"Next",child)
    ET.indent(x);out.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(x).write(out/"deskpet.xml",encoding="utf-8",xml_declaration=True)
    (out/"review-atlas.png").write_bytes(data)
    atlas.crop((0,0,128,128)).save(out/"icon.png")
    contact=Image.new("RGB",(768,128*len(CLIPS)),"#293343")
    for y,(clip,seq) in enumerate(CLIPS.items()):
        ms=next(a[1] for a in STATES.values() if a[0]==clip)
        for i,f in enumerate(seq):contact.paste(tile(f,4),(128*i,128*y))
        for s in (1,2,4):
            panels=[tile(f,s) for f in seq]
            path=out/f"{clip}-{32*s}px.gif"
            panels[0].save(path,save_all=True,append_images=panels[1:],duration=ms,loop=0,disposal=2,optimize=False)
            with Image.open(path) as g:
                assert g.n_frames==len(seq) and g.info["loop"]==0
                for i,f in enumerate(ImageSequence.Iterator(g)):
                    assert f.info["duration"]==ms
                    assert f.convert("RGB").tobytes()==panels[i].tobytes()
    contact.save(out/"contact-sheet.png")
    print("PASS: 24 RGBA tiles, 9 eSheep states, 18 exact decoded GIFs, and locked grounded-vs-falling contacts")

if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)

