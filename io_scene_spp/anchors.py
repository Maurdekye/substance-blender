"""Live, same-material references to another layer's combined mask."""
import uuid

import bpy
from bpy.props import EnumProperty, IntProperty
import numpy as np

from . import graph, patterns


def key(layer):
    if not layer.anchor_id:
        layer.anchor_id=uuid.uuid4().hex
    return layer.anchor_id


def resolve(mat,uid):
    if uid:
        for i,layer in enumerate(mat.spp_layers):
            if layer.anchor_id==uid:
                return i,layer
    raise ValueError("Missing mask link source")


def validate(mat,source,dest):
    pending=[(source,0)]
    visited=set()
    while pending:
        layer,depth=pending.pop()
        if layer.as_pointer()==dest.as_pointer():
            raise ValueError("This would form a mask cycle")
        if depth>32:
            raise ValueError("Mask chain is too deep")
        if layer.as_pointer() in visited:
            continue
        visited.add(layer.as_pointer())
        for item in layer.masks:
            if item.anchor:
                pending.append((resolve(mat,item.anchor)[1],depth+1))


def value(layer,item,parents):
    from .mask_tools import coverage
    src=resolve(layer.id_data,item.anchor)[1]
    if not src.mask:
        raise ValueError("This linked layer no longer has a mask")
    a=coverage(src,parents)
    if src.invert:
        a=1-a
    w,h=layer.mask.size
    if a.shape!=(h,w):
        # Resample the composite to the destination canvas when flattening.
        coords=[(np.arange(n)+.5)*s/n-.5 for n,s in zip((h,w),a.shape)]
        for axis,t in enumerate(coords):
            t=np.clip(t,0,a.shape[axis]-1)
            i=t.astype(np.int32)
            j=np.minimum(i+1,a.shape[axis]-1)
            f=(t-i).astype(np.float32)
            if axis==0:
                f=f[:,None]
            a=np.take(a,i,axis=axis)*(1-f)+np.take(a,j,axis=axis)*f
    return a


def freeze(layer,item):
    pix=patterns.mask_pixels(value(layer,item,set()))
    image=graph.packed(item.name+" • Detached",pix)
    item.anchor=""
    item.image=image


def release(layer):
    """Keep dependent masks as independent snapshots when removing a source."""
    if not layer.anchor_id:
        return
    from . import color_links
    color_links.release(layer)
    mat=layer.id_data
    mat.spp_ready=False
    try:
        for dest in mat.spp_layers:
            for item in dest.masks:
                if item.anchor==layer.anchor_id:
                    freeze(dest,item)
    finally:
        mat.spp_ready=True


class SPP_OT_anchor(bpy.types.Operator):
    bl_idname="spp.mask_link"
    bl_label="Link Mask"
    bl_options={"UNDO"}
    bl_description="Use a live copy of another layer's combined mask, including inversion"
    action: EnumProperty(items=[("LINK","Link",""),("FREEZE","Make independent",""),("GO","Select source","")])
    index: IntProperty(min=0)

    @classmethod
    def poll(cls,context):
        obj=context.active_object
        mat=obj.active_material if obj and obj.type=="MESH" else None
        return bool(context.mode=="OBJECT" and mat and mat.spp_ready and graph.selected(mat))

    def execute(self,context):
        mat=context.active_object.active_material
        layer=graph.selected(mat)
        try:
            if self.action=="LINK":
                src=mat.spp_layers[self.index]
                if not src.mask:
                    raise ValueError("The source needs a mask")
                validate(mat,src,layer)
                if not layer.mask:
                    layer.mask=graph.make_image(layer.name+" • Base",src.mask.size[0],1)
                item=layer.masks.add()
                item.name="Link • "+src.name
                item.anchor=key(src)
                layer.mask_index=len(layer.masks)-1
                layer.show_links=False
                graph.rebuild_mask(layer)
            else:
                item=layer.masks[layer.mask_index]
                if self.action=="GO":
                    mat.spp_index=resolve(mat,item.anchor)[0]
                else:
                    freeze(layer,item)
        except (ValueError,IndexError,RuntimeError) as exc:
            self.report({"WARNING"},str(exc)[:180])
            return {"CANCELLED"}
        return {"FINISHED"}


def draw(layout,layer):
    choices=[(i,l.name) for i,l in enumerate(layer.id_data.spp_layers) if l.mask and l!=layer]
    if not choices:
        return
    layout.prop(layer,"show_links",toggle=True)
    if layer.show_links:
        for i,name in choices:
            op=layout.operator("spp.mask_link",text=name,icon="LINKED")
            op.index=i


def sockets(tree,pending,mat):
    for item,port in pending:
        try:
            idx,src=resolve(mat,item.anchor)
            node=tree.nodes.get(f"SPP {idx} invert")
            if node and src.mask:
                tree.links.new(node.outputs[0],port)
        except ValueError:
            continue
