"""Project copies only. Exercise a particle paint and mask stroke on each imported model."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, exporter, path_curve as curves, path_surface, particle_styles as styles, particle_sim as sim, particle_render as raster,
                          region_paint, projection, spp_export, targets)


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def sample(surface):
    # Use a large face inside the first tile and stay strictly inside this mesh part.
    uv = surface.uv
    inside = (uv>=-1.e-5).all((1,2))&(uv<=1.00001).all((1,2))
    p,q,r = uv[:,0],uv[:,1],uv[:,2]
    u,v = q-p,r-p
    area = np.abs(u[:,0]*v[:,1]-u[:,1]*v[:,0])
    a,b,c = surface.co[:,0],surface.co[:,1],surface.co[:,2]
    area3 = curves.length(np.cross(b-a,c-a))
    use = inside&(area3>1.e-9)&(area>1.e-8)
    if not use.any():
        raise ValueError("No complete face in tile 1001")
    face = int((area*np.sqrt(area3)*use).argmax())
    sizes = curves.length(surface.co[face]-np.roll(surface.co[face],-1,axis=0))
    k = int(sizes.argmax())
    points = [curves.Point(face,tuple(np.roll(coords,k))) for coords in
              ((.70,.12,.18),(.32,.32,.36),(.12,.70,.18))]
    width = max(.0007,min(.1,float(sizes[k]*.32)))
    return points,width


def project(path,folder):
    ctx = bpy.context
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
    obj = ctx.active_object
    fixture = None
    edits = 0
    for slot,mat in enumerate(obj.data.materials):
        if not mat or not spp_export.available(mat):
            continue
        mat.spp_size = mat.spp_rebuild_size = "256"
        obj.active_material_index = slot
        surface = path_surface.capture(ctx)
        knots,width = sample(surface)
        domain = sim.Domain(surface)
        kind = ("SPLAT","VEIN","FIBER","DRIP")[slot%4]
        cfg = styles.settings(kind)
        mark = sim.Simulation(domain,cfg,1.,119).launch(knots[1])
        alpha = raster.coverage(domain,mark,256,cfg["softness"])
        assert np.isfinite(alpha).all() and 0<alpha.max()<=1.
        print("SET",slot,kind,len(surface.faces),float(alpha.sum()),flush=True)
        if fixture is None or alpha.sum()>fixture[0]:
            fixture = float(alpha.sum()),slot,alpha
        edits += 1
    assert edits and fixture[0]>.05
    _,slot,alpha = fixture
    obj.active_material_index = slot
    mat = obj.active_material
    uid = mat.spp_uid
    assert bpy.ops.spp.edit(action="PAINT")=={"FINISHED"}
    layer = graph.selected(mat)
    layer.name = "Particle test"
    region_paint.deposit(ctx,mat,region_paint.resolve(ctx,mat),alpha.copy(),
                         (.14,.6,.32),.85,"MIX",False,"Ink splatter")
    pixels = projection.rgba(layer.paint)
    assert pixels[:,:,3].any() and np.max(np.abs(pixels[:,:,3]-.85*alpha))<.005
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    targets.select(ctx,mat,mat.spp_index,"MASK",paint=False)
    region_paint.deposit(ctx,mat,region_paint.resolve(ctx,mat),alpha.copy(),
                         (0.,0.,0.),.5,"MIX",False,"Splatter mask")
    mask = projection.rgba(layer.mask)[:,:,0]
    assert np.max(np.abs(mask-(1.-.5*alpha)))<.005
    with exporter.baker(ctx,mat,256) as read:
        expected = read("color")
    scene = str(folder/"particles.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=scene)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=scene,load_ui=False)=={"FINISHED"}
    layer = graph.selected(ctx.active_object.active_material)
    assert np.allclose(pixels,projection.rgba(layer.paint))
    output = str(folder/"particles.spp")
    assert bpy.ops.export_scene.painter_spp(filepath=output,size="256",all_sets=True)=={"FINISHED"}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=output,size="256")=={"FINISHED"}
    obj = ctx.active_object
    obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_rebuild_size = "256"
    compare = projection.rgba(graph.get_image(mat,1))[:,:,:3]
    assert np.max(abs(compare-expected))<.005
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    row = mat.spp_layers[1]
    assert row.mask and row.paint
    assert np.max(abs(projection.rgba(row.mask)[:,:,0]-mask))<.005
    assert np.max(abs(projection.rgba(row.paint)-pixels))<.005
    return edits


addon.register()
assert bpy.app.background
args = sys.argv[sys.argv.index("--")+1:]
folders = [root/arg for arg in args] or [root/"samples"]
paths = [p for f in folders for p in (sorted(f.glob("*.spp")) if f.is_dir() else [f])]
seen = set()
count = 0
for path in paths:
    original = digest(path)
    if original in seen:
        continue
    print("PARTICLES",original.hex()[:12],flush=True)
    seen.add(original)
    with TemporaryDirectory(dir=root/"work") as temp:
        count += project(path,Path(temp))
    assert digest(path)==original
assert count
addon.unregister()
print("PASS particle paint and mask on",count,"texture sets across",len(seen),"unique projects")
