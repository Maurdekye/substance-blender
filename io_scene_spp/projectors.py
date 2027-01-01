"""Let the user reposition and resize a projected stamp with Blender transforms."""
import bpy
import numpy as np
from bpy.props import EnumProperty
from mathutils import Matrix, Vector

from . import channels, graph, projection


def remember(layer,image,frame):
    center,axes=frame
    layer.stamp=image
    layer.placement=(*center,*np.asarray(axes).ravel())


def source_frame(ref):
    """Express the same approximate source box as library.project_pixels in Blender axes."""
    from mathutils import Euler
    painter_to_blender=np.array([[1,0,0],[0,0,-1],[0,1,0]],dtype=float)
    rotation=np.asarray(Euler(ref.euler,"XYZ").to_matrix())
    scale=np.maximum(np.asarray(ref.span),1e-6)*2
    if ref.projection==7:
        scale[2]*=max(.001,ref.depth)
    center=painter_to_blender@np.asarray(ref.center)
    axes=(painter_to_blender@rotation).T/scale[:,None]
    return center,axes


def from_input(layer,ref):
    layer.source="LUMA" if ref.role=="Mask" else "DECAL"
    layer.project_faces="BOTH"
    layer.project_gain=ref.opacity
    remember(layer,ref.image,source_frame(ref))


def place_recorded(context,ref,name):
    obj=context.active_object
    mat=obj.active_material
    evaluated=obj.evaluated_get(context.evaluated_depsgraph_get())
    mask=ref.role=="Mask"
    pixels=projection.rasterize(evaluated.data,obj.active_material_index,int(mat.spp_size),
                                projection.rgba(ref.image),source_frame(ref),
                                "LUMA" if mask else "DECAL","BOTH",ref.opacity)
    image=graph.packed(name+" • Projected",pixels,color=not mask,alpha=not mask)
    layer=graph.add_layer(mat,name,mask=image) if mask else graph.add_layer(mat,name,paint=image)
    from_input(layer,ref)
    return layer


def stored(layer):
    values=np.array(layer.placement)
    return values[:3],values[3:].reshape(3,3)


def matrix(layer):
    center,axes=stored(layer)
    transform=Matrix(axes).inverted().to_4x4()
    transform.translation=Vector(center)
    return transform


def find(handle):
    if not handle or handle.type!="EMPTY" or not handle.get("spp_projector"):
        return
    obj=handle.parent
    if not obj or obj.type!="MESH":
        return
    for i,slot in enumerate(obj.material_slots):
        mat=slot.material
        if not mat or not mat.spp_ready:
            continue
        for j,layer in enumerate(mat.spp_layers):
            if layer.projector==handle and layer.stamp:
                return obj,i,mat,j


def select(context,obj):
    for old in context.selected_objects:
        old.select_set(False)
    obj.hide_set(False)
    obj.select_set(True)
    context.view_layer.objects.active=obj


def set_box(handle, obj, transform):
    """Retain shear or reflection from an unapplied parent transform."""
    basis = transform.to_3x3()
    if basis.is_orthogonal_axis_vectors and basis.determinant() > 0:
        handle.matrix_parent_inverse = Matrix.Identity(4)
        handle.matrix_basis = transform
    else:
        handle.matrix_parent_inverse = obj.matrix_world.inverted()
        handle.matrix_basis = obj.matrix_world @ transform


def edit(context):
    obj=context.active_object
    mat=obj.active_material
    layer=graph.selected(mat)
    if not layer or not layer.stamp or layer.source=="UV_DECAL":
        raise ValueError("Choose a placed decal or stencil")
    handle=layer.projector
    if handle is None:
        transform=matrix(layer)
        handle=bpy.data.objects.new("Project • "+layer.name,None)
        context.collection.objects.link(handle)
        handle["spp_projector"]=True
        handle.empty_display_type="CUBE"
        handle.empty_display_size=.5
        handle.show_in_front=True
        handle.parent=obj
        set_box(handle,obj,transform)
        layer.projector=handle
    elif handle.parent!=obj:
        raise ValueError("The projector belongs to another object using this material")
    select(context,handle)


