"""Read local Painter output templates as inert data. Never interpret paths as commands."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import struct

from .preset_read import Record


LIMIT = 1024*1024
# Numeric meanings inferred from output labels and known channel flags.
INPUTS = {0:"color",1:"height",2:"specular",3:"alpha",4:"glow",6:"gloss",
          7:"rough",8:"anisotropy",9:"angle",10:"transmission",13:"metal",
          22:"normal",23:"ao",24:"diffuse",25:"spec_level",27:"scattering"}
CONVERSIONS = {"Normal_OpenGL":"gl", "Normal_DirectX":"dx", "AO_Mixed":"mixed_ao",
               "Glossiness":"gloss", "Glossiness2":"gloss2", "Diffuse":"diffuse",
               "Specular":"specular", "reflection":"reflection",
               "Unity4Diff":"legacy_diffuse","Unity4Gloss":"legacy_gloss",
               "f0":"f0","1/ior":"inverse_ior"}
MESH = {0:"id",1:"mesh_ao",2:"curvature",3:"world",4:"position",5:"thickness",
        6:"baked_normal",7:"baked_height",8:"bent_normal",9:"baked_alpha"}
RGB = {"color","glow","normal","normal_dx","gl","dx","diffuse","legacy_diffuse","specular",
       "reflection","world","position","id","baked_normal","bent_normal","transmission"}
COLOR = {"color","glow","diffuse","specular","legacy_diffuse","reflection"}
ESTIMATED = {"diffuse","specular","legacy_diffuse","legacy_gloss","reflection","gl","dx",
             "inverse_ior","f0","mixed_ao"}
SOURCES = set(MESH.values())|ESTIMATED|{"zero","one","color","rough","metal","alpha","height",
                                        "glow","normal","normal_dx","ao","gloss","gloss2","mask"}
LABELS = {"color":"Base color", "rough":"Roughness", "metal":"Metallic", "alpha":"Opacity",
          "glow":"Emissive","ao":"AO","mixed_ao":"Mixed AO","gl":"Normal OpenGL",
          "dx":"Normal DirectX","normal_dx":"Normal DirectX","id":"ID","mesh_ao":"Mesh AO","world":"World normals",
          "baked_normal":"Baked normal", "gloss":"Glossiness", "gloss2":"Glossiness squared",
          "zero":"Black", "one":"White","spec_level":"Specular level",
          "legacy_diffuse":"Legacy diffuse", "legacy_gloss":"Legacy gloss",
          "angle":"Anisotropy angle", "anisotropy":"Anisotropy level","baked_alpha":"Baked opacity",
          "spec_level":"Specular level","bent_normal":"Bent normals","inverse_ior":"Inverse IOR"}
EXTRA = {"anisotropy","angle","transmission","spec_level","scattering"} | {
    "input_"+str(i) for i in range(128) if i not in INPUTS}
LABELS.update({"input_"+str(i):"User "+str(i-64) for i in range(64,96)})


@dataclass(frozen=True)
class Channel:
    source: str
    component: int = 4
    kind: int = -1

    @property
    def label(self):
        key = self.source
        return LABELS.get(key,key.replace("_"," ").capitalize())


@dataclass(frozen=True)
class Output:
    path: str
    channels: tuple
    bits: int = 8
    dither: bool = False
    format: str = "png"

    @property
    def srgb(self):
        return (len(self.channels)>=3 and
                all(c.source in COLOR and c.component==i for i,c in enumerate(self.channels[:3])))

    @property
    def estimated(self):
        return any(c.source in ESTIMATED for c in self.channels)

    @property
    def layout(self):
        return {1:"Gray",3:"RGB",4:"RGBA"}[len(self.channels)]

    @property
    def input_names(self):
        return " · ".join(dict.fromkeys(c.label for c in self.channels))


def source_id(item):
    """mapId contains a serialized uint or a UTF-16BE name in a byte string."""
    kind = item["mapIdType"]
    if kind==0:
        return "zero"
    raw = item["mapId"].encode("latin-1")
    if len(raw)<9 or raw[4]!=0:
        raise ValueError("Invalid map identifier")
    typ,number = struct.unpack(">IxI",raw[:9])
    if kind in (1,3) and typ==3 and len(raw)==9:
        return (INPUTS if kind==1 else MESH).get(number,("input_" if kind==1 else "mesh_")+str(number))
    if kind==2 and typ==10 and number==len(raw)-9 and 0<number<=256:
        name = raw[9:].decode("utf-16-be")
        return CONVERSIONS.get(name,"conversion_"+re.sub(r"\W+","_",name)[:50])
    raise ValueError("Unknown output map identifier")


def channel(item):
    component = item["channelSrc"]
    if item["_class"]!="DataExportChannel" or type(component)!=int or component not in range(5):
        raise ValueError("Invalid export channel")
    return Channel(source_id(item),component,int(item['mapIdType']))


def read(data):
    if not 20<=len(data)<=LIMIT:
        raise ValueError("Output template is too short or larger than 1 MiB")
    try:
        record = Record(data).parse("DataExportPreset")
        maps = record.get("maps")
        if not isinstance(maps,list) or not 1<=len(maps)<=128:
            raise ValueError("Expected between 1 and 128 outputs")
        outputs = []
        for item in maps:
            if item["_class"]!="DataExportMap" or len(item["channels"]) not in (1,3,4):
                raise ValueError("Expected a gray, RGB or RGBA map")
            path = item["path"]
            if not isinstance(path,str) or not 0<len(path)<=512:
                raise ValueError("Invalid output name")
            filetype = item["fileformat"].lower()
            if not re.fullmatch("[a-z0-9]{1,12}",filetype):
                raise ValueError("Invalid output format")
            depth = item["bitdepth"]
            bits = {0:8,1:16}.get(depth,0)
            channels = tuple(channel(c) for c in item["channels"])
            outputs.append(Output(path,channels,bits,bool(item["dithering"]),filetype))
        return tuple(outputs)
    except (KeyError,TypeError,AttributeError,IndexError,OverflowError,struct.error,UnicodeError) as exc:
        raise ValueError("Invalid output template data") from exc


def load(path):
    path = Path(path)
    if path.suffix.lower()!=".spexp" or not path.is_file():
        raise ValueError("Choose a local .spexp file")
    with path.open("rb") as handle:
        data = handle.read(LIMIT+1)
    return data,read(data)


@lru_cache(maxsize=8)
def stored(encoded):
    if not isinstance(encoded,str) or len(encoded)>LIMIT*2:
        raise ValueError("Invalid stored output template")
    return read(bytes.fromhex(encoded))


_KEYWORD = re.compile(r"\$([a-zA-Z]+)")
_RESERVED = re.compile(r"(?i)(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?$")


def clean(label,limit=64):
    """Use a label as a single portable filename segment."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",label)
    name = "".join(c for c in name if c.isprintable()).strip(" .")
    name = name.encode("utf8")[:limit].decode("utf8","ignore").rstrip(" .") or "_"
    return "_"+name if _RESERVED.fullmatch(name) else name


