import bpy, time
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0,0,0.5))
bpy.ops.object.camera_add(location=(2,-3,2))
cam=bpy.context.object
from mathutils import Vector
cam.rotation_euler=(Vector((0,0,0.5))-cam.location).to_track_quat('-Z','Y').to_euler()
bpy.context.scene.camera=cam
bpy.ops.object.light_add(type='AREA', location=(1,-2,3))
bpy.context.object.data.energy=300
bpy.context.object.data.shape='DISK'
bpy.context.object.data.size=2
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=16
s.cycles.use_denoising=True
s.render.resolution_x=640
s.render.resolution_y=360
s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.render.filepath='/home/user/blind_project/test_cycles.png'
s.world.color=(0.2,0.2,0.2)
s.cycles.samples=8
for i in range(3):
    bpy.context.object.location.x=i*0.1
    s.render.filepath=f'/home/user/blind_project/test_cycles_{i}.png'
    t=time.time()
    bpy.ops.render.render(write_still=True)
    print('RENDER_SECONDS',i,time.time()-t,flush=True)