def apply(context,handle,obj,slot,mat,index):
    """Create a separate projected version. Leave the old pixels in a hidden layer."""
    layer=mat.spp_layers[index]
    if layer.source not in {"DECAL","LUMA","ALPHA"}:
        raise ValueError("Unsupported projection source")
    if any(s<=0 for s in handle.scale):
        raise ValueError("Use positive scale on each axis")
    evaluated=obj.evaluated_get(context.evaluated_depsgraph_get())
    local=evaluated.matrix_world.inverted()@handle.matrix_world
    frame=np.array(local.translation),np.array(local.to_3x3().inverted())
    reposition(mat,slot,index,evaluated.data,frame,handle)


def reposition(mat,slot,index,mesh,frame,handle=None):
    layer=mat.spp_layers[index]
    original=layer.paint if layer.source=="DECAL" else layer.mask
    size=original.size[0] if original else int(mat.spp_size)
    if not size or size>4096:
        raise ValueError("Choose a stamp up to 4096 px")
    data=projection.rasterize(mesh,slot,size,projection.rgba(layer.stamp),frame,layer.source,
                              layer.project_faces,layer.project_gain)
    mat.spp_index=index
    channels.duplicate(mat,replace_projection=data)
    layer,old=mat.spp_layers[index],mat.spp_layers[index+1]
    if handle:
        old.projector=None
    old.visible=False
    layer.visible=True
    layer.projector=handle
    remember(layer,old.stamp,frame)
    mat.spp_target="CONTENT"
    mat.spp_layer_channel="color"
    mat.spp_preview=False


class SPP_OT_projector(bpy.types.Operator):
    bl_idname="spp.projector"
    bl_label="Edit Projection"
    bl_options={"UNDO"}
    action: EnumProperty(items=[("EDIT","Edit placement",""),("RESET","Reset box",""),
                               ("APPLY","Apply as copy",""),("EXIT","Back to mesh","")])

    @classmethod
    def poll(cls,context):
        o=context.active_object
        if not o or context.mode!="OBJECT":
            return False
        if o.type=="EMPTY":
            return find(o) is not None
        mat=o.active_material if o.type=="MESH" else None
        layer=graph.selected(mat) if mat and mat.spp_ready else None
        return bool(layer and layer.stamp and layer.source!="UV_DECAL")

    def execute(self,context):
        try:
            if self.action=="EDIT":
                edit(context)
                return {"FINISHED"}
            handle=context.active_object
            binding=find(handle)
            if not binding:
                raise ValueError("Choose the projector object")
            obj,slot,mat,index=binding
            if self.action=="RESET":
                set_box(handle,obj,matrix(mat.spp_layers[index]))
                return {"FINISHED"}
            if self.action=="APPLY":
                apply(context,handle,obj,slot,mat,index)
            obj.active_material_index=slot
            mat.spp_index=index
            handle.hide_set(True)
            select(context,obj)
            return {"FINISHED"}
        except (ValueError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc)[:220])
            return {"CANCELLED"}


def draw(layout,handle):
    obj,slot,mat,index=find(handle)
    layer=mat.spp_layers[index]
    layout.label(text=layer.name,icon="IMAGE_DATA")
    layout.label(text=obj.name+" • "+mat.spp_set)
    layout.label(text="Move G   Rotate R   Scale S")
    layout.label(text="Local Z controls depth")
    layout.prop(handle,"location")
    layout.prop(handle,"rotation_euler")
    layout.prop(handle,"scale")
    layout.prop(layer,"project_faces")
    layout.prop(layer,"project_gain",slider=True)
    layout.label(text="Apply hides the old layer as a backup")
    layout.operator("spp.projector",text="Apply as copy",icon="CHECKMARK").action="APPLY"
    row=layout.row(align=True)
    row.operator("spp.projector",text="Reset box").action="RESET"
    row.operator("spp.projector",text="Back to mesh").action="EXIT"
