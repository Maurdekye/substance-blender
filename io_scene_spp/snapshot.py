"""Compact eight-channel snapshot with the previous slot retained for comparison."""
import bpy
import numpy as np
from bpy.props import EnumProperty, IntProperty

from . import exporter, graph, padding, slot_tools


def bake(context,size,margin=0):
    obj=context.active_object
    source=obj.active_material
    mapping=padding.border(padding.coverage(context.scene,source,size),margin) if margin else ()
    textures={}
    mat=None
    wm=context.window_manager
    wm.progress_begin(0,len(graph.CHANNEL_INFO))
    try:
        with exporter.baker(context,source,size) as read:
            for i,(key,label,flag,*_) in enumerate(graph.CHANNEL_INFO):
                wm.progress_update(i)
                pixels=padding.apply(read(key),mapping)
                rgba=np.ones((size,size,4),np.float32)
                rgba[:,:,:3]=pixels if pixels.ndim==3 else pixels[:,:,None]
                textures[flag]=graph.packed(source.spp_set+" • "+label,rgba,
                        color=key in ("color","glow"),floating=key in ("height","normal"))
                del pixels,rgba
        mat=bpy.data.materials.new(source.name+" • Snapshot")
        mat.spp_set=source.spp_set+" • Snapshot"
        mat.spp_size=str(size)
        mat.spp_display_ao=source.spp_display_ao
        mat["spp_snapshot"]=True
        graph.initialize(mat,textures,source.spp_diffuse)
        slot_tools.bind(obj,mat)
        return mat
    except Exception:
        if mat:
            bpy.data.materials.remove(mat,do_unlink=True)
        for image in textures.values():
            if not image.users:
                bpy.data.images.remove(image)
        raise
    finally:
        wm.progress_end()


class SPP_OT_snapshot(bpy.types.Operator):
    bl_idname="spp.bake_snapshot"
    bl_label="Bake Editable Snapshot"
    bl_description="Bake all eight channels into a new material with an empty stack. Keep this material available"
    bl_options={"UNDO"}
    size: EnumProperty(name="Size",items=[(str(1<<n),f"{1<<n} px","") for n in range(8,13)],default="512")
    margin: IntProperty(name="UV padding (px)",min=0,max=64,default=0)

    @classmethod
    def poll(cls,context):
        ob=context.active_object
        return bool(slot_tools.SPP_OT_bind_set.poll(context) and ob.active_material and
                    ob.active_material.spp_ready and ob.active_material.spp_layers)

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self,context):
        layout=self.layout
        layout.prop(self,"size")
        layout.prop(self,"margin")
        layout.label(text="Cycles CPU • Active material only")
        layout.label(text="Switch back using Show previous material.")

    def execute(self,context):
        try:
            bake(context,int(self.size),self.margin)
        except Exception as exc:
            self.report({"ERROR"},str(exc)[:200])
            return {"CANCELLED"}
        self.report({"INFO"},"Eight packed maps. The previous slot retains your editable layers.")
        return {"FINISHED"}
