import hashlib, io, json
from pathlib import Path
from PIL import Image, ImageSequence

def decode(p):
    with Image.open(p) as im:
        size=im.size; loop=im.info.get("loop")
        frames=[]; delays=[]; bounds=[]
        for f in ImageSequence.Iterator(im):
            a=f.convert("RGBA")
            frames.append(a);delays.append(f.info.get("duration"));bounds.append(a.getbbox())
        groups={}
        for i,f in enumerate(frames): groups.setdefault(f.tobytes(),[]).append(i+1)
        # Repeat groups use fully composited RGBA, never GIF palette indices.
        uniq=list(groups.values())
        def gap(a,b):
            x,y=a.tobytes(),b.tobytes()
            return sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4))
        adjacent=[gap(a,b) for a,b in zip(frames,frames[1:])]
        wrap=gap(frames[-1],frames[0])
        cells=len(frames)
        return {"rgba_sequence_sha256":hashlib.sha256(b"".join(f.tobytes() for f in frames)).hexdigest(),"dimensions":size,"loops":loop,"frames":cells,"unique":len(groups),
           "repeated_frame_groups":[g for g in uniq if len(g)>1],
           "duration_ms":delays,"rgba_wrap_pixels":wrap,"max_adjacent_pixels":max(adjacent,default=0),
           "zero_alpha_corners_all_frames":all(all(f.getpixel(pt)[3]==0 for pt in
              ((0,0),(size[0]-1,0),(0,size[1]-1),(size[0]-1,size[1]-1))) for f in frames),
           "foot_row_if_transparent":[b[3] if b else None for b in bounds] if all(f.getpixel((0,0))[3]==0 for f in frames) else None}

def verify(root):
    result={}; byte_groups={}; signal={}; shapes={}
    for n in range(22,47):
        folder=root/str(n)
        files={}
        for f in sorted(folder.glob("*.gif")):
            img=f.read_bytes(); row=decode(io.BytesIO(img)); files[f.name]=row
            label=str(n)+"/"+f.name
            byte_groups.setdefault(img,[]).append(label)
            key=(tuple(row["dimensions"]), row["rgba_sequence_sha256"])
            shapes.setdefault(key,[]).append(label)
            signal.setdefault((*key,tuple(row["duration_ms"]),row["loops"]),[]).append(label)
        result[str(n)]=files
    return {"schema":1,"issues":result,"identical_files":[g for g in byte_groups.values() if len(g)>1],
            "identical_rgba_sequence_groups":[g for g in shapes.values() if len(g)>1],
            "identical_rgba_and_playback_groups":[g for g in signal.values() if len(g)>1]}

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path, help="Path to checked out docs/sprite-references")
    parser.add_argument("--expected",type=Path,help="Refuse an input corpus whose exact Git blob objects differ")
    opts=parser.parse_args()
    if opts.expected:
        expected=json.loads(opts.expected.read_text())
        actual={}
        for n in range(22,47):
            actual[str(n)]={}
            for p in sorted((opts.root/str(n)).glob("*.gif")):
                payload=p.read_bytes()
                header=f"blob {len(payload)}\0".encode("ascii")
                # Git object identity only; not a signature or trust claim.
                actual[str(n)][p.name]=hashlib.sha1(header+payload).hexdigest()
        if actual!=expected:
            raise SystemExit("Reference corpus differs from pinned Git blobs")
    print(json.dumps(verify(opts.root),separators=(",",":")))

