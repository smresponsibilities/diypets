"""Headless Blender rig adapter, exact triangle z-buffer masks and hidden torso.
Blender is imported lazily so the procedural factory remains offline-capable.
"""
import math,re
from pathlib import Path
import numpy as np

FORWARD={'+X':(1,0),'-X':(-1,0),'+Y':(0,1),'-Y':(0,-1)}
N=128

def canonical(v,forward):
    f=np.array(FORWARD[forward] if isinstance(forward,str) else forward,dtype=float); side=np.array([f[1],-f[0]])
    v=np.asarray(v)
    return np.stack((v[...,:2]@f,v[...,2],v[...,:2]@side),-1)

def infer_forward(world_bones):
    """Infer horizontal anatomical forward from named paired or facial landmarks.
    Never infer facing from generic height-based part fallbacks or a pack default.
    """
    def clean(name):
        return re.sub(r'[^a-z0-9]', '', name.lower())
    named=[(clean(n),np.asarray(v,dtype=float)) for n,v in world_bones.items() if not clean(n).endswith('end')]
    if not named: raise ValueError('no orientation landmarks')
    pts=np.array([v for _,v in named])
    extent=max(float(np.ptp(pts,axis=0).max()),1e-8)
    def mean(pattern):
        selected=[v for n,v in named if re.search(pattern,n)]
        return np.mean(selected,axis=0) if selected else None
    front=mean(r'front(?:up|low)?(?:leg|foot)|ikfront|foreleg|forefoot')
    back=mean(r'back(?:up|low)?(?:leg|foot)|ikback|hindleg|hindfoot|rearleg|rearfoot')
    face=mean(r'eye|eyebrow|snout|muzzle|nose|beak|mouth|jaw')
    head=mean(r'head|skull')
    torso=mean(r'body|torso|chest|hip|pelvis|spine')
    tail=mean(r'tail')
    candidates=[]
    for label,positive,negative in [('front-hind',front,back),('face-head',face,head),('head-tail',head,tail),('head-torso',head,torso),('face-torso',face,torso)]:
        if positive is None or negative is None: continue
        delta=(positive-negative)[:2]
        if np.linalg.norm(delta)<.035*extent: continue
        direction=delta/np.linalg.norm(delta)
        # Side view must have a clear horizontal forward axis, not a nearly
        # diagonal or symmetric skeleton whose orientation cannot be proven.
        scores={k:float(direction@v) for k,v in FORWARD.items()}
        axis=max(scores,key=scores.get)
        if scores[axis]<.87: continue
        candidates.append((label,axis,scores[axis]))
    if not candidates: raise ValueError('ambiguous rig facing: no reliable anatomical landmark pair')
    method,axis,confidence=candidates[0]
    # Prefer independent fore/hind or facial evidence; conflicting cues are
    # held out instead of using an arbitrary rotation.
    for other,direction,_ in candidates:
        if other in ('front-hind','face-head','head-tail') and direction!=axis:
            raise ValueError('conflicting rig facing landmarks: '+str(candidates))
    return axis,dict(method=method,axis=axis,confidence=round(confidence,5),landmarks=[list(x) for x in candidates])

def role(name,position,center,extent):
    n=re.sub(r'[^a-z0-9]+',' ',re.sub(r'([a-z])([A-Z])',r'\1 \2',name).lower())
    if re.search(r'\\bears?(?:\\d+)?\\b|horn|antler',n): return 4
    if re.search(r'snout|jaw|muzzle|nose|mouth|teeth|beak',n): return 3
    if re.search(r'head|eye|face|skull',n): return 2
    if 'tail' in n: return 9
    if re.search(r'leg|foot|ankle|toe|thigh|calf|shin|knee|arm|hand|finger|wrist|elbow|shoulder|clavicle|hoof|paw|hind|fore|\\b(?:fl|fr|bl|br)\\b',n):
        if re.search(r'fore|front|arm|hand|finger|wrist|elbow|shoulder|clavicle|\\b(?:fl|fr)\\b',n): front=True
        elif re.search(r'hind|back|rear|\\b(?:bl|br)\\b',n): front=False
        else: front=position[0]>center[0]+.05*extent
        delta=position[2]-center[2]
        if abs(delta)<.01*extent:
            far=bool(re.search(r'right|\\b(?:r|fr|br)\\b',n))
        else: far=delta<0
        return int((5 if front else 7)+far)
    if re.search(r'spine|hip|pelvis|body|torso|chest|root|neck|abdomen|waist|trunk',n): return 1
    return 0

