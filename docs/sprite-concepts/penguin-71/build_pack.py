"""Build a deliberately non-shipping 128px Penguin eSheep review pack."""
from pathlib import Path
import base64
import io
import json
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw, ImageSequence
from render import pose, tile

ROOT=Path(__file__).resolve().parent
NATIVE=32
PIXELS=128
CONTACT=112
INK="#1f2a3b"
COAT="#3e5265"
RIM="#617b83"
BELLY="#f3e4bb"
SHADE="#b6c4b0"
FOOT="#d17749"
SUN="#f9b765"

def frontal(turn):
    """A hand-drawn left quarter, square front, and right quarter."""
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    h=turn
    def p(x,c):d.polygon(x,c,outline=INK)
    p([(10,10),(12+h,7),(17+h,6),(21,8),(22,12),(23,15),(25,21),
       (23,24),(20,26),(13,26),(8,24),(7,20),(9,15)],COAT)
    d.line([(11,10),(13+h,8),(17+h,7),(20,8)],RIM)
    p([(10,14),(8,18),(7,22),(10,22),(12,19),(13,16)],"#33465d")
    p([(20,15),(22,17),(24,21),(24,23),(21,22),(19,18)],"#33465d")
    d.polygon([(10,13),(12,11),(17,11),(20,13),(21,17),(20,23),
               (18,25),(12,24),(10,21),(10,17)],BELLY)
    d.line([(17,25),(19,24),(20,23)],SHADE)
    for eye in (12+h,17+h):
        d.rectangle((eye,11,eye+1,12),INK)
        if h==0 or eye==(12+h if h<0 else 17+h):d.point((eye,11),"#fff2cb")
    m=15+2*h
    p([(m-1,13),(m+1,13),(m+2,14),(m,16),(m-2,14)],FOOT)
    d.point((m,14),SUN)
    for x in (11,18):
        p([(x,25),(x+2,24),(x+4,25),(x+5,26),(x+4,27),(x-1,27),(x-2,26)],FOOT)
        d.point((x,26),SUN)
    return im

def profile(kind,k):
    # Independent pose contours, not rescaled / rotated copies of the master.
    air=kind=="fall"
    sit=kind=="sit"
    # Landing lowers the pelvis quickly, with non-identical recover poses.
    ht=([3,4,5,4] if sit else [0,1,0,-1] if air else [6,4,2,0])[k]
    top=6+ht
    low=27 if not air else [23,24,24,25][k]
    flipper=([3,5,4,2] if air else [2,1,0,1] if sit else [4,3,2,1])[k]
    im=Image.new("RGBA",(32,32));d=ImageDraw.Draw(im)
    def p(x,c):d.polygon(x,c,outline=INK)
    p([(14,low-3),(17,low-2),(21,low-2),(22,low),(16,low)],"#915949")
    p([(7,top+6),(7,top+3),(9,top),(13,top-1),(17,top),(20,top+2),
       (21,top+6),(23,low-7),(25,low-6),(27,low-5),(24,low-4),
       (22,low-2),(17,low-1),(12,low-2),(8,low-4),(7,low-8)],COAT)
    d.line([(8,top+3),(10,top+1),(14,top),(17,top+1)],RIM)
    d.polygon([(8,top+5),(12,top+4),(14,top+6),(12,top+8),(16,top+9),
        (17,low-3),(14,low-2),(11,low-3),(8,low-6)],BELLY)
    d.line([(14,low-3),(16,low-4)],SHADE)
    p([(7,top+5),(4,top+5),(3,top+6),(7,top+8)],FOOT)
    d.point((5,top+6),SUN)
    if sit and k in (1,2):d.line([(9,top+3),(10,top+4),(11,top+4)],INK)
    else:d.rectangle((9,top+3,11,top+5),INK);d.point((9,top+3),"#fff2cb")
    a=18+flipper
    end=low-6-(3 if air else 0)
    p([(17,top+7),(20,top+8),(a,end-2),(a+2,end-1),(a+1,end+1),(17,end+2),(16,end)],"#33465d")
    d.line([(18,top+8),(19,top+9)],RIM)
    fx=(10+k%2) if not air else (10+k%3)
    p([(fx,low-2),(fx+4,low-2),(fx+6,low-1),(fx+5,low),(fx-1,low)],FOOT)
    d.point((fx,low-1),SUN)
    return im

def clips():
    return {
        "waddle":[pose("waddle",i) for i in range(6)],
        "fast":[pose("fast-step",i) for i in range(6)],
        "doze":[pose("doze",i) for i in range(4)],
        "sit":[profile("sit",i) for i in range(4)],
        "turn":[pose("waddle",0),frontal(-1),frontal(0),frontal(1)],
        "fall":[profile("fall",i) for i in range(4)],
        "land":[profile("land",i) for i in range(4)],
    }

