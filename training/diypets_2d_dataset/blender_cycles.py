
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
        mat=bpy.data.materials.new('Canonical material color'); mat.use_nodes=True
        nodes=mat.node_tree.nodes; nodes.clear()
        attr=nodes.new('ShaderNodeVertexColor'); attr.layer_name='Color'
        emission=nodes.new('ShaderNodeEmission'); output=nodes.new('ShaderNodeOutputMaterial')
        mat.node_tree.links.new(attr.outputs['Color'],emission.inputs['Color']); mat.node_tree.links.new(emission.outputs[0],output.inputs['Surface'])
        self.mat=mat
    def render(self,tr,path):
        bpy=self.bpy
        if not tr: raise ValueError('empty render geometry')
        v=np.asarray([x[0] for x in tr]).reshape(-1,3)
        faces=np.arange(len(v)).reshape(-1,3)
        mesh=bpy.data.meshes.new('pose'); mesh.from_pydata(v.tolist(),[],faces.tolist()); mesh.update()
        obj=bpy.data.objects.new('pose',mesh); self.scene.collection.objects.link(obj); mesh.materials.append(self.mat)
        colors=mesh.color_attributes.new(name='Color',type='FLOAT_COLOR',domain='CORNER')
        rgb=[]
        for xyz,k,c in tr:
            n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]); n/=max(1e-9,np.linalg.norm(n))
            light=float(np.clip(.55+.45*abs(n@np.array([-.25,.55,.8])),.35,1))
            rgb.extend([(*np.clip(c*light,0,1),1.)]*3)
        colors.data.foreach_set('color',np.asarray(rgb,np.float32).ravel())
        try:
            self.scene.render.filepath=str(Path(path).resolve())
            bpy.ops.render.render(write_still=True,scene=self.scene.name)
        finally:
            bpy.data.objects.remove(obj,do_unlink=True); bpy.data.meshes.remove(mesh)
