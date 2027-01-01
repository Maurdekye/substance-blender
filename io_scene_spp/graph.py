"""Shader graph for a Painter snapshot plus non-destructive Blender layers."""
import bpy
import numpy as np
from bpy.props import (BoolProperty, FloatProperty, FloatVectorProperty,
                       StringProperty, EnumProperty, PointerProperty, IntProperty)

from .textures import CHANNELS

# property, UI label, cache flag, default, Principled BSDF socket
CHANNEL_INFO = (
    ("color", "Base Color", 1, (0.8, 0.8, 0.8), "Base Color"),
    ("rough", "Roughness", 128, 0.5, "Roughness"),
    ("metal", "Metallic", 8192, 0.0, "Metallic"),
    ("height", "Height", 2, 0.0, None),
    ("glow", "Emission", 16, (0.0, 0.0, 0.0), "Emission Color"),
    ("alpha", "Opacity", 8, 1.0, "Alpha"),
)
MODES = [(v,k,"") for v,k in (("MIX","Normal"),("MULTIPLY","Multiply"),
          ("ADD","Add"),("SUBTRACT","Subtract"),("SCREEN","Screen"),("OVERLAY","Overlay"))]


def selected(mat):
    if 0 <= mat.spp_index < len(mat.spp_layers):
        return mat.spp_layers[mat.spp_index]


def refresh(layer, context):
    mat = layer.id_data
    if mat.spp_ready:
        update(mat)


def rebuild(layer, context):
    mat = layer.id_data
    if mat.spp_ready:
        build(mat)


class SPP_Layer(bpy.types.PropertyGroup):
    visible: BoolProperty(name="Visible",default=True,update=refresh)
    opacity: FloatProperty(name="Opacity",min=0,max=1,default=1,subtype="FACTOR",update=refresh)
    blend: EnumProperty(name="Color blend",items=MODES,update=refresh)
    paint: PointerProperty(type=bpy.types.Image,update=rebuild)
    mask: PointerProperty(type=bpy.types.Image,update=rebuild)
    invert: BoolProperty(name="Invert mask",update=refresh)
    use_mask: BoolProperty(name="Use mask",default=True,update=refresh)
    source: StringProperty()
    for key, label, flag, default, socket in CHANNEL_INFO:
        __annotations__["use_"+key] = BoolProperty(name=label,default=key=="color",update=rebuild)
        if isinstance(default,tuple):
            __annotations__[key] = FloatVectorProperty(
                name=label,subtype="COLOR",size=3,min=0,max=1,default=default,update=refresh)
        else:
            __annotations__[key] = FloatProperty(
                name=label,min=-1 if key=="height" else 0,max=1,default=default,update=refresh)


def packed(name, values, color=False, floating=False, alpha=False):
    h,w = values.shape[:2]
    image = bpy.data.images.new(name,width=w,height=h,alpha=alpha,float_buffer=floating)
    try:
        if not color:
            image.colorspace_settings.name = 'Non-Color'
        image.pixels.foreach_set(np.ascontiguousarray(values,dtype=np.float32).ravel())
        image.update()
        image.pack()
        return image
    except Exception:
        bpy.data.images.remove(image)
        raise


def make_image(name, size, value=None):
    rgba = np.empty((size,size,4),dtype=np.float32)
    rgba[:] = (0,0,0,0) if value is None else (value,value,value,1)
    return packed(name,rgba,color=value is None,alpha=value is None)