# Hold/execution settings here apply to the actual player, not advertised frames/
# second; the engine scales moving-state tempo with walk speed.
SETTINGS={
    "1":("waddle",140,-2,0,"1","7","5",0),
    "8":("fast",90,-3,0,"1","7","5",0),
    "2":("sit",280,0,0,"1",None,"5",0),
    "12":("sit",280,0,0,"1",None,"5",0),
    "13":("doze",320,0,0,"1",None,"5",1),
    "7":("turn",140,0,0,"1",None,"5",0),
    "4":("fall",160,0,0,"4",None,None,0),
    "5":("fall",100,0,5,"5","9",None,0),
    "9":("land",100,0,0,"1",None,None,0),
    "10":("land",160,0,0,"1",None,None,0),
}

def sub(root,key,value):
    v=ET.SubElement(root,key);v.text=str(value);return v

def assigned(frames):
    physical=[];index={}
    for name,seq in frames.items():
        start=len(physical);physical.extend(seq);index[name]=list(range(start,len(physical)))
        assert len({f.tobytes() for f in seq})==len(seq),name
        for f in seq:
            l,t,r,b=f.getbbox()
            assert 0<l<r<32 and 0<t<b<32 and set(f.getchannel("A").tobytes())=={0,255}
            if name!="fall":assert b*4==CONTACT,(name,b)
    assert len(physical)==32
    return physical,index

def output(out):
    frames=clips()
    physical,index=assigned(frames)
    atlas=Image.new("RGBA",(1024,512))
    for k,f in enumerate(physical):
        atlas.paste(f.resize((128,128),Image.Resampling.NEAREST),(128*(k%8),128*(k//8)))
    inp=io.BytesIO();atlas.save(inp,format="PNG");pixels=inp.getvalue()
    xml=ET.Element("AnimationXML")
    head=ET.SubElement(xml,"Header");sub(head,"Title","Pebble Scout (review)");sub(head,"Author","SM concept / AI-assisted coordinate art")
    image=ET.SubElement(xml,"Image");sub(image,"TilesX",8);sub(image,"TilesY",4);sub(image,"GroundY",CONTACT)
    sub(image,"Png",base64.b64encode(pixels).decode("ascii"))
    spawn=ET.SubElement(ET.SubElement(xml,"Spawns"),"Spawn",id="1",probability="100")
    sub(spawn,"X","screenW/2");sub(spawn,"Y","areaH-112");sub(spawn,"Next","1")
    for name,(clip,hold,x,y,n,b,g,repeat) in SETTINGS.items():
        a=ET.SubElement(xml,"Animation",id=name)
        sub(a,"Name",clip)
        for point in ("Start","End"):
            b0=ET.SubElement(a,point);sub(b0,"X",x);sub(b0,"Y",y);sub(b0,"Interval",hold)
        seq=ET.SubElement(a,"Sequence",repeat=str(repeat),repeatfrom="0")
        for i in index[clip]:sub(seq,"Frame",i)
        if name=="7":sub(seq,"Action","flip")
        sub(seq,"Next",n)
        for trigger,target in (("Border",b),("Gravity",g)):
            if target:sub(ET.SubElement(a,trigger),"Next",target)
    out.mkdir(parents=True,exist_ok=True)
    ET.indent(xml)
    ET.ElementTree(xml).write(out/"deskpet.xml",encoding="utf-8",xml_declaration=True)
    atlas.save(out/"review-atlas.png")
    Image.open(io.BytesIO(pixels)).crop((0,0,128,128)).save(out/"icon.png")
    contact=Image.new("RGB",(768,128*len(frames)),"#293343")
    for j,(clip,seq) in enumerate(frames.items()):
        ms=SETTINGS[next(k for k,v in SETTINGS.items() if v[0]==clip)][1]
        for i,f in enumerate(seq):contact.paste(tile(f,4),(i*128,j*128))
        for sf in (1,2,4):
            fg=[tile(v,sf) for v in seq]
            path=out/f"{clip}-{32*sf}px.gif"
            fg[0].save(path,save_all=True,append_images=fg[1:],duration=ms,loop=0,disposal=2,optimize=False)
            with Image.open(path) as gif:
                assert (gif.n_frames,gif.info["loop"])==(len(seq),0)
                for k,f in enumerate(ImageSequence.Iterator(gif)):
                    assert f.info["duration"]==ms
                    assert f.convert("RGB").tobytes()==fg[k].tobytes()
    contact.save(out/"contact-sheet.png")
    print(json.dumps({"visible_frames":len(physical),"pack_ids":list(SETTINGS),"ground_y":CONTACT,
                      "verified_gifs":3*len(frames),"xml_file":str(out/"deskpet.xml")},indent=2))

if __name__=="__main__":
    from argparse import ArgumentParser
    p=ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    output(p.parse_args().out)

