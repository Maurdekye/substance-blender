"""Plan safe output names and assemble packed texture channels at the target size."""
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import bpy
import numpy as np

from . import exporter, graph, mesh_maps, output_template as spec, padding, uv_tiles


# The template list inserts tangent normal after thickness. In project
# additionalMaps, height, bent normal and opacity follow without that slot.
MESH_IDS = {name:(code if code<6 else -1 if code==6 else code-1)
            for code,name in spec.MESH.items()}
LAYER_KEYS = {key for key,*_ in graph.CHANNEL_INFO}


@dataclass(frozen=True)
class Options:
    size: str = "AUTO"
    depth: str = "TEMPLATE"
    margin: int = 0
    color_space: bool = False
    mesh_detail: bool = True
    strict: bool = True
    scope: str = "ACTIVE"


@dataclass(frozen=True)
class Job:
    output: spec.Output
    name: Path
    bits: int
    dither: bool
    issues: tuple


@dataclass
class Set:
    mat: object
    size: int
    jobs: list

    @property
    def ready(self):
        return [job for job in self.jobs if not job.issues]


def sets(context,scope):
    obj = context.active_object
    mat = obj.active_material
    result = [mat]
    if scope=="PROJECT" and mat.spp_report:
        result.extend(m for m in bpy.data.materials if m.users and m.spp_ready and
                      m.spp_report==mat.spp_report and m!=mat)
    elif scope in ("OBJECT","PROJECT"):
        result.extend(s.material for s in obj.material_slots if s.material and s.material.spp_ready)
    return list(dict.fromkeys(result))


def mesh_inputs(mat):
    # The most recent bake wins if an artist has replaced an imported map.
    return {entry.usage:entry.image for entry in mat.spp_mesh_maps if entry.image}


def set_input(mat,key,image):
    entry = mat.spp_output_images.get(key)
    if not entry:
        entry = mat.spp_output_images.add()
        entry.name = key
    entry.image = image
    return entry


def assigned(mat,key):
    entry = mat.spp_output_images.get(key)
    return entry.image if entry else None


def missing(channel,mat,images):
    key = channel.source
    if key in MESH_IDS or key in spec.EXTRA:
        if assigned(mat,key):
            return ""
    if key in MESH_IDS and MESH_IDS[key] not in images:
        return channel.label
    if key=="mask":
        layer = graph.selected(mat)
        if not layer or not layer.mask:
            return "Selected mask"
    if key not in spec.SOURCES:
        return channel.label
    return ""


def prepare(context,mat,outputs,options):
    report = mat.spp_report
    filename = report.get("spp_file","") if report else ""
    project = Path(filename or bpy.data.filepath).stem or "Project"
    tiled = mat.get("spp_tile_count",0)>1 or uv_tiles.ATTR in mat
    mesh = context.active_object.name
    size = int(mat.spp_size if options.size=="AUTO" else options.size)
    if size not in (256,512,1024,2048,4096):
        raise ValueError("Choose a map size from 256 to 4096 px")
    entries = []
    names = set()
    inputs = mesh_inputs(mat)
    for output in outputs:
        label = mat.get("spp_set_base") or mat.spp_set or mat.name
        path = spec.filename(output,project=project,mesh=mesh,texture_set=label,
                             tiled=tiled,color_space=options.color_space,
                             udim=uv_tiles.number(uv_tiles.location(mat)))
        name = path.as_posix().casefold()
        if name in names or any(n.startswith(name+"/") or name.startswith(n+"/") for n in names):
            raise ValueError("Two template entries use the same name • "+path.name[:80])
        names.add(name)
        if options.depth=="TEMPLATE":
            bits,dither = output.bits,output.dither
        else:
            bits,dither = (16 if options.depth=="16" else 8),options.depth=="DITHER"
        issues = []
        if output.format!="png" and options.depth=="TEMPLATE":
            issues.append(output.format.upper()+" format")
        if bits not in (8,16):
            issues.append("Bit depth")
        issues.extend(missing(channel,mat,inputs) for channel in output.channels)
        entries.append(Job(output,path,bits,dither and bits==8,tuple(dict.fromkeys(filter(None,issues)))))
    return Set(mat,size,entries)


def validate(plans,strict):
    pending = sum(len(plan.jobs)-len(plan.ready) for plan in plans)
    if pending and strict:
        job = next(j for p in plans for j in p.jobs if j.issues)
        raise ValueError(job.name.name+" needs "+", ".join(job.issues)+". Resolve or skip missing outputs")
    if not any(plan.ready for plan in plans):
        raise ValueError("No complete outputs. Check the template inputs")
    return pending


def rows(a,step=96):
    for start in range(0,len(a),step):
        yield slice(start,start+step)


def srgb_to_linear(rgb):
    return np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)


def linear_to_srgb(rgb):
    return np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)


def tint(rgb,metal,key):
    result = np.empty_like(rgb)
    for section in rows(rgb):
        color = srgb_to_linear(np.clip(rgb[section],0,1))
        weight = np.clip(metal[section,:,None],0,1)
        if key=="specular":
            value = color*weight+.04*(1.-weight)
        elif key=="reflection":
            value = color*weight+(1.-weight)
        else:
            value = color*(1.-weight)
        result[section] = linear_to_srgb(value)
    return result