def convert(name, flag, data, cap, directx):
    h,w,channels = data.shape
    step = max(1,(max(w,h)+cap-1)//cap)
    if step>1:
        # Box filtering in bounded row batches to avoid an additional full float copy.
        if h % step or w % step:
            raise ValueError("Unsupported non-divisible preview dimensions")
        smaller = np.empty((h//step,w//step,channels),dtype=data.dtype)
        for y in range(0,h,step*64):
            rows = data[y:y+64*step].reshape(-1,step,w//step,step,channels)
            block = rows.mean(axis=(1,3),dtype=np.float32)
            if data.dtype==np.uint8:
                np.rint(block,out=block)
            smaller[y//step:y//step+len(block)] = block
        data = smaller
    rgba = np.ones((*data.shape[:2],4),dtype=np.float32)
    rgba[:,:,:3] = data[:,:,:3] if channels==4 else data[:,:,:1]
    if data.dtype==np.uint8:
        rgba[:,:,:3] *= 1/255
    elif not np.isfinite(data).all():
        raise ValueError("Invalid floating point pixels")
    if flag==4194304:
        if directx:
            rgba[:,:,1] = 1 - rgba[:,:,1]
        rgba[data[:,:,3]==0,:3] = (0.5,0.5,1)
    elif flag==128:
        rgba[data[:,:,1]==0,:3] = 0.5
    elif flag==8388608:
        rgba[data[:,:,1]==0,:3] = 1.0
    return packed(name,rgba,color=flag in (1,16),floating=data.dtype!=np.uint8)


def node(tree, kind, name, x, y, label=""):
    n = tree.nodes.new("ShaderNode"+kind)
    n.name = name
    n.label = label
    n.location = (x,y)
    return n


def initialize(mat, images, diffuse):
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    bsdf = node(tree,"BsdfPrincipled","SPP Surface",0,0)
    output = node(tree,"OutputMaterial","SPP Output",320,0)
    tree.links.new(bsdf.outputs[0],output.inputs["Surface"])
    mat.spp_diffuse = diffuse
    for i,(flag,image) in enumerate(images.items()):
        tex = node(tree,"TexImage",f"SPP Cache {flag}",-1200,500-i*320,
                   "Saved • "+CHANNELS[flag])
        tex.image = image
        tex.select = False
    mat.spp_ready = True
    build(mat)


def get_image(mat, flag):
    n = mat.node_tree.nodes.get(f"SPP Cache {flag}")
    return n.image if n else None


def as_rgba(value):
    if isinstance(value,(float,int)):
        return (value,value,value,1)
    return (*value,1)


def build(mat):
    """Rebuild the owned mixer only. Source textures and output nodes persist."""
    tree = mat.node_tree
    bsdf = tree.nodes.get("SPP Surface")
    if not bsdf:
        raise ValueError("Missing SPP Surface node")
    link = tree.links.new
    for old in list(tree.nodes):
        if old.get("spp_mixer"):
            tree.nodes.remove(old)

    def add(kind, key, x, y, label=""):
        n = node(tree,kind,key,x,y,label)
        n["spp_mixer"] = True
        n.select = False
        return n

    start = -1000 - 620*len(mat.spp_layers)
    chain = {}
    for i, (key, _, flag, default, socket) in enumerate(CHANNEL_INFO):
        tex = tree.nodes.get(f"SPP Cache {flag}")
        if tex:
            tex.location = (start-380,-350*i)
            chain[key] = tex.outputs[0]
        else:
            fallback = add("RGB","SPP fallback "+key,start-300,-350*i,key.title())
            fallback.outputs[0].default_value = as_rgba(mat.spp_diffuse if key=="color" else default)
            chain[key] = fallback.outputs[0]

    for i in reversed(range(len(mat.spp_layers))):
        layer = mat.spp_layers[i]
        x = -1000-620*i
        p = f"SPP {i} "
        factor = add("Math",p+"factor",x+240,370,layer.name)
        factor.operation = 'MULTIPLY'
        factor.inputs[0].default_value = 1
        factor.inputs[1].default_value = 1
        image = None
        if layer.paint:
            image = add("TexImage",p+"paint",x-60,540,layer.name)
            image.image = layer.paint
            link(image.outputs["Alpha"],factor.inputs[0])
        if layer.mask:
            mask = add("TexImage",p+"mask",x-60,970,"Mask • "+layer.name)
            mask.image = layer.mask
            invert = add("Invert",p+"invert",x+240,970)
            link(mask.outputs["Color"],invert.inputs["Color"])
            use = add("MixRGB",p+"use",x+240,760)
            use.inputs[1].default_value = (1,1,1,1)
            link(invert.outputs[0],use.inputs[2])
            link(use.outputs[0],factor.inputs[1])
        opacity = add("Math",p+"opacity",x+450,370)
        opacity.operation = 'MULTIPLY'
        link(factor.outputs[0],opacity.inputs[0])
        for row, (key,label,*_) in enumerate(CHANNEL_INFO):
            if not getattr(layer,"use_"+key):
                continue
            mix = add("MixRGB",p+key,x+170,-350*row,layer.name+" • "+label)
            link(opacity.outputs[0],mix.inputs[0])
            link(chain[key],mix.inputs[1])
            if key=="color" and image:
                link(image.outputs[0],mix.inputs[2])
            chain[key] = mix.outputs[0]

    for key,_,flag,_,socket in CHANNEL_INFO:
        if socket:
            link(chain[key],bsdf.inputs[socket])
    bsdf.inputs["Emission Strength"].default_value = 1
    normal = tree.nodes.get("SPP Cache 4194304")
    if normal:
        normal.location = (start-380,-2160)
        tangent = add("NormalMap","SPP tangent",-650,-2100)
        link(normal.outputs[0],tangent.inputs["Color"])
    bump = add("Bump","SPP bump",-370,-1090)
    bump.inputs["Distance"].default_value = 0.002
    link(chain["height"],bump.inputs["Height"])
    if normal:
        link(tangent.outputs[0],bump.inputs["Normal"])
    link(bump.outputs[0],bsdf.inputs["Normal"])
    update(mat)
    if mat.spp_preview:
        mat.spp_preview=False


def mask_preview(mat,context):
    if not mat.spp_ready:
        return
    tree=mat.node_tree
    out=tree.nodes.get("SPP Output")
    surface=tree.nodes.get("SPP Surface")
    if not out or not surface:
        return
    preview=tree.nodes.get("SPP mask preview")
    if preview:
        tree.nodes.remove(preview)
    mask=tree.nodes.get(f"SPP {mat.spp_index} invert")
    if mat.spp_preview and mask:
        preview=node(tree,"Emission","SPP mask preview",0,440)
        preview["spp_mixer"]=True
        tree.links.new(mask.outputs[0],preview.inputs["Color"])
        surface=preview
    tree.links.new(surface.outputs[0],out.inputs["Surface"])


def update(mat):
    nodes = mat.node_tree.nodes
    for i,layer in enumerate(mat.spp_layers):
        p = f"SPP {i} "
        if p+"opacity" not in nodes:
            continue
        nodes[p+"opacity"].inputs[1].default_value = layer.opacity if layer.visible else 0
        if p+"invert" in nodes:
            nodes[p+"invert"].inputs[0].default_value = float(layer.invert)
            nodes[p+"use"].inputs[0].default_value = float(layer.use_mask)
        for key,*_ in CHANNEL_INFO:
            mix = nodes.get(p+key)
            if mix:
                mix.blend_type = layer.blend if key=="color" else "MIX"
                mix.inputs[2].default_value = as_rgba(getattr(layer,key))


def add_layer(mat, name, paint=None, mask=None):
    mat.spp_ready = False
    try:
        layer = mat.spp_layers.add()
        layer.name = name
        layer.paint = paint
        layer.mask = mask
        mat.spp_layers.move(len(mat.spp_layers)-1,0)
        mat.spp_index = 0
    finally:
        mat.spp_ready = True
    build(mat)
    return mat.spp_layers[0]
