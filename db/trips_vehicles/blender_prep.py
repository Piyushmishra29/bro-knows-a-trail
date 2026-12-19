# Normalise vehicle models: nose to Blender +Y, wheels on z=0, longest side = 1, then export glb and a preview.
import bpy, bmesh, sys, math
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--')+1:]
src, out, yaw, png = a[0], a[1], float(a[2]), a[3]
bpy.ops.wm.read_factory_settings(use_empty=True)

def mat(name, rgb, rough=.6, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    return m

def box(name, c, s, m, bevel=0.0, taper=None, rot=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c); o = bpy.context.object; o.name = name; o.scale = s
    if rot: o.rotation_euler = rot
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if taper:  # (axis 'y+'/'z+', factor on x, factor on other)
        ax, fx, fo = taper
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            if ax == 'y+' and w.y > c[1]: v.co.x *= fx; v.co.z = (v.co.z) * fo
            if ax == 'z+' and w.z > c[2]: v.co.x *= fx; v.co.y *= fo
            if ax == 'y-' and w.y < c[1]: v.co.x *= fx; v.co.z = (v.co.z) * fo
    if bevel:
        md = o.modifiers.new('b', 'BEVEL'); md.width = bevel; md.segments = 2
        bpy.ops.object.modifier_apply(modifier='b')
    o.data.materials.append(m); return o

def cyl(name, c, r, d, m, axis='x', verts=18):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d, location=c); o = bpy.context.object; o.name = name
    o.rotation_euler = (0, math.pi/2, 0) if axis == 'x' else (math.pi/2, 0, 0) if axis == 'y' else (0, 0, 0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.data.materials.append(m); return o

if src == 'TUK':
    red = mat('body', (.72, .05, .04), .45); blk = mat('canopy', (.03, .03, .035), .8); tyre = mat('tyre', (.02, .02, .02), .9)
    glass = mat('glass', (.45, .62, .7), .15); chrome = mat('chrome', (.8, .8, .8), .25, 1); seat = mat('seat', (.12, .1, .09), .8)
    lamp = mat('lamp', (1, .95, .7), .2); yel = mat('plate', (.95, .75, .1), .5); tail = mat('tail', (.9, .1, .05), .3)
    # rear tub and floor
    box('tub', (0, -.42, .52), (1.26, 1.5, .5), red, .05)
    box('floor', (0, .42, .34), (1.1, .5, .14), red, .03)
    # front apron: narrows toward the nose, leans back
    box('apron', (0, .78, .62), (1.02, .34, .78), red, .05, taper=('y+', .52, .9))
    box('nose', (0, .98, .47), (.44, .2, .34), red, .05)
    box('mudguard', (0, 1.08, .43), (.2, .52, .1), red, .04)
    # windscreen and pillars
    box('screen', (0, .7, 1.28), (.96, .04, .62), glass, 0, rot=(math.radians(-14), 0, 0))
    box('screenframe', (0, .64, 1.6), (1.02, .08, .06), blk)
    for x in (-.5, .5):
        box('pillarF', (x, .7, 1.28), (.05, .06, .66), blk, 0, rot=(math.radians(-14), 0, 0))
        box('pillarR', (x, -.2, 1.2), (.05, .06, .82), blk)
    # canopy: roof, rear hood and side curtains
    box('roof', (0, -.22, 1.66), (1.2, 1.9, .12), blk, .05, taper=('y+', .86, 1))
    box('hood', (0, -1.1, 1.22), (1.2, .12, .86), blk, .04, rot=(math.radians(9), 0, 0))
    box('rearwin', (0, -1.17, 1.36), (.6, .03, .3), glass, 0, rot=(math.radians(9), 0, 0))
    for x in (-.61, .61): box('curtain', (x, -.7, 1.2), (.03, .78, .8), blk, 0)
    # seats, handlebar, lights
    box('bench', (0, -.62, .86), (1.06, .5, .16), seat, .04); box('back', (0, -.9, 1.1), (1.06, .12, .5), seat, .04)
    box('driver', (0, .28, .78), (.5, .36, .14), seat, .04); box('dback', (0, .08, .98), (.5, .08, .4), seat, .03)
    cyl('bar', (0, .62, 1.0), .025, .62, chrome, 'x', 10); cyl('column', (0, .7, .86), .03, .34, chrome, 'z', 10)
    cyl('head', (0, 1.08, .78), .1, .08, lamp, 'y', 16); cyl('headrim', (0, 1.06, .78), .12, .06, chrome, 'y', 16)
    for x in (-.4, .4): cyl('ind', (x, .93, .72), .045, .05, yel, 'y', 10)
    for x in (-.5, .5): box('tail', (x, -1.18, .62), (.14, .04, .1), tail)
    box('plate', (0, -1.18, .46), (.34, .03, .12), yel); box('bumper', (0, -1.2, .3), (1.2, .06, .08), chrome, .02)
    # wheels and rear mudguards
    cyl('wf', (0, 1.02, .2), .2, .11, tyre); cyl('hf', (0, 1.02, .2), .09, .12, chrome)
    for x in (-.6, .6):
        cyl('wr', (x, -.72, .2), .2, .12, tyre); cyl('hr', (x * 1.04, -.72, .2), .09, .1, chrome)
        box('guard', (x, -.72, .42), (.16, .56, .06), red, .02)
else:
    bpy.ops.import_scene.gltf(filepath=src)

meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
for o in meshes:  # bake transforms
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if len(meshes) > 1: bpy.ops.object.join()
o = bpy.context.object; o.name = 'vehicle'
for x in list(bpy.context.scene.objects):
    if x is not o: bpy.data.objects.remove(x)
o.data.transform(Matrix.Rotation(math.radians(yaw), 4, 'Z'))
vs = [v.co for v in o.data.vertices]
mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs))); mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
s = 1 / max(mx - mn); c = (mn + mx) / 2
o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-c.x, -c.y, -mn.z)))
print('DIMS', [round(d * s, 3) for d in (mx - mn)], 'faces', len(o.data.polygons), 'mats', len(o.data.materials))
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_apply=True, export_yup=True, export_animations=False, export_image_format='JPEG', export_jpeg_quality=82)
# preview: from front-right above, plus top-down
import os
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.render.resolution_x = 500; sc.render.resolution_y = 380; sc.render.film_transparent = False
w = bpy.data.worlds.new('w'); sc.world = w
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 60
for tag, pos in (('a', (1.6, 1.5, 1.1)), ('t', (0, 0.001, 3.2))):
    cam.location = pos; d = Vector((0, 0, .15)) - Vector(pos); cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = png + '_' + tag + '.png'; bpy.ops.render.render(write_still=True)