def filename(output,*,project,mesh,texture_set,tiled=False,color_space=False,udim=1001):
    """Expand known tokens with safe labels. A template cannot select a drive or parent."""
    raw = output.path.replace("\\","/")
    parts = raw.split("/")
    if len(parts)>8 or any(part.strip() in {"",".",".."} or ":" in part for part in parts):
        raise ValueError("Output name contains an unsafe folder")
    if not isinstance(udim,int) or not 1001<=udim<=9999:
        raise ValueError("Invalid tile number")
    values = dict(project=clean(project),mesh=clean(mesh),textureset=clean(texture_set),
                  colorspace="sRGB" if output.srgb else "Raw",udim=str(udim))
    optional = set()
    if not tiled:
        optional.add("udim")
    if not color_space:
        optional.add("colorspace")

    def group(match):
        text = match[1]
        tokens = _KEYWORD.findall(text)
        if any(token.lower() in optional for token in tokens):
            return ""
        return text if tokens else match[0]

    def token(match):
        name = match[1].lower()
        if name not in values:
            raise ValueError("Unknown output keyword "+match[0][:40])
        return values[name]

    result = []
    for part in parts:
        part = re.sub(r"\(([^()]*)\)",group,part)
        part = _KEYWORD.sub(token,part)
        result.append(clean(part,132))
    if not result[-1].lower().endswith(".png"):
        result[-1] += ".png"
    if sum(len(p) for p in result)>220:
        raise ValueError("Output name is too long")
    return Path(*result)


def rgb(source,kind=-1):
    return tuple(Channel(source,i,kind) for i in range(3))


def gray(source):
    return (Channel(source),)


