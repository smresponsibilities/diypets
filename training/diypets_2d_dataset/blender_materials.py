"""Resolve licensed local textures and preserve UV bindings in the Cycles scene."""
import hashlib,re
from pathlib import Path
import numpy as np

def pack_root(path,record):
    path=Path(path).resolve()
    member=record.get('member')
    if member:
        parts=Path(member).parts
        if len(parts)<=len(path.parts) and tuple(path.parts[-len(parts):])==parts:
            return path.parents[len(parts)-1]
    return path.parent

def resolve_texture(root,model,raw):
    root=Path(root).resolve(); model=Path(model).resolve()
    normalized=raw.replace('\\','/').removeprefix('//')
    name=normalized.rsplit('/',1)[-1]
    if not name: raise ValueError('empty texture path')
    for candidate in (model.parent/normalized,root/normalized,model.parent/name):
        p=candidate.resolve()
        if p.is_relative_to(root) and p.is_file(): return p
    matches=[p.resolve() for p in root.rglob('*') if p.is_file() and p.name.casefold()==name.casefold() and p.resolve().is_relative_to(root)]
    if not matches: raise ValueError('missing external texture '+name)
    hashes={hashlib.sha256(p.read_bytes()).hexdigest() for p in matches}
    if len(hashes)!=1: raise ValueError('ambiguous external texture '+name)
    return sorted(matches)[0]

def pack_color_texture(root,model,record,material):
    # The publisher archive uses a single material named Texture and an exact
    # model-specific atlas in the sibling Textures directory. No fuzzy matches.
    if record.get('source')!='https://opengameart.org/content/textured-cute-monster-pack' or material!='Texture':
        return None
    model=Path(model).resolve(); root=Path(root).resolve()
    tex=(model.parent.parent/'Textures'/(model.stem+'_Texture.png')).resolve()
    if not tex.is_relative_to(root) or not tex.is_file(): raise ValueError('missing exact publisher atlas '+model.stem)
    return tex

def meaningful_vertex_colors(rgb):
    rgb=np.asarray(rgb,dtype=float)
    return bool(rgb.ndim==2 and rgb.shape[1]==3 and len(rgb) and np.isfinite(rgb).all() and (np.ptp(rgb,axis=1).max()>=.035 or np.ptp(rgb,axis=0).max()>=.12))