def detail(base,ink):
    """Reorient the layer normal over the tangent-space bake (OpenGL)."""
    out = np.empty_like(ink)
    for section in rows(ink):
        t = base[section,:,:3]*2-1
        t[:,:,2] += 1
        u = ink[section]*2-1
        u[:,:,:2] *= -1
        joined = t*(t*u).sum(axis=2,keepdims=True)/np.maximum(t[:,:,2:],1.e-6)-u
        length = np.linalg.norm(joined,axis=2,keepdims=True)
        out[section] = .5+.5*joined/np.maximum(length,1.e-6)
    return out


class Reader:
    """Share bakes across output slots, keeping a bounded cache for large textures."""
    def __init__(self,mat,bake,size,mix):
        self.bake = bake
        self.size = size
        self.mix = mix
        self.inputs = mesh_inputs(mat)
        self.assigned = {entry.name:entry.image for entry in mat.spp_output_images if entry.image}
        self.cache = OrderedDict()
        self.bytes = 0

    def get(self,key):
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        if key in ("zero","one"):
            return float(key=="one")
        value = self.convert(key)
        while self.cache and self.bytes+value.nbytes>192*1024*1024:
            self.bytes -= self.cache.popitem(last=False)[1].nbytes
        self.cache[key] = value
        self.bytes += value.nbytes
        return value

    def convert(self,key):
        if key in LAYER_KEYS or key=="mask":
            value = self.bake(key)
            if key=="height":
                value = value*.5+.5
            return value
        if key in self.assigned and (key in MESH_IDS or key in spec.EXTRA):
            pixels = mesh_maps.resized(self.assigned[key],self.size)
            return pixels.copy() if key in spec.EXTRA else (
                pixels[:,:,:3].copy() if key in spec.RGB else pixels[:,:,0].copy())
        if key in MESH_IDS:
            pixels = mesh_maps.resized(self.inputs[MESH_IDS[key]],self.size)
            return pixels[:,:,:3].copy() if key in spec.RGB else pixels[:,:,0].copy()
        if key in ("dx","gl","normal_dx"):
            normal = self.get("normal")
            if self.mix and key!="normal_dx" and (-1 in self.inputs or "baked_normal" in self.assigned):
                normal = detail(self.get("baked_normal"),normal)
            elif key=="gl":
                return normal
            else:
                normal = normal.copy()
            if key!="gl":
                normal[:,:,1] = 1.-normal[:,:,1]
            return normal
        if key=="mixed_ao":
            value = self.get("ao")
            if self.mix and (1 in self.inputs or "mesh_ao" in self.assigned):
                value = value*self.get("mesh_ao")
            return value
        if key in ("gloss","gloss2","legacy_gloss"):
            gloss = 1.-self.get("rough")
            return gloss*gloss if key=="gloss2" else gloss
        if key=="legacy_diffuse":
            return self.get("color")
        if key in ("diffuse","specular","reflection"):
            return tint(self.get("color"),self.get("metal"),key)
        if key=="inverse_ior":
            return 1./(1.4+98.6*self.get("metal"))
        if key=="f0":
            return .04+.96*self.get("metal")
        raise ValueError("Missing texture input "+key)

    def assemble(self,output):
        shape = (self.size,self.size,len(output.channels))
        result = np.empty(shape,np.float32)
        for key in dict.fromkeys(c.source for c in output.channels):
            source = self.get(key)
            for i,ch in enumerate(output.channels):
                if ch.source!=key:
                    continue
                if np.ndim(source)<3:
                    result[:,:,i] = source
                elif ch.component==4:
                    result[:,:,i] = source[:,:,:3]@np.array([.2126,.7152,.0722],np.float32)
                elif ch.component>=source.shape[2]:
                    result[:,:,i] = 1.
                else:
                    result[:,:,i] = source[:,:,ch.component]
            del source
        return result[:,:,0] if len(output.channels)==1 else result


def write_set(context,plan,folder,options,step=None):
    mat,size = plan.mat,plan.size
    if not plan.ready:
        return None
    mapping = (padding.border(padding.coverage(context.scene,mat,size),options.margin)
               if options.margin else ())
    dest = exporter.fresh_folder(folder,mat.spp_set or mat.name)
    made = {dest}
    with exporter.baker(context,mat,size) as bake:
        reader = Reader(mat,bake,size,options.mesh_detail)
        for job in plan.ready:
            path = dest
            for part in job.name.parts[:-1]:
                path = path/part
                if path not in made:
                    path.mkdir()
                    made.add(path)
                elif not path.is_dir() or path.is_symlink():
                    raise ValueError("Output folder changed while exporting")
            if not path.resolve().is_relative_to(dest.resolve()):
                raise ValueError("Output left the new texture folder")
            data = padding.apply(reader.assemble(job.output),mapping)
            exporter.write_png(path/job.name.name,data,job.bits,job.output.srgb,dither=job.dither)
            del data
            if step:
                step()
    return dest


def export_batch(context,directory,outputs,options):
    folder = Path(bpy.path.abspath(directory))
    if not directory or not folder.is_dir():
        raise ValueError("Choose an existing output folder")
    plans = [prepare(context,m,outputs,options) for m in sets(context,options.scope)]
    pending = validate(plans,options.strict)
    count = sum(len(p.ready) for p in plans)
    progress = context.window_manager
    done = 0

    def step():
        nonlocal done
        done += 1
        progress.progress_update(done)

    progress.progress_begin(0,count)
    try:
        dest = [target for plan in plans if (target:=write_set(context,plan,folder,options,step))]
    finally:
        progress.progress_end()
    return dest,done,pending