def builtin(mode,dx=False):
    """Keep filenames and default bit depths compatible with existing map exports."""
    normal = rgb("normal_dx" if dx else "normal")
    rgba = Output("BaseColorOpacity",rgb("color")+gray("alpha"))
    metallic = Output("MetallicSmoothness",gray("metal")*3+gray("gloss"))
    normals = Output("Normal",normal)
    glow = Output("Emission",rgb("glow"))
    ao = Output("AmbientOcclusion",gray("ao"))
    color = Output("BaseColor",rgb("color"))
    if mode=="AVATAR":
        return rgba,normals,glow,ao,metallic
    if mode=="PBR":
        return (color,Output("Roughness",gray("rough")),Output("Metallic",gray("metal")),
                Output("Height",gray("height"),16),glow,Output("Opacity",gray("alpha")),normals,ao)
    if mode=="COLOR":
        return (color,)
    if mode=="RGBA":
        return (rgba,)
    if mode=="MASK":
        return (Output("Mask",gray("mask")),)
    if mode=="UNITY":
        return (metallic,)
    if mode=="ORM":
        return (Output("OcclusionRoughnessMetallic",gray("ao")+gray("rough")+gray("metal")),)
    raise ValueError("Unknown output template")


def native_channel(channel):
    key = channel.source
    kind = channel.kind
    if key=="normal_dx":
        key = "dx"
    if kind==-1:
        if key=="zero":
            kind = 0
        elif key in CONVERSIONS.values():
            kind = 2
        elif key in MESH.values():
            kind = 3
        else:
            kind = 1
    if kind==2:
        name = next((k for k,v in CONVERSIONS.items() if v==key),None)
        if not name:
            raise ValueError("Unsupported converted output • "+channel.label)
        raw = name.encode("utf-16-be")
        binary = struct.pack(">IxI",10,len(raw))+raw
    elif kind in (0,1,3):
        table = {0:"zero"} if kind==0 else INPUTS if kind==1 else MESH
        value = next((k for k,v in table.items() if v==key),None)
        if value is None and re.fullmatch(r"(input|mesh)_\d{1,3}",key):
            value = int(key.split("_")[1])
        if value is None or value>127:
            raise ValueError("No known .spexp input for "+channel.label)
        binary = struct.pack(">IxI",3,value)
    else:
        raise ValueError("Invalid source type")
    return dict(_class="DataExportChannel",channelSrc=channel.component,mapIdType=kind,
                mapId=binary.decode("latin-1"))


def encode(outputs):
    """Experimental v5 output preset. Validate the complete stream before writing."""
    from .document_write import EditableDocument, Writer
    if not 1<=len(outputs)<=128:
        raise ValueError("Choose between 1 and 128 maps")
    reader = EditableDocument(struct.pack("<5I",0x1b7c2fdd,1,5,18,3))
    reader.version = 1
    reader.declare("DataExportPreset",[("maps",19),("uid",12)])
    reader.declare("DataExportMap",[("bitdepth",9),("channels",17),("dithering",10),
                                   ("fileformat",16),("path",16),("uid",12)])
    reader.declare("DataExportChannel",[("channelSrc",9),("mapId",16),("mapIdType",9)])
    records = []
    for i,output in enumerate(outputs):
        if output.format!="png" or output.bits not in (8,16):
            raise ValueError("Select PNG 8 or 16 bits before saving the template")
        filename(output,project="Project",mesh="Mesh",texture_set="Set")
        records.append(dict(_class="DataExportMap",uid=i+2,path=output.path,
                            fileformat="png",bitdepth=0 if output.bits==8 else 1,
                            dithering=output.dither,channels=[native_channel(c) for c in output.channels]))
    document = dict(_class="DataExportPreset",maps=records,uid=1)
    writer = Writer(reader)
    writer.value(18,document,0)
    data = bytes(writer.output)
    if len(writer.seen)!=3 or len(data)>LIMIT or Record(data).parse("DataExportPreset")!=document:
        raise ValueError("Template failed validation")
    checked = read(data)
    for record,expected in zip(checked,outputs):
        if any(found.source!=("dx" if prior.source=="normal_dx" else prior.source)
               for found,prior in zip(record.channels,expected.channels)):
            raise ValueError("Unsupported .spexp channel")
    return data


def save(path,outputs):
    data = encode(outputs)
    path = Path(path)
    if path.suffix.lower()!=".spexp":
        raise ValueError("Use a .spexp filename")
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError as exc:
        raise ValueError("Choose a new name. The existing template was kept") from exc