def resolve_roles(bones,parents,center,extent,overrides=None):
    direct={name:role(name,v,center,extent) for name,v in bones.items()}
    direct.update(overrides or {})
    result={}
    for name,v in bones.items():
        k=direct[name]; ancestor=parents.get(name); seen={name}
        while not k and ancestor and ancestor not in seen:
            seen.add(ancestor); k=direct.get(ancestor,0); ancestor=parents.get(ancestor)
        if not k:
            dx,dy,dz=(v-center)/extent
            if dy>.32: k=2
            elif dy<-.30: k=int((5 if dx>0 else 7)+(dz<0))
            elif dx<-.45: k=9
            else: k=1
        result[name]=k
    return result

def material_color(mesh,tri,obj):
    idx=mesh.polygons[tri.polygon_index].material_index
    mat=obj.material_slots[idx].material if idx<len(obj.material_slots) else None
    if mat is None: return np.array([.65,.65,.65])
    c=np.array(mat.diffuse_color[:3])
    if mat.use_nodes and mat.node_tree:
        bsdf=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
        if bsdf is not None:
            inp=bsdf.inputs.get('Base Color')
            if inp is not None:
                c=np.array(inp.default_value[:3])
                if inp.is_linked:
                    node=inp.links[0].from_node
                    if node.type=='TEX_IMAGE' and node.image and mesh.uv_layers.active:
                        image=node.image; w,h=image.size
                        if w>0 and h>0:
                            uv=np.mean([mesh.uv_layers.active.data[i].uv[:] for i in tri.loops],axis=0)%1
                            x,y=np.minimum([w-1,h-1],np.floor(uv*[w,h]).astype(int))
                            i=4*(y*w+x); c=np.array(image.pixels[i:i+3])
    return np.clip(c,0,1)

