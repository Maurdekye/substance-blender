"""Sample original cache texels and verify the resulting Blender image buffers."""
from hashlib import sha256
from pathlib import Path
from math import acos,cos,hypot,sin
import sys

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection


def digest(path):
    result = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda:handle.read(2**20),b""):
            result.update(block)
    return result.digest()


def normal(value,directx):
    # Independent scalar calculation. Remove premultiplication before
    # reconstructing the tangent vector, then attenuate its tilt.
    rx,ry,rz,weight = value
    if weight==0 or max(abs(rx),abs(ry),abs(rz))==0:
        return .5,.5,1.
    if weight<1:
        x,y,z = rx*2/weight-1.,ry*2/weight-1.,max(.001,rz*2/weight-1.)
        angle = acos(min(1.,z/hypot(x,y,z)))*weight
        length = hypot(x,y)
        scale = sin(angle)/length if length>0 else 0.
        rx,ry,rz = .5+.5*scale*x,.5+.5*scale*y,.5+.5*cos(angle)
    return rx,1.-ry if directx else ry,rz


def color(data,flag,encoded):
    source = data[:,:,:3]
    if encoded:
        source = np.where(source>.04045,((source+.055)/1.055)**2.4,source/12.92)
    values = source.mean(axis=(0,1))
    if flag==1:
        values += .5*(1.-data[:,:,3].mean())
    if encoded:
        return [1.055*min(1.,x)**(1./2.4)-.055 if x>.0031308 else x*12.92 for x in values]
    return values


def spots(data,step,maximum):
    height,width = data.shape[:2]
    # Spread the checks over each map and include actual transitional values.
    checks = {(j,i) for j in np.linspace(0,height//step-1,9,dtype=int)
                    for i in np.linspace(0,width//step-1,9,dtype=int)}
    partial = False
    for y in range(0,height,128):
        stripe = data[y:y+128,:,3]
        sample = (stripe>0)&(stripe<maximum)
        if sample.any():
            partial = True
            for mask in (sample,sample[:,::-1]):
                j,i = divmod(int(mask.argmax()),width)
                checks.add(((j+y)//step,(i if mask is sample else width-1-i)//step))
    return partial,checks


def verify(name,flag,data,cap,directx,**opts):
    global count,total,partial,worst
    image = convert(name,flag,data,cap,directx,**opts)
    if flag not in (1,16,4194304):
        return image
    assert opts.get("format_id")
    encoded = opts["format_id"]==35907
    step = (max(data.shape[:2])+cap-1)//cap
    maximum = np.iinfo(data.dtype).max if data.dtype.kind=="u" else 1.
    actual = projection.rgba(image)
    assert np.isfinite(actual).all() and (actual[:,:,3]==1.).all()
    covered,checks = spots(data,step,maximum)
    partial += int(covered)
    count += 1
    for j,i in checks:
        texel = data[j*step:(j+1)*step,i*step:(i+1)*step].astype(np.float64)/maximum
        rgb = (normal(texel.mean(axis=(0,1)),directx) if flag==4194304 else color(texel,flag,encoded))
        error = float(np.abs(actual[j,i,:3]-rgb).max())
        assert error<=(.0001 if image.is_float else .501/255.),(flag,opts,j,i,error,rgb,actual[j,i])
        worst = max(worst,error)
    total += len(checks)
    return image


addon.register()
convert = graph.convert
graph.convert = verify
seen = set()
count = total = partial = sets = 0
worst = 0.
try:
    args = sys.argv[sys.argv.index("--")+1:] or ["samples"]
    for folder in args:
        for path in sorted((root/folder).glob("*.spp")):
            key = digest(path)
            if key in seen:
                continue
            print("Checking project",len(seen)+1,flush=True)
            seen.add(key)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            assert bpy.ops.import_scene.painter_spp(filepath=str(path),size="256")=={"FINISHED"}
            materials = bpy.context.active_object.data.materials
            assert materials and all(m.get("spp_shader_defaults") for m in materials)
            sets += len(materials)
            assert digest(path)==key
    assert seen
finally:
    graph.convert = convert
    addon.unregister()
print("PASS",count,"maps,",partial,"with partial coverage,",total,"samples in",sets,
      "sets across",len(seen),"projects. Largest component error",worst)
