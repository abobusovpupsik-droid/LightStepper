from pathlib import Path
import realistic_scene as scene

OUT = Path('/home/user/blind_project')
opaque, _ = scene.build_scene(drop_mm=0.0, angle=0.0, detail=True)

# OBJ uses Z as vertical in this export: (assembly X, assembly Z, assembly Y).
def obj_point(p):
    x, y, z = p
    return (x, z, y)

mtl_lines = ['# Materials for the corrected constant-diameter blind assembly']
obj_lines = [
    '# Automatic blind assembly — corrected conceptual model',
    '# Units: mm. X along beam, Y depth, Z vertical.',
    '# Beam: constant Ø17 x 150 mm. Adapter: separate Ø31.6 x 10 mm flange.',
    '# Printed meshes are transformed from models.md; electronics and fabric are schematic.',
    'mtllib assembly_3d.mtl',
]
vertex_offset = 1
for i, (tris, color) in enumerate(opaque):
    mat = f'mat_{i:03d}'
    name = f'part_{i:03d}'
    mtl_lines.extend([f'newmtl {mat}', f'Kd {color[0]:.6f} {color[1]:.6f} {color[2]:.6f}', 'illum 2', ''])
    obj_lines.extend([f'o {name}', f'usemtl {mat}'])
    for tri in tris:
        for p in tri:
            q = obj_point(p)
            obj_lines.append(f'v {q[0]:.6f} {q[1]:.6f} {q[2]:.6f}')
        obj_lines.append(f'f {vertex_offset} {vertex_offset + 1} {vertex_offset + 2}')
        vertex_offset += 3

(OUT / 'assembly_3d.mtl').write_text('\n'.join(mtl_lines) + '\n', encoding='utf-8')
(OUT / 'assembly_3d.obj').write_text('\n'.join(obj_lines) + '\n', encoding='utf-8')
print('wrote corrected assembly_3d.obj and assembly_3d.mtl:', len(opaque), 'groups')
