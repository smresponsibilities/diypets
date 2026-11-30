
"""Render canonical evaluated rig triangles in an isolated CPU Cycles scene."""
import numpy as np
from pathlib import Path

def configure(scene):
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.samples=4
    scene.cycles.use_denoising=False
    scene.render.film_transparent=True
    scene.render.resolution_x=128; scene.render.resolution_y=128; scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGBA'
    scene.render.threads_mode='FIXED'; scene.render.threads=2
    scene.view_settings.view_transform='Standard'

class Cycles:
    def __init__(self):
        import bpy
        self.bpy=bpy
        self.scene=bpy.data.scenes.new('DIYPets_CPU_Orthographic')
        configure(self.scene)
        data=bpy.data.cameras.new('Side orthographic'); data.type='ORTHO'; data.ortho_scale=128/72
        cam=bpy.data.objects.new('Side orthographic',data); self.scene.collection.objects.link(cam)
        cam.location=(0,48/72,5); cam.rotation_euler=(0,0,0); self.scene.camera=cam
        self.scene.view_layers[0].update()
        self.view=np.asarray(cam.matrix_world.inverted(),dtype=float)
        if not np.allclose(self.view[:3,:3],np.eye(3),atol=1e-6): raise ValueError('camera/raster basis mismatch')
        self.materials={}
    def material(self,binding):
        key,c,image=binding
        if key in self.materials: return self.materials[key]
        mat=self.bpy.data.materials.new('QA '+key); mat.use_nodes=True
        nodes=mat.node_tree.nodes; nodes.clear(); links=mat.node_tree.links
        attr=nodes.new('ShaderNodeVertexColor'); attr.layer_name='Shade'
        multiply=nodes.new('ShaderNodeMixRGB'); multiply.blend_type='MULTIPLY'; multiply.inputs[0].default_value=1
        links.new(attr.outputs['Color'],multiply.inputs[2])
        if image is not None:
            tex=nodes.new('ShaderNodeTexImage'); tex.image=image; tex.interpolation='Closest'; tex.extension='REPEAT'
            uv=nodes.new('ShaderNodeUVMap'); uv.uv_map='UVMap'; links.new(uv.outputs['UV'],tex.inputs['Vector'])
            links.new(tex.outputs['Color'],multiply.inputs[1])
        else: multiply.inputs[1].default_value=(*c,1.)
        emission=nodes.new('ShaderNodeEmission'); output=nodes.new('ShaderNodeOutputMaterial')
        links.new(multiply.outputs[0],emission.inputs['Color']); links.new(emission.outputs[0],output.inputs['Surface'])
        self.materials[key]=mat; return mat
    def render(self,tr,path,surfaces):
        bpy=self.bpy
        if not tr: raise ValueError('empty render geometry')
        v=np.asarray([x[0] for x in tr]).reshape(-1,3)
        faces=np.arange(len(v)).reshape(-1,3)
        mesh=bpy.data.meshes.new('pose'); mesh.from_pydata(v.tolist(),[],faces.tolist()); mesh.update()
        obj=bpy.data.objects.new('pose',mesh); self.scene.collection.objects.link(obj)
        slots={}; uvs=[]
        for poly,(_,surface) in zip(mesh.polygons,surfaces):
            binding,uv,vertex_rgb=surface; key=binding[0]
            if key not in slots: slots[key]=len(mesh.materials); mesh.materials.append(self.material(binding))
            poly.material_index=slots[key]; uvs.extend(uv if uv is not None else [(0.,0.)]*3)
        if len(surfaces)!=len(tr): raise ValueError('surface geometry mismatch')
        layer=mesh.uv_layers.new(name='UVMap'); layer.data.foreach_set('uv',np.asarray(uvs,np.float32).ravel())
        colors=mesh.color_attributes.new(name='Shade',type='FLOAT_COLOR',domain='CORNER')
        rgb=[]
        for (xyz,k,c),(_,surface) in zip(tr,surfaces):
            n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]); n/=max(1e-9,np.linalg.norm(n))
            light=float(np.clip(.55+.45*abs(n@np.array([-.25,.55,.8])),.35,1))
            vertex_rgb=surface[2]
            if vertex_rgb is None: rgb.extend([(light,light,light,1.)]*3)
            else: rgb.extend([(*np.clip(v*light,0,1),1.) for v in vertex_rgb])
        colors.data.foreach_set('color',np.asarray(rgb,np.float32).ravel())
        try:
            self.scene.render.filepath=str(Path(path).resolve())
            bpy.ops.render.render(write_still=True,scene=self.scene.name)
        finally:
            bpy.data.objects.remove(obj,do_unlink=True); bpy.data.meshes.remove(mesh)