class Materials:
    def __init__(self,bpy,path,record):
        self.bpy=bpy; self.path=Path(path); self.root=pack_root(path,record); self.record=record
        self.cache={}; self.pixels={}; self.evidence={}; self.vertex_colors={}; self.attribute_checks={}
    def binding(self,mat):
        if mat is None: raise ValueError('unassigned material slot')
        key=mat.name
        if key in self.cache: return self.cache[key]
        c=np.asarray(mat.diffuse_color[:3],dtype=float); image=None; texture=None
        if mat.use_nodes and mat.node_tree:
            bsdf=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
            if bsdf is not None:
                inp=bsdf.inputs.get('Base Color')
                if inp is not None:
                    c=np.array(inp.default_value[:3])
                    node=inp.links[0].from_node if inp.is_linked else None
                    recovered=False
                    if node is None:
                        candidates=[n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.image and re.search(r'albedo|diffuse|base.?color|atlas|palette|texture',n.image.name,re.I) and not re.search(r'normal|rough|metal|specular|ao|opacity',n.image.name,re.I)]
                        if len(candidates)==1: node=candidates[0]; recovered=True
                    if node is not None:
                        if node.type!='TEX_IMAGE' or not node.image: raise ValueError('unsupported linked base color '+key)
                        image=node.image
                        if image.packed_file:
                            raw=bytes(image.packed_file.data)
                            texture=dict(status='embedded',sha256=hashlib.sha256(raw).hexdigest(),name=image.name)
                        else:
                            file=resolve_texture(self.root,self.path,image.filepath)
                            image.filepath=str(file); image.reload()
                            texture=dict(status='external-resolved',sha256=hashlib.sha256(file.read_bytes()).hexdigest(),name=file.relative_to(self.root).as_posix())
                        w,h=image.size
                        if w<=0 or h<=0 or w*h>16777216 or not image.has_data: raise ValueError('unreadable or oversized texture '+key)
                        pixels=np.empty(w*h*4,np.float32)
                        image.pixels.foreach_get(pixels); self.pixels[key]=pixels.reshape(h,w,4)
                        texture.update(width=w,height=h,binding='unique-unlinked-color-node' if recovered else 'base-color-link')
        if image is None:
            file=pack_color_texture(self.root,self.path,self.record,key)
            if file is not None:
                image=self.bpy.data.images.load(str(file),check_existing=True)
                w,h=image.size
                if w<=0 or h<=0 or w*h>16777216 or not image.has_data: raise ValueError('unreadable publisher atlas '+key)
                pixels=np.empty(w*h*4,np.float32)
                image.pixels.foreach_get(pixels); self.pixels[key]=pixels.reshape(h,w,4)
                texture=dict(status='external-resolved',sha256=hashlib.sha256(file.read_bytes()).hexdigest(),name=file.relative_to(self.root).as_posix(),width=w,height=h,binding='exact-publisher-model-atlas')
        self.evidence[key]=dict(base_color=[round(float(x),5) for x in c],texture=texture,status=texture['status'] if texture else 'authored-solid')
        self.cache[key]=(key,np.clip(c,0,1),image)
        return self.cache[key]
    def surface(self,mesh,tri,obj):
        idx=mesh.polygons[tri.polygon_index].material_index
        mat=obj.material_slots[idx].material if idx<len(obj.material_slots) else None
        binding=self.binding(mat); key,c,image=binding
        uv=None
        if image is None and np.allclose(c,[.8,.8,.8],atol=.035) and mesh.color_attributes:
            attrs=mesh.color_attributes
            attr=attrs.active_color
            if attr is not None and attr.domain in ('POINT','CORNER') and attr.data_type in ('BYTE_COLOR','FLOAT_COLOR'):
                # Only recover genuinely varying/chromatic authored attributes on default materials.
                # White exporter placeholders must never replace valid material slots.
                check_key=(obj.name,attr.name)
                if check_key not in self.attribute_checks:
                    self.attribute_checks[check_key]=meaningful_vertex_colors([d.color[:3] for d in attr.data])
                if not self.attribute_checks[check_key]: return c,(binding,None,None)
                # Preserve exact per-corner values.
                ids=tri.vertices if attr.domain=='POINT' else tri.loops
                rgb=np.asarray([attr.data[i].color[:3] for i in ids],dtype=float)
                if np.isfinite(rgb).all():
                    stats=self.vertex_colors.setdefault(key,dict(lo=np.ones(3),hi=np.zeros(3),chroma=0.))
                    stats['lo']=np.minimum(stats['lo'],rgb.min(0)); stats['hi']=np.maximum(stats['hi'],rgb.max(0)); stats['chroma']=max(stats['chroma'],float(np.ptp(rgb,axis=1).max()))
                    self.evidence[key]['vertex_color_attribute']=attr.name
                    return rgb.mean(0),((key+'::vertex',np.ones(3),None),None,rgb)
        if image is not None:
            if not mesh.uv_layers.active: raise ValueError('textured material missing UVs '+key)
            uv=np.asarray([mesh.uv_layers.active.data[i].uv[:] for i in tri.loops],dtype=float)
            pixels=self.pixels[key]; h,w=pixels.shape[:2]
            x,y=np.minimum([w-1,h-1],np.floor((uv.mean(0)%1)*[w,h]).astype(int))
            c=pixels[y,x,:3]
        return c,(binding,uv,None)
    def report(self):
        if not self.evidence: raise ValueError('no material evidence')
        texture_count=sum(x['texture'] is not None for x in self.evidence.values())
        colors=np.asarray([x['base_color'] for x in self.evidence.values()])
        # Reject an untextured single neutral placeholder; real monochrome
        # textured assets remain eligible, as do contrasting authored solids.
        colored_vertices=0
        for key,stats in self.vertex_colors.items():
            if stats['chroma']>=.035 or float((stats['hi']-stats['lo']).max())>=.12:
                self.evidence[key]['status']='authored-vertex-color'; colored_vertices+=1
        if not texture_count and not colored_vertices and np.ptp(colors,axis=1).max()<.035 and np.ptp(colors,axis=0).max()<.12:
            print('NEUTRAL MATERIAL DIAGNOSTIC',self.path.name,'materials',self.evidence,'images',[(x.name,x.filepath) for x in self.bpy.data.images],'archive textures',[str(p.relative_to(self.root)) for p in self.root.rglob('*') if p.suffix.lower() in ('.png','.jpg','.jpeg','.tga')][:50],flush=True)
            raise ValueError('untextured uniform neutral material; unresolved/default shading')
        return dict(status='verified',textured_materials=texture_count,vertex_colored_materials=colored_vertices,materials=self.evidence)
