"""Bring the base of a Painter stack or a simple Blender PBR material into a new file."""
from dataclasses import dataclass

import numpy as np

from . import graph, projection
from .spp_bridge import adjust_bitmap, resize


@dataclass
class Texture:
    image: object
    component: int = -1


def linked(socket,key):
    """Recognize image links without interpreting arbitrary shaders."""
    source = socket.links[0].from_socket
    if key=="normal":
        node = source.node
        if (node.type!="NORMAL_MAP" or node.space!="TANGENT" or node.uv_map or
                node.inputs["Strength"].is_linked or node.inputs["Strength"].default_value!=1. or
                not node.inputs["Color"].is_linked):
            raise ValueError("Use a tangent Normal Map at strength 1")
        source = node.inputs["Color"].links[0].from_socket
    component = -1
    if source.node.type=="SEPARATE_COLOR" and source.node.mode=="RGB":
        node = source.node
        if key in {"color","normal","glow"} or not node.inputs[0].is_linked:
            raise ValueError("Unsupported Separate Color link")
        component = list(node.outputs).index(source)
        source = node.inputs[0].links[0].from_socket
    node = source.node
    if (node.type!="TEX_IMAGE" or not node.image or node.image.source not in {"GENERATED","FILE"} or
            node.projection!="FLAT" or (node.inputs[0].is_linked and
            (node.inputs[0].links[0].from_node.type!="TEX_COORD" or
             node.inputs[0].links[0].from_socket.name!="UV"))):
        raise ValueError("Expected a direct Image Texture using the model UVs")
    if source.name=="Alpha":
        if component>=0 or key in {"color","normal","glow"}:
            raise ValueError("Unsupported alpha connection")
        component = 3
    if key not in {"color","normal","glow"} and component<0:
        component = 4  # Blender's color-to-value conversion
    return Texture(node.image,component)


def inputs(mat):
    if mat is None:
        return {"color":(.8,.8,.8),"rough":.5,"metal":0.}
    if mat.spp_ready:
        base = {"color":tuple(mat.spp_diffuse),"rough":.5,"metal":0.}
        for key,_,flag,*_ in graph.CHANNEL_INFO:
            image = graph.get_image(mat,flag)
            if image:
                base[key] = Texture(image,-1 if key in {"color","normal","glow"} else 0)
        return base
    if not mat.node_tree or not mat.use_nodes:
        base = {"color":tuple(mat.diffuse_color[:3]),"rough":mat.roughness,"metal":mat.metallic}
        if mat.diffuse_color[3]!=1.:
            base["alpha"] = mat.diffuse_color[3]
        return base
    output = mat.node_tree.get_output_node("ALL")
    if (not output or not output.inputs["Surface"].is_linked or
            output.inputs["Surface"].links[0].from_node.type!="BSDF_PRINCIPLED"):
        raise ValueError("Expected a Principled BSDF material")
    node = output.inputs["Surface"].links[0].from_node
    base = {}
    for key,label,_,_,socket in graph.CHANNEL_INFO:
        if key in {"height","ao"}:
            continue
        slot = node.inputs["Normal" if key=="normal" else socket]
        if key=="glow":
            amount = node.inputs["Emission Strength"]
            if amount.is_linked:
                raise ValueError("Linked emission strength is unsupported")
            if not amount.default_value:
                continue
            if amount.default_value!=1.:
                raise ValueError("Use emission strength 1 to export emissive color")
        if slot.is_linked:
            try:
                base[key] = linked(slot,key)
            except ValueError as exc:
                raise ValueError(label+" • "+str(exc)) from exc
        elif key=="color":
            base[key] = tuple(slot.default_value[:3])
        elif key=="glow":
            if any(slot.default_value[:3]):
                base[key] = tuple(slot.default_value[:3])
        elif key!="normal" and (key!="alpha" or slot.default_value!=1.):
            base[key] = slot.default_value
    return base


def encode(values):
    rgb = np.maximum(np.asarray(values,dtype=np.float32),0.)
    return np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)


def pixels(texture,key):
    image = texture.image
    rgba = projection.rgba(image)
    if texture.component==3:
        return rgba[:,:,3]
    rgb = rgba[:,:,:3]
    srgb = not image.is_float and image.colorspace_settings.name=="sRGB"
    if key in {"color","glow"}:
        return rgb if srgb else encode(rgb)
    if srgb:
        rgb = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    if texture.component==4:
        return rgb@np.array([.2126,.7152,.0722],np.float32)
    return rgb if texture.component<0 else rgb[:,:,texture.component]


def square(values,size):
    if values.shape[:2]==(size,size):
        return values
    if values.ndim==2:
        return resize(values,(size,size))
    return np.stack([resize(values[:,:,j],(size,size)) for j in range(3)],axis=-1)


def write(copy,uid,base,size,*,preview=True):
    sources = []
    saved = set()
    for key,_,flag,*_ in graph.CHANNEL_INFO:
        if key not in base:
            continue
        value = base[key]
        saved.add(flag)
        if isinstance(value,Texture):
            values = pixels(value,key)
            if key=="normal" and copy.normals==0:
                values[:,:,1] = 1.-values[:,:,1]
            data = adjust_bitmap(values,key,False)
            url = copy.assets.add(data,high=key in ("normal","height"))
            sources.append(copy.layers.bitmap(flag,url))
            if preview:
                copy.views.update(uid,flag,square(values,size))
            del data,values
        else:
            sources.append(copy.layers.uniform(flag,value))
            if preview:
                color = encode(value) if key in ("color","glow") else np.asarray(value,np.float32)
                copy.views.update(uid,flag,np.broadcast_to(color,(size,size)+color.shape))
    copy.add_channels(uid,saved)
    result = copy.layers.layer("Base material",sources)
    copy.stack(uid)["stack"]["items"].append(result)
    return saved