def raster(triangles,style,palette=0,torso_only=False):
    size={'pixel':64,'pixel96':96,'pixel128':128}.get(style,128); scale=size/128
    depth=np.full((size,size),-np.inf); labels=np.zeros((size,size),np.uint8); rgb=np.zeros((size,size,3),np.uint8)
    for v,k,c in triangles:
        if torso_only and k!=1: continue
        if not 1<=k<=9: raise ValueError('unmapped triangle')
        screen=np.stack(((v[:,0]*72+64)*scale,(112-v[:,1]*72)*scale),-1)
        lo=np.maximum(0,np.floor(screen.min(0)).astype(int)); hi=np.minimum(size-1,np.ceil(screen.max(0)).astype(int))
        if (hi<lo).any(): continue
        x,y=np.meshgrid(np.arange(lo[0],hi[0]+1)+.5,np.arange(lo[1],hi[1]+1)+.5)
        a,b,d=screen; den=(b[1]-d[1])*(a[0]-d[0])+(d[0]-b[0])*(a[1]-d[1])
        if abs(den)<1e-9: continue
        u=((b[1]-d[1])*(x-d[0])+(d[0]-b[0])*(y-d[1]))/den
        w=((d[1]-a[1])*(x-d[0])+(a[0]-d[0])*(y-d[1]))/den
        q=1-u-w; z=u*v[0,2]+w*v[1,2]+q*v[2,2]
        ys=slice(lo[1],hi[1]+1); xs=slice(lo[0],hi[0]+1)
        mask=(u>=-1e-6)&(w>=-1e-6)&(q>=-1e-6)&(z>depth[ys,xs])
        if not mask.any(): continue
        normal=np.cross(v[1]-v[0],v[2]-v[0]); normal/=max(1e-9,np.linalg.norm(normal))
        light=np.clip(.55+.45*abs(normal@np.array([-.25,.55,.8])),.35,1)
        if style.startswith('pixel'): light=1 if light>.8 else .65
        if style=='cel': light=1 if light>.84 else (.78 if light>.65 else .52)
        if palette: c=c[[2,0,1]]
        depth[ys,xs][mask]=z[mask]; labels[ys,xs][mask]=k; rgb[ys,xs][mask]=(np.clip(c*light,0,1)*255).astype(np.uint8)
    if size!=128:
        ix=np.minimum(size-1,np.arange(128)*size//128); labels=labels[np.ix_(ix,ix)]; rgb=rgb[np.ix_(ix,ix)]
    fg=labels>0
    if style.startswith('pixel') or style=='cel':
        from scipy.ndimage import binary_erosion
        from PIL import Image
        if fg.any():
            rgb[fg]=np.asarray(Image.fromarray(rgb[fg].reshape(1,-1,3)).quantize(colors=7+8*palette,dither=Image.Dither.NONE).convert('RGB')).reshape(-1,3)
        rgb[fg&~binary_erosion(fg,iterations=1+palette%2)]=[25,22,28]
    return np.dstack((rgb,fg.astype(np.uint8)*255)),labels

class AnimationOnly(Exception): pass

class BlenderRig:
    def __init__(self,path,record):
        import bpy
        self.bpy=bpy; self.record=record; self.forward=record['forward']
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if path.suffix.lower() in ('.glb','.gltf'): bpy.ops.import_scene.gltf(filepath=str(path))
        elif path.suffix.lower()=='.fbx': bpy.ops.import_scene.fbx(filepath=str(path),use_image_search=False)
        else: raise ValueError('unsupported mesh format')
        rigs=[o for o in bpy.context.scene.objects if o.type=='ARMATURE']
        if not any(o.type=='MESH' for o in bpy.context.scene.objects): raise AnimationOnly('animation-only file: no mesh')
        if len(rigs)!=1: raise ValueError('expected one skeleton')
        self.rig=rigs[0]; self.meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
        def attached_bone(o):
            # Rigid low-poly mesh components can be genuinely skinned by bone
            # parenting rather than an Armature modifier. Their weight is 1.
            seen=set()
            while o.parent is not None and o.name not in seen:
                seen.add(o.name)
                if o.parent==self.rig and o.parent_type=='BONE' and o.parent_bone in self.rig.pose.bones: return o.parent_bone
                o=o.parent
            return None
        self.rigid={}
        for o in self.meshes:
            mods=[m for m in o.modifiers if m.type=='ARMATURE']
            if mods:
                if len(mods)!=1 or mods[0].object!=self.rig: raise ValueError('multiple-rig mesh')
            else:
                bone=attached_bone(o)
                if bone is None: raise ValueError('unweighted mesh without verified bone parent: '+o.name)
                self.rigid[o.name]=bone
        if not self.meshes: raise ValueError('no meshes')
        from action_aliases import parse_clips
        print('RIG DEBUG',path.name,'bones',[b.name for b in self.rig.pose.bones],'actions',[a.name for a in bpy.data.actions],flush=True)
        self.actions={k:bpy.data.actions[v] for k,v in parse_clips([a.name for a in bpy.data.actions]).items()}
        if not self.actions: raise ValueError('no canonical clips')
        self.rig.animation_data_create()
        for track in self.rig.animation_data.nla_tracks: track.mute=True
        self.pose('idle' if 'idle' in self.actions else next(iter(self.actions)),0)
        world_bones={b.name:np.asarray(self.rig.matrix_world@b.head) for b in self.rig.pose.bones}
        from camera_profile import landmark_pairs,exact_forward
        self.forward,self.orientation=infer_forward(world_bones)
        self.forward=exact_forward(landmark_pairs(world_bones))
        self.orientation['forward_vector']=self.forward.tolist()
        print('RIG FACING',path.name,self.orientation,flush=True)
        bones={name:canonical(v,self.forward) for name,v in world_bones.items()}
        points=np.array(list(bones.values())); center=(points.min(0)+points.max(0))/2; extent=max(.01,float(np.ptp(points[:,1])))
        torso=[v for k,v in bones.items() if re.search(r'hip|pelvis|body|spine',k,re.I)]
        if torso: center=np.mean(torso,axis=0)
        self.roles=resolve_roles(bones,{b.name:b.parent.name if b.parent else None for b in self.rig.pose.bones},center,extent,record.get('bone_map',{}))
        print('RIG ROLE MAP',path.name,self.roles,flush=True)
        if not all(isinstance(v,int) and 0<=v<=9 for v in self.roles.values()): raise ValueError('invalid part map')
        from blender_materials import Materials
        self.materials=Materials(bpy,path,record); self.surfaces=None
        rest=self.triangles()
        self.texture_binding=self.materials.report()
        points=np.concatenate([v for v,k,c in rest]); lo=points.min(0); hi=points.max(0)
        self.origin=np.array([(lo[0]+hi[0])/2,lo[1],0]); self.height=hi[1]-lo[1]
        if self.height<=1e-6: raise ValueError('degenerate rest')
        self.height=max(self.height,(hi[0]-lo[0])/1.55)
        if not {1,2}.issubset({k for v,k,c in rest}): raise ValueError('missing torso/head labels')
        self.rest=self.normalize(rest)
        j=[]; j3=[]
        for k in range(1,10):
            pts=[v for name,v in bones.items() if self.roles.get(name)==k]
            if not pts: j.append([-1.,-1.]); j3.append([float('nan')]*3); continue
            x,y,z=(np.mean(pts,axis=0)-self.origin)/self.height
            j.append([float((x*72+64)/128),float((112-y*72)/128)])
            j3.append([float(x),float(y),float(z)])
        self.joints=j; self.joints3d=np.asarray(j3)
        self.frames={}; self.phase_landmarks={}
        self.rest_landmarks=self.landmarks()
    def pose(self,name,phase):
        action=self.actions[name]; ad=self.rig.animation_data; ad.action=action
        if hasattr(ad,'action_slot') and hasattr(action,'slots') and len(action.slots)==1: ad.action_slot=action.slots[0]
        lo,hi=action.frame_range; frame=float(lo+(hi-lo)*phase)
        self.bpy.context.scene.frame_set(math.floor(frame),subframe=frame-math.floor(frame))
        self.bpy.context.view_layer.update()
    def landmarks(self):
        from camera_profile import landmark_pairs
        dg=self.bpy.context.evaluated_depsgraph_get(); ev=self.rig.evaluated_get(dg)
        world={b.name:np.asarray(ev.matrix_world@b.head) for b in ev.pose.bones}
        return {k:tuple((canonical(v,self.forward)-self.origin)/self.height for v in pair) for k,pair in landmark_pairs(world).items()}
    def triangles(self):
        dg=self.bpy.context.evaluated_depsgraph_get(); result=[]; surfaces=[]; signature=[]
        for obj in self.meshes:
            ev=obj.evaluated_get(dg); mesh=ev.to_mesh()
            try:
                if len(mesh.vertices)!=len(obj.data.vertices): raise ValueError('evaluated topology changed')
                mesh.calc_loop_triangles()
                pts=canonical(np.array([ev.matrix_world@v.co for v in mesh.vertices]),self.forward)
                weights=[]
                for v in obj.data.vertices:
                    scores=np.zeros(10)
                    if obj.name in self.rigid:
                        scores[self.roles.get(self.rigid[obj.name],0)]=1
                    else:
                        for g in v.groups:
                            name=obj.vertex_groups[g.group].name
                            if name in self.roles: scores[self.roles[name]]+=g.weight
                    if scores[1:].sum()==0: raise ValueError('vertex has no actual bone influence')
                    scores[0]=0
                    weights.append(scores)
                weights=np.asarray(weights)
                for tri in mesh.loop_triangles:
                    ids=list(tri.vertices); k=int(weights[ids].sum(0).argmax())
                    if k==0: raise ValueError('unmapped face')
                    signature.append((obj.name,tuple(ids),tri.polygon_index))
                    if self.surfaces is None:
                        c,surface=self.materials.surface(mesh,tri,obj); surfaces.append((c,surface))
                    else: c=self.surfaces[len(result)][0]
                    result.append((pts[ids],k,c))
            finally: ev.to_mesh_clear()
        if not result: raise ValueError('empty mesh')
        if self.surfaces is None: self.surfaces=surfaces; self.surface_signature=signature
        elif self.surface_signature!=signature: raise ValueError('animated surface topology changed')
        return result
    def normalize(self,tri):
        return [((v-self.origin)/self.height,k,c) for v,k,c in tri]
    def cycle(self,action):
        if action not in self.frames:
            frames=[]; landmarks=[]
            for i in range(8):
                self.pose(action,i/8); tr=self.normalize(self.triangles()); pts=np.concatenate([v for v,k,c in tr])
                # In-place horizontal loop; preserve hop elevation, ground walk/idle.
                dx=0; dy=pts[:,1].min() if action in ('idle','walk','run') else 0
                tr=[(v-np.array([dx,dy,0]),k,c) for v,k,c in tr]
                pts=np.concatenate([v for v,k,c in tr])
                if (abs(pts[:,0])>.87).any() or (pts[:,1]>1.53).any() or (pts[:,1]<-.20).any(): raise ValueError('animation clips canonical canvas')
                frames.append(tr)
                landmarks.append({k:tuple(v-np.array([dx,dy,0]) for v in pair) for k,pair in self.landmarks().items()})
            self.frames[action]=frames; self.phase_landmarks[action]=landmarks
        return self.frames[action]
    def sample(self,action,style,palette):
        from audit_gaps import seal_defects
        def checked(tr,only=False):
            rgba,parts=raster(tr,style,palette,only)
            center=np.concatenate([v for v,k,c in tr if k==1])[:,1].mean()
            return seal_defects(rgba,parts,112-center*72)
        frame,mask=checked(self.rest); torso,_=checked(self.rest,True)
        frames=[checked(tr)[0] for tr in self.cycle(action)]
        if not frame[:,:,3].any() or not torso[:,:,3].any(): raise ValueError('empty ground truth')
        return frame,np.concatenate(frames,1),mask,self.joints,torso
