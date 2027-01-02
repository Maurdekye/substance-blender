"""Tiny synthetic brush files for regression tests. No application data required."""
from struct import pack, pack_into
import numpy as np

from io_scene_spp import spp_assets
from io_scene_spp.archive_write import Builder, New
from io_scene_spp.document_write import EditableDocument, Writer


def alpha():
    y,x = np.mgrid[:64,:64]
    mask = (abs(x-31.5)<5) & (abs(y-31.5)<21)
    mask |= ((x-16)**2+(y-47)**2<25)
    return mask.astype("f")


def preset(path,shape="RoundBrush",version=1,smear=False,particle=False,bitmap=False,legacy=False,
           flow=.67,follow=False,extras=None,action_type=None,physics=None,fill=None):
    head = pack("<III",0x1b7c2fdd,version,0)+(bytes(8) if version else bytes([18]))
    reader = EditableDocument(head)
    reader.version = version
    result = {}

    def obj(name,**data):
        reader.declare(name,[(key,kind) for key,(kind,_) in data.items()])
        return dict(_class=name,**{key:v for key,(_,v) in data.items()})

    if bitmap:
        plane = alpha()
        if legacy:
            raw = np.rint(plane[::-1]*65535).astype("<u2")
            block = spp_assets.compress(raw)
            pixels = spp_assets.properties([("compression",10,"lz4"),("dataSizeLZ4",5,len(block)),
                ("dataSizeRaw",5,raw.nbytes),("format",3,4),("height",3,len(raw)),
                ("pitch",4,raw.shape[1]*2),("version",10,"v1"),("width",3,raw.shape[1])])+block
        else:
            pixels = spp_assets.image(plane,high=True)
        key = "7"*40+".image"
        result["resources"] = {key:New(pixels)}
        ref = obj("DataBitmap",urlToBitmapRes=(16,"resource://local/alpha?version="+key))
        tip = obj("DataSourceBitmap",bitmap=(18,ref))
    else:
        settings = obj("DataProcedural",urlToSbsRes=(16,"resource://local/"+shape+"?v=1"))
        tip = obj("DataSourceProcedural",procedural=(18,settings))
    urls = {}
    if physics:
        urls = dict(urlEmitter=(16,"local://stamps/"+physics[0]+"?v=1"),
                    urlReceiver=(16,"local://surface/"+physics[1]+"?v=1"))
    emitter = obj("DataEmitterPhysics" if particle or physics else "DataEmitterStroke",
                  spacing=(1,.215),rotation=(1,0.),pressureSizeEnabled=(10,True),
                  pressureFlowEnabled=(10,True),pressureFlowMinimum=(1,.25),
                  rotationJitter=(1,0.),followPath=(10,follow),positionJitter=(1,0.),**urls)
    brush = obj("DataBrush",stampsEmitter=(18,emitter),brushSize=(1,.072),brushSizeSpace=(5,1),
                flow=(1,flow),**(extras or {}))
    action = obj(action_type or ("DataActionSmudge" if smear else "DataActionPaint"),
                 brush=(18,brush),sourceTransparent=(18,tip),opacity=(1,.8))
    if fill is not None:
        sources = [obj("DataSourceUniform",channelTypes=(12,key),color=(3,value))
                   for key,value in fill.items()]
        action = obj("DataActionFill",channelTypes=(12,sum(fill)),sources=(19,sources),projection=(9,0))
    doc = obj("DataToolPreset",preset=(18,action))
    w = Writer(reader)
    w.value(18,doc,0)
    if version:
        pack_into("<I",w.output,16,len(w.seen))
    result["preset_2.bin" if version else "preset.bin"] = New(w.output)
    with path.open("xb") as f:
        Builder(f,None).write_tree(result)
    return path



def mask_preset(path,kind="mg_mask_editor",values=None,version=1):
    """Write a small mask with numeric controls into an independent HDF5 file."""
    reader = EditableDocument(pack("<III",0x1b7c2fdd,version,0)+(bytes(8) if version else bytes([18])))
    reader.version = version
    values = values if values is not None else {
        "curvature_opacity":.92,"curvature_fine":1.,"texture_opacity":.61,"texture_scale":2.,
        "texture_blendmode":1.,"global_balance":.48,"global_contrast":.28}

    def obj(name,**data):
        reader.declare(name,[(key,kind) for key,(kind,_) in data.items()])
        return dict(_class=name,**{key:v for key,(_,v) in data.items()})

    tweaks = [obj("DataTweak",identifier=(16,key),value=(1,v)) for key,v in values.items()]
    proc = obj("DataProcedural",urlToSbsRes=(16,"resource://test/"+kind),tweaks=(19,tweaks))
    src = obj("DataSourceProcedural",procedural=(18,proc))
    action = obj("DataActionFill",sources=(19,[src]),projection=(9,6))
    stack = obj("DataActionsStack",items=(19,[action]))
    mask = obj("DataSmartMask",actionsStack=(18,stack))
    w = Writer(reader)
    w.value(18,mask,0)
    if version:
        pack_into("<I",w.output,16,len(w.seen))
    with path.open("xb") as f:
        Builder(f,None).write_tree({"preset_3.bin" if version else "preset.bin":New(w.output)})
    return path
