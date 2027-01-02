"""Use a frozen mask with Blender's native texture-paint stencil."""
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty
from . import graph, mask_tools, patterns, projection


class SPP_Clip(bpy.types.PropertyGroup):
    active: BoolProperty()
    quick: BoolProperty()
    previous_image: PointerProperty(type=bpy.types.Image)
    previous_on: BoolProperty()
    previous_invert: BoolProperty()
    mesh: PointerProperty(type=bpy.types.Mesh)
    previous_uv: IntProperty(min=0)
    snapshot: PointerProperty(type=bpy.types.Image)


def clear(scene):
    state=scene.spp_clip
    if not state.active:
        return
    settings=scene.tool_settings.image_paint
    temp=state.snapshot
    state.active=False
    state.quick=False
    if settings.stencil_image==temp:
        settings.stencil_image=state.previous_image
        settings.use_stencil_layer=state.previous_on
        settings.invert_stencil=state.previous_invert
    if state.mesh and state.previous_uv<len(state.mesh.uv_layers):
        state.mesh.uv_layer_stencil_index=state.previous_uv
    state.previous_image=None
    state.snapshot=None
    state.mesh=None
    if temp and not temp.users and temp.get("spp_frozen_mask"):
        bpy.data.images.remove(temp)


def activate(context,a):
    scene=context.scene
    mesh=context.active_object.data
    if not mesh.uv_layers.active:
        raise ValueError("Stencils need an active UV map")
    clear(scene)
    temp=graph.packed("Stencil • Paint limit",patterns.mask_pixels(a))
    temp["spp_frozen_mask"]=True
    state=scene.spp_clip
    settings=scene.tool_settings.image_paint
    state.previous_image=settings.stencil_image
    state.previous_on=settings.use_stencil_layer
    state.previous_invert=settings.invert_stencil
    state.mesh=mesh
    state.previous_uv=max(0,mesh.uv_layer_stencil_index)
    state.snapshot=temp
    state.active=True
    try:
        mesh.uv_layer_stencil_index=mesh.uv_layers.active_index
        settings.stencil_image=temp
        settings.invert_stencil=True
        settings.use_stencil_layer=True
    except Exception:
        clear(scene)
        raise


class SPP_OT_clip(bpy.types.Operator):
    bl_idname="spp.clip_strokes"
    bl_label="Limit Brush Strokes"
    bl_description="Snapshot the current UV mask as a stencil. Black blocks paint and white permits it"
    bl_options={"UNDO"}
    mode: EnumProperty(items=[("MASK","Selected mask",""),("LUMA","Stamp brightness",""),
                              ("ALPHA","Stamp alpha",""),("OFF","Restore stencil settings","")])

    @classmethod
    def poll(cls,context):
        return bool(context.scene.spp_clip.active or
                    (context.mode=="PAINT_TEXTURE" and context.active_object and context.active_object.type=="MESH"
                     and context.active_object.active_material and context.active_object.active_material.spp_ready))

    def execute(self,context):
        try:
            if self.mode=="OFF":
                clear(context.scene)
                return {"FINISHED"}
            if context.mode!="PAINT_TEXTURE" or not context.active_object.active_material:
                raise ValueError("Choose a texture paint target first")
            mat=context.active_object.active_material
            if self.mode=="MASK":
                layer=graph.selected(mat)
                if not layer or not layer.mask:
                    raise ValueError("Select a layer with a mask")
                a=mask_tools.coverage(layer)
                if layer.invert:
                    a=1-a
            else:
                if not mat.spp_stamp:
                    raise ValueError("Choose a stencil image")
                px=projection.rgba(mat.spp_stamp)
                a=px[:,:,3].copy()
                if self.mode=="LUMA":
                    a*=px[:,:,:3]@np.array([.2126,.7152,.0722],np.float32)
            activate(context,a)
            return {"FINISHED"}
        except (ValueError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc)[:170])
            return {"CANCELLED"}


def paint_ui(layout,context,mat):
    settings=context.tool_settings.image_paint
    row=layout.row(align=True)
    mesh=context.active_object.data
    row.operator("spp.tool",text="Mirror X",depress=mesh.use_mirror_x).action="MIRROR"
    for axis in "yz":
        row.prop(mesh,"use_mirror_"+axis,text="Mirror "+axis.upper(),toggle=True)
    if context.scene.spp_clip.active and not context.scene.spp_clip.quick:
        layout.label(text="Stencil clipping is on",icon="MOD_MASK")
        layout.operator("spp.clip_strokes",text="Restore prior stencil").mode="OFF"
    layer=graph.selected(mat)
    if layer and layer.mask:
        layout.operator("spp.clip_strokes",text="Clip strokes to selected mask").mode="MASK"
    if mat.spp_stamp:
        layout.label(text="Clip strokes to image in UV space")
        row=layout.row(align=True)
        row.operator("spp.clip_strokes",text="Brightness").mode="LUMA"
        row.operator("spp.clip_strokes",text="Alpha").mode="ALPHA"
