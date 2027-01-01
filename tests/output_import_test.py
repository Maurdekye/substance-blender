"""Export layered, mesh and extra input maps from each distinct local project."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph, output_maps as maps, output_template as spec, output_ui as ui
from io_scene_spp import projection
import OpenImageIO as oiio


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):
            h.update(block)
    return h.digest()


def compare(path,expected,limit=.0042):
    f = oiio.ImageInput.open(str(path))
    assert f is not None
    actual = f.read_image(format=oiio.FLOAT)[::-1]
    f.close()
    if actual.ndim==2:
        actual = actual[:,:,None]
    target = np.clip(expected,0,1)
    error = abs(actual-target)
    assert error.max()<=limit,(path.name,float(error.mean()),float(error.max()))


def exercise(path,folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256",maps="256")=={"FINISHED"}
    ctx = bpy.context
    template = folder/"Channels.spexp"
    fixed = [spec.Output("$textureSet_Color",spec.rgb("color")),
             spec.Output("$textureSet_Packed",spec.gray("metal")+spec.gray("gloss")+spec.gray("rough"),16)]
    spec.save(template,fixed)
    assert bpy.ops.spp.load_output(filepath=str(template))=={"FINISHED"}
    settings = ctx.scene.spp_output
    settings.scope = "PROJECT"
    settings.directory = str(folder)
    settings.margin = 0
    settings.size = "256"
    all_sets = maps.sets(ctx,settings.scope)
    assert bpy.ops.spp.output_turn(field="SET",index=len(all_sets))=={"FINISHED"}
    assert ui.view_material(ctx)==all_sets[-1]
    for i,mat in enumerate(all_sets):
        layer = graph.add_layer(mat,"Sample tint")
        layer.color = (.17,.35,.69)
        layer.use_rough = True
        layer.rough = .29
        layer.use_metal = True
        layer.metal = .57
    scene = str(folder/"Scenes.blend")
    assert bpy.ops.wm.save_as_mainfile(filepath=scene)=={"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=scene,load_ui=False)=={"FINISHED"}
    settings = ctx.scene.spp_output
    dests,count,skip = maps.export_batch(ctx,str(folder),ui.outputs(settings),ui.options(settings))
    assert count==2*len(all_sets) and skip==0
    extra = baked = 0
    for dest,mat in zip(dests,maps.sets(ctx,"PROJECT")):
        options = ui.options(settings)
        plan = maps.prepare(ctx,mat,fixed,options)
        compare(dest/plan.jobs[0].name,maps.linear_to_srgb(np.asarray((.17,.35,.69))))
        compare(dest/plan.jobs[1].name,np.asarray((.57,.71,.29)),.0002)
        tests = []
        expected = []
        for key in ("baked_height","bent_normal","baked_alpha"):
            image = maps.mesh_inputs(mat).get(maps.MESH_IDS[key])
            if not image:
                continue
            assert image.packed_file
            tests.append(spec.Output(key,spec.rgb(key) if key=="bent_normal" else spec.gray(key)))
            source = projection.rgba(image)
            expected.append(source[:,:,:3] if key=="bent_normal" else source[:,:,:1])
            baked += 1
        for item in mat.spp_output_images:
            assert item.image and item.image.packed_file
            tests.append(spec.Output("Extra_"+item.name,spec.rgb(item.name),16))
            expected.append(projection.rgba(item.image)[:,:,:3])
            extra += 1
        if tests:
            plan = maps.prepare(ctx,mat,tests,options)
            assert len(plan.ready)==len(tests)
            directory = maps.write_set(ctx,plan,folder,options)
            for job,source in zip(plan.ready,expected):
                # Nearest-neighbor lookup matches a material's source pixels.
                h,w = source.shape[:2]
                iy = ((np.arange(256)+.5)*h/256).astype(int)
                ix = ((np.arange(256)+.5)*w/256).astype(int)
                compare(directory/job.name,source[iy[:,None],ix])
    return len(all_sets),extra,baked


addon.register()
args = sys.argv[sys.argv.index("--")+1:]
dirs = [root/s for s in args] or [root/"samples/blue.spp"]
files = [p for d in dirs for p in (sorted(d.glob("*.spp")) if d.is_dir() else [d])]
seen = set()
totals = np.zeros(3,dtype=int)
for file in files:
    token = digest(file)
    if token in seen:
        continue
    seen.add(token)
    print("OUTPUT",token.hex()[:12],flush=True)
    with TemporaryDirectory(dir=root/"work") as temp:
        totals += exercise(file,Path(temp))
    assert digest(file)==token
addon.unregister()
assert seen
print("PASS output templates",len(seen),"projects, sets / extra channels / additional mesh maps",totals.tolist())
