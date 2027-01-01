"""Project copies only. Draw on every first-tile mesh, save and reopen one path per file."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import (graph, exporter, path_curve as curves, path_surface, path_layers as painter,
                          projection, spp_bridge, spp_export, targets)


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
    edits = 0
    chosen = None
    for slot,mat in enumerate(obj.data.materials):
        if not mat or not spp_export.available(mat):
            continue
        mat.spp_size = mat.spp_rebuild_size = "256"
        obj.active_material_index = slot
        start = perf_counter()
        surface = path_surface.capture(ctx)
        pts,width = sample(surface)
        style = dict(source="SOLID",width=width,color=(.288,.061,.591),pressure_width=True)
        pts[0].pressure = .4
        assert not painter.commit(ctx,surface,pts,style)
        layer = graph.selected(mat)
        assert painter.unchanged(layer,False)
        coverage = spp_bridge.mask_values(layer)
        assert coverage.max()>0
        if coverage.max()<.25:
            # A sub-texel stroke may not cover a whole pixel. Compare total
            # coverage to an independent pass at eight times the resolution.
            from io_scene_spp import path_raster
            reference = path_raster.rasterize(surface,curves.build(surface,pts,step=max(.002,min(.012,width*.35))),
                                               2048,painter.checked(style))
            total = float(reference.sum())/64.
            error = abs(float(coverage.sum())-total)
            print("SUBPIXEL",slot,coverage.max(),coverage.sum(),total,flush=True)
            assert total>0 and error<max(.008,total*.08)
        assert painter.load_path(mat,surface)[0]==pts
        edits += 1
        if not chosen or coverage.sum()>chosen[0]:
            chosen = float(coverage.sum()),slot
        print("SET",slot,len(surface.co),round(perf_counter()-start,3),int(coverage.sum()),flush=True)
    assert edits
    obj.active_material_index = chosen[1]
    mat = obj.active_material
    uid = mat.spp_uid
    surface = path_surface.capture(ctx)
    pts,width = sample(surface)
    assert bpy.ops.spp.edit(action="MASK_WHITE")=={"FINISHED"}
    targets.select(ctx,mat,mat.spp_index,"MASK",paint=False)
    assert not painter.commit(ctx,surface,pts,dict(source="SOLID",width=.4*width,reveal=False))
    assert painter.on_mask(mat)
    layer = graph.selected(mat)
    mask = spp_bridge.mask_values(layer)
    assert mask.sum()<chosen[0] and mask.max()>.02,(chosen,float(mask.sum()))
    with exporter.baker(ctx,mat,256) as read:
        expected = read("color")
    scene = str(folder/"scene.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=scene)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=scene,load_ui=False)=={"FINISHED"}
    mat = ctx.active_object.active_material
    assert mat.spp_uid==uid
    layer = graph.selected(mat)
    assert painter.unchanged(layer,False) and painter.unchanged(layer.masks[0],True)
    assert np.allclose(mask,spp_bridge.mask_values(layer))
    output = str(folder/"paths.spp")
    assert bpy.ops.export_scene.painter_spp(filepath=output,size="256",all_sets=True)=={"FINISHED"}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=output,size="256")=={"FINISHED"}
    obj = ctx.active_object
    imported = [m for m in obj.data.materials if m and len(m.spp_source) and
                m.spp_source[0].name.startswith("Path • Line")]
    assert len(imported)==edits,(len(imported),edits)
    obj.active_material_index = next(i for i,m in enumerate(obj.data.materials) if m.spp_uid==uid)
    mat = obj.active_material
    mat.spp_rebuild_size = "256"
    pixels = projection.rgba(graph.get_image(mat,1))[:,:,:3]
    assert np.max(abs(pixels-expected))<.005
    assert bpy.ops.spp.rebuild_stack()=={"FINISHED"}
    row = mat.spp_layers[1]
    assert row.mask and not row.paint
    assert np.max(abs(projection.rgba(row.mask)[:,:,0]-mask))<.005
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
    print("PATHS",original.hex()[:12],flush=True)
    seen.add(original)
    with TemporaryDirectory(dir=root/"work") as temp:
        count += project(path,Path(temp))
    assert digest(path)==original
assert count
addon.unregister()
print("PASS paths on",count,"texture sets across",len(seen),"unique projects")
