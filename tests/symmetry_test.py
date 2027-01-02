"""3D plane sections, shared mirror axes, evaluated geometry and native flags."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import mirror_guide,region_mesh,symmetry,particle_styles as styles
from io_scene_spp import particle_sim as sim, particle_render as raster, path_surface as surfaces

ctx = bpy.context
addon.register()

# Full crossing, a vertex exactly on the plane, one shared edge, an isolated
# point, a fully coplanar triangle and a triangle on just one side.
points = np.array([[-1,0,0],[1,0,0],[1,2,0],[0,3,0],[0,4,0],[0,5,0],[1,7,0]],np.float32)
tri = np.array([[0,1,2],[0,1,3],[3,4,2],[4,3,0],[3,1,2],[3,4,5],[1,2,6]],np.int32)
for axis in range(3):
    xyz = np.roll(points,axis,axis=1)
    seg = symmetry.section(xyz,tri,axis).reshape(-1,2,3)
    assert len(seg)==3 and np.all(seg[:,:,axis]==0)
    uv = np.sort(seg[:,:,(axis+1)%3],axis=1)
    assert sorted(uv.tolist())==[[0,1],[0,3],[3,4]],uv
    face = symmetry.corners(xyz.min(axis=0),xyz.max(axis=0),axis)
    assert np.all(face[:,axis]==0) and np.all(np.ptp(face,axis=0)[[i for i in range(3) if i!=axis]]>0.)
    assert not symmetry.section(xyz,tri[4:],axis).size

# Geometry split across the three local axes. Only locations with an actual
# counterpart can be mirrored. A missing intermediate panel must not prevent
# a diagonal counterpart from being selected.
def panels(order):
    mesh = bpy.data.meshes.new("Symmetry panels")
    verts,faces = [],[]
    for sign in order:
        base = len(verts)
        verts.extend([tuple(np.array(p)*sign) for p in ((.3,.6,.5),(.7,.6,.5),(.7,.9,.5),(.3,.9,.5))])
        faces.append(tuple(range(base,base+4)))
    mesh.from_pydata(verts,[],faces)
    mesh.uv_layers.new()
    return region_mesh.Mesh(mesh,0)

order = [(1,1,1),*symmetry.reflections("XYZ")]
assert len(set(order))==8
data = panels(order)
source = data.expand([0],"POLYGON")
assert len(source)==2
for axes in ("","X","Y","Z","XY","YZ","XZ","XYZ"):
    ids = data.symmetric(source,"POLYGON",axes)
    expected = {0}|{order.index(v) for v in symmetry.reflections(axes)}
    assert len(ids)==2*len(expected)
    assert set(data.faces[ids])==expected
assert len(data.reflected)==7
small = panels([(1,1,1),(-1,-1,1)])
assert len(small.symmetric(source,"POLYGON","X"))==2
assert len(small.symmetric(source,"POLYGON","XY"))==4

# Mirroring is around the object origin even under rotation and nonuniform scale.
matrix = np.array([[0.,0.,1.,.3],[1.2,0.,0.,-3.],[0.,1.1,0.,-.8],[0.,0.,0.,1.]])
pts = [(x,y,0.) for y in (-.5,.5) for x in (-.5,.5)]
faces = np.array([(0,1,3),(0,3,2)])
mesh = surfaces.Surface(pts,faces,np.asarray(pts)[faces,:2]+.5,[0,1],matrix)
dom = sim.Domain(mesh)
cfg = styles.settings("DRIP")
pos = mesh.uv_point((.21,.65))
mark = sim.Simulation(dom,cfg,.8,956).launch(pos)
four = sim.mirrored(dom,mark,"XY")
assert len(four)==4*len(mark)
ink = raster.cpu(dom,four,(640,384),cfg["softness"])
assert ink[:192,:320].any() and np.max(abs(ink-ink[:,::-1]))<.0001
assert np.max(abs(ink-ink[::-1]))<.0001

obj = ctx.active_object
obj.location = (3.,-1.,2.)
obj.scale = (.72,1.3,2.)
ctx.view_layer.update()
for axis in "XY":
    assert bpy.ops.spp.symmetry(action=axis)=={"FINISHED"}
assert symmetry.active(ctx)=="XY"
cube = obj.evaluated_get(ctx.evaluated_depsgraph_get())
shapes = mirror_guide.build(cube,"XY")
assert len(shapes)==2
assert shapes is mirror_guide.build(cube,"XY")
for k,(_,face,lines) in enumerate(shapes):
    assert np.all(lines[:,k]==0)
    assert abs(np.linalg.norm(lines[::2]-lines[1::2],axis=1).sum()-8)<.0001
assert symmetry.option(ctx,"section")
assert bpy.ops.spp.symmetry(action="section")=={"FINISHED"}
assert not symmetry.option(ctx,"section")
assert bpy.ops.spp.symmetry(action="TOGGLE")=={"FINISHED"}
assert symmetry.active(ctx)==""
with TemporaryDirectory(dir=root/"work") as folder:
    out = str(Path(folder)/"Mirror.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out)
    bpy.ops.wm.open_mainfile(filepath=out)
    assert symmetry.remembered(ctx)=="XY" and symmetry.active(ctx)==""
    assert not symmetry.option(ctx,"section")
    assert bpy.ops.spp.symmetry(action="TOGGLE")=={"FINISHED"}
    assert symmetry.active(ctx)=="XY"
    bpy.ops.mesh.primitive_plane_add()
    assert symmetry.remembered(ctx)=="X" and symmetry.active(ctx)==""
    assert bpy.ops.spp.symmetry(action="TOGGLE")=={"FINISHED"}
    assert symmetry.active(ctx)=="X"
addon.unregister()
print("PASS mirror axes, particles, fill, missing matches, sections, saved options and mesh switching")
