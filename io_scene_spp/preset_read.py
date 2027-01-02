"""Read a local Painter tool preset. Never evaluate scripts or linked URLs."""
from dataclasses import dataclass
from hashlib import sha256
import math
from pathlib import Path
import re
import struct

import numpy as np

from .archive import open_project
from .document import Document
from . import images


class Unsupported(ValueError):
    """A recognized tool that needs a different brush engine."""


class Record(Document):
    def parse(self,expected="DataToolPreset"):
        if self.number()!=0x1b7c2fdd:
            raise ValueError("Unknown preset signature")
        self.version = self.number()
        self.budget = 120000
        if self.version==1:
            self.pos = 20
        elif self.version==0:
            self.pos = 12
            if self.byte()!=18:
                raise ValueError("Missing preset record")
        else:
            raise ValueError("Unknown preset encoding")
        data = self.value(18,0)
        if not data or data.get("_class")!=expected or self.pos!=len(self.data):
            raise ValueError("Expected a complete "+expected+" record")
        return data


def document(archive,root,expected="DataToolPreset"):
    names = sorted(((int(m[1] or 0),name) for name in root
                    if (m:=re.fullmatch(r"preset(?:_(\d{1,3}))?\.bin",name))),reverse=True)
    if not names:
        raise ValueError("No Painter preset data")
    if len(names)>16:
        raise ValueError("Too many preset versions")
    errors = []
    for _,name in names:
        raw = archive.dataset(root[name],16*1024*1024)
        try:
            return Record(raw).parse(expected),sha256(raw).hexdigest()
        except (IndexError,KeyError,TypeError,ValueError,struct.error) as exc:
            errors.append(str(exc))
    raise ValueError("Unreadable preset • "+errors[0][:90])


def number(value,default=0.,lo=0.,hi=1.):
    v = float(default if value is None else value)
    if not math.isfinite(v):
        raise ValueError("Non-finite brush property")
    return min(hi,max(lo,v))


def get(source):
    if not isinstance(source,dict):
        return "",{}
    if source.get("_class")=="DataSourceProcedural":
        data = source.get("procedural") or {}
        url = data.get("urlToSbsRes","").partition("?")[0]
        tweaks = {t["identifier"]:t["value"] for t in data.get("tweaks",())
                  if isinstance(t,dict) and "identifier" in t and "value" in t}
        return url.rsplit("/",1)[-1],tweaks
    return source.get("_class",""),{}


@dataclass
class Brush:
    name: str
    token: str
    kind: str
    tool: str
    shape: str
    parameters: dict
    settings: dict
    bitmap: object = None
    material: str = ""
    stencil: object = None
    particles: object = None

    def tip(self,side):
        from . import preset_shapes
        if self.particles:
            from . import particle_shelf
            return particle_shelf.card(self.particles,side)
        if self.shape=="DataSourceText":
            from . import letters
            return letters.square(letters.raster(**self.parameters,side=side),side)
        if self.bitmap is not None:
            return self.bitmap
        return preset_shapes.generate(self.shape,self.parameters,side)


def raster(archive,root,source,side):
    key = images.resource(source)
    if not key or "resources" not in root:
        raise ValueError("Brush needs an embedded image")
    resources = archive.group(root["resources"])
    if key not in resources:
        raise ValueError("Missing embedded tip image")
    data = images.read(archive,resources,key)
    rgba = images.decode(data,side)
    alpha = rgba[:,:,3]
    gray = (rgba[:,:,:3]@np.array([.2126,.7152,.0722],np.float32))*alpha
    if gray.max()<=.001 and alpha.min()<.99:
        gray = alpha
    if gray.max()<=.001:
        raise ValueError("Tip bitmap is empty")
    return np.clip(gray,0.,1.).astype("f")


def read(path,side=256):
    """Return the most recent readable record and its local paint settings."""
    if side not in (128,256,512,1024):
        raise ValueError("Choose 128, 256, 512 or 1024 px tips")
    path = Path(path)
    if path.suffix.lower()!=".sppr" or not path.is_file():
        raise ValueError("Choose a local .sppr brush or tool preset")
    with open_project(path) as archive:
        root = archive.group(archive.root)
        data,token = document(archive,root)
        action = data["preset"]
        if action["_class"]=="DataActionFill":
            from . import material_preset
            return material_preset.read(path,token,action)
        if action["_class"] not in {"DataActionPaint","DataActionSmudge"}:
            raise Unsupported("Unknown preset tool")
        brush = action["brush"]
        emitter = brush.get("stampsEmitter") or {}
        ribbon = brush.get("_class")=="DataBrushRibbon"
        kind = {"DataEmitterStroke":"STAMP","DataEmitterStroke3D":"SURFACE",
                "DataEmitterPhysics":"PARTICLES"}.get(emitter.get("_class"))
        if ribbon:
            kind = "RIBBON"
        if not kind:
            raise Unsupported("Unknown brush type")
        tip = next(iter(images.sources(action,"sourceTransparent")),None)
        shape,params = get(tip)
        color = next(iter(images.sources(action,"sourceColor")),None)
        material,material_params = get(color)
        if material.startswith("DataSource"):
            material = ""
        if not shape or shape=="DataSourceUniform":
            shape,params = (material,material_params) if material else ("RoundBrush",{})
        if shape=="DataSourceText":
            value = tip.get("text")
            if not isinstance(value,str) or not value.strip() or len(value)>256:
                raise Unsupported("Empty or oversized text")
            params = {"value":value,"align":{0:"LEFT",1:"CENTER",2:"RIGHT"}.get(
                       tip.get("horizontalAlignment"),"CENTER"),
                      "spacing":number(tip.get("lineSpacing"),1.2,.9,2.)}
        bitmap = raster(archive,root,tip,side) if shape=="DataSourceBitmap" else None
        stencil = next(iter(images.sources(action,"sourceStencil")),None)
        screen = None
        if stencil and stencil.get("_class")=="DataSourceBitmap":
            screen = raster(archive,root,stencil,max(side,512))
        angle = number(emitter.get("rotation"),0.,-math.tau*100,math.tau*100)
        config = dict(
            width=number(brush.get("width" if ribbon else "brushSize"),.1,.0001,10.),
            space=int(brush.get("brushSizeSpace",1)),
            flow=number(brush.get("flow"),1.),
            opacity=number(action.get("opacity"),1.),
            spacing=number(emitter.get("spacing"),.7 if ribbon else .1,.01,10.),
            rotation=angle%math.tau,
            follow=ribbon or bool(emitter.get("followPath")),
            angle_jitter=number(emitter.get("rotationJitter"),0.,0.,math.tau),
            scatter=number(emitter.get("positionJitter"),0.,0.,2.),
            size_jitter=number(brush.get("brushSizeJitter")),
            flow_jitter=number(brush.get("flowJitter")),
            pressure_size=bool(emitter.get("pressureSizeEnabled")),
            pressure_flow=bool(emitter.get("pressureFlowEnabled")),
            min_size=number(emitter.get("pressureSizeMinimum")),
            min_flow=number(emitter.get("pressureFlowMinimum")),
            alignment=int(brush.get("alignment",0)),
            cull=bool(brush.get("cullingEnabled")),
            cull_angle=number(brush.get("cullingAngle"),.5),
            has_stencil=bool(stencil))
        tool = "SMEAR" if action["_class"]=="DataActionSmudge" else "DRAW"
        particles = None
        if kind=="PARTICLES":
            from . import particle_styles
            particles = particle_styles.preset(emitter,brush,params,config["flow"]*config["opacity"])
        return Brush(path.stem,token,kind,tool,shape,params,config,bitmap,material,screen,particles)
