"""Validate controls against registered Blender properties without a graphical install."""
from pathlib import Path
from types import SimpleNamespace
import sys
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import ui,graph,slot_tools,workspace,studio,popups
addon.register()
seen=set()
links=set()


class Button:
    def __init__(self,name):
        a,b=name.split(".")
        self.__dict__["rna"]=getattr(getattr(bpy.ops,a),b).get_rna_type()
        links.add(name)

    def __setattr__(self,k,v):
        prop=self.rna.properties[k]
        if prop.type=="ENUM" and prop.enum_items:
            assert v in prop.enum_items.keys(),(self.rna.identifier,k,v)


class Layout:
    def row(self,**kwargs):
        return self

    box=column=grid_flow=row

    def prop(self,target,name,**kwargs):
        assert name in target.bl_rna.properties,(target,name)
        seen.add((target.bl_rna.identifier,name))

    def template_list(self,kind,key,target,items,selected,index,**kwargs):
        self.prop(target,items)
        self.prop(selected,index)

    def label(self,**kwargs):
        pass

    separator=label

    def menu(self,name,**kwargs):
        assert getattr(bpy.types,name,None),name

    def context_pointer_set(self,name,value):
        assert name and value

    def operator(self,name,**kwargs):
        if "icon" in kwargs:
            icons=bpy.types.UILayout.bl_rna.functions["operator"].parameters["icon"].enum_items
            assert kwargs["icon"] in icons.keys(),(name,kwargs["icon"])
        return Button(name)


def panels():
    obj=bpy.context.active_object
    mat=ui.material(bpy.context)
    layout=Layout()
    for key,_,_ in studio.SECTIONS:
        bpy.context.window_manager.spp_section=key
        if key=="ASSETS" and mat:
            for category in ("STAMPS","TIPS","SURFACE"):
                bpy.context.window_manager.spp_asset_type=category
                studio.draw(layout,bpy.context)
            bpy.context.window_manager.spp_asset_type="STAMPS"
        else:
            studio.draw(layout,bpy.context)
    if mat:
        for name in ("FX_ADD","FX_VALUES","FX_NAME","FX_BLEND","FX_LINK"):
            if graph.selected(mat) and graph.selected(mat).mask:
                popups.section(layout,bpy.context,name)
        for cls in (studio.SPP_MT_mask,studio.SPP_MT_layer,studio.SPP_MT_project):
            cls.draw(SimpleNamespace(layout=layout),bpy.context)
        for i,layer in enumerate(mat.spp_layers):
            ui.SPP_UL_layers.draw_item(None,bpy.context,layout,mat,layer,0,mat,"spp_index",i)
            for j,item in enumerate(layer.masks):
                ui.mask_tools.SPP_UL_masks.draw_item(None,bpy.context,layout,layer,item,0,layer,"mask_index",j)
        for i,slot in enumerate(obj.material_slots):
            ui.sets.SPP_UL_sets.draw_item(None,bpy.context,layout,obj,slot,0,obj,"spp_set_index",i)
    for cls in ui.CLASSES:
        if not issubclass(cls,bpy.types.Panel):
            continue
        if "poll" not in cls.__dict__ or cls.poll(bpy.context):
            cls.draw(SimpleNamespace(layout=Layout()),bpy.context)


obj=bpy.context.active_object
bpy.context.workspace[workspace.MARK]=True
panels()
mat=bpy.data.materials.new("Test")
obj.data.materials.clear()
obj.data.materials.append(mat)
obj.data.materials.append(bpy.data.materials.new("Other"))
graph.initialize(mat,{},(.2,.3,.4))
mat.spp_size="256"
source=mat.spp_source.add()
source.name="Source"
source.tip_settings='[{"kind":"ROUND","hard":0.5,"spacing":0.25}]'
source.paint_ops='[[-1,[1,0,0],null,null,[[0.5,0.5]],1.0,1.0]]'
source.swatches.add().color=(0,1,0)
source.mask_plan='[["uniform",0.5,1,0]]'
source.mask_ops="[]"
mat.spp_stamp=graph.make_image("Stamp",256,1)
ref=source.inputs.add()
ref.role="Color"
ref.projection=7
ref.image=mat.spp_stamp
mat.spp_report=bpy.data.texts.new("Report")
spare=mat.spp_report.spp_unassigned.add()
spare.name="Detached"
spare.spp_source.add().name="Example"
assert bpy.ops.spp.edit(action="FILL")=={"FINISHED"}
layer=graph.selected(mat)
layer.show_controls=True
layer.adjust=True
layer.original_index=0
layer.source="RECOVERED"
layer.paint=graph.make_image("Paint",256)
layer.coverage=graph.make_image("Strokes",256,1)
for key,*_ in graph.CHANNEL_INFO:
    setattr(layer,"use_"+key,True)
assert bpy.ops.spp.make_mask(kind="BORDER")=={"FINISHED"}
assert bpy.ops.spp.make_mask(kind="NOISE")=={"FINISHED"}
panels()
assert bpy.ops.spp.mask_item(action="LEVELS")=={"FINISHED"}
panels()
assert bpy.ops.spp.edit(action="MASK")=={"FINISHED"}
panels()
assert bpy.ops.spp.brush_tip(mode="ALPHA")=={"FINISHED"}
panels()
assert bpy.ops.spp.brush_tip(mode="SCREEN_ALPHA")=={"FINISHED"}
panels()
assert bpy.ops.spp.brush_tip(mode="RESTORE")=={"FINISHED"}
bpy.ops.spp.edit(action="EXIT")
mat.spp_pick_mode="COLOR"
mat.spp_pick_source="LAYER"
panels()
other=bpy.data.materials.new("Extra set")
graph.initialize(other,{},(.5,.5,.5))
obj.data.materials[1]=other
slot_tools.bind(obj,other)
panels()
assert bpy.ops.spp.compare_slot()=={"FINISHED"}
panels()
assert {"spp.bake_snapshot","spp.bind_set","spp.compare_slot","spp.unpack_paint","spp.material_strokes","spp.unpack_mask","spp.image_fill","spp.make_mask","spp.brush_tip","spp.project",
        "spp.output","spp.bitmap","spp.copy_unassigned"}<=links
assert bpy.ops.spp.export_maps.get_rna_type().identifier=="SPP_OT_export_maps"
assert bpy.ops.spp.finish(kind="WOOL")=={"FINISHED"}
layer=graph.selected(mat)
layer.use_normal=True
assert bpy.ops.spp.channel(channel="rough",action="SPLIT")=={"FINISHED"}
panels()
assert bpy.ops.spp.edit(action="EXIT")=={"FINISHED"}
assert bpy.ops.spp.add(kind="FOLDER")=={"FINISHED"}
assert bpy.ops.spp.folder_light()=={"FINISHED"}
layer=graph.selected(mat)
layer.adjust=True
panels()
assert {"spp.finish","spp.folder_light"}<=links
del bpy.context.workspace[workspace.MARK]
addon.unregister()
print("PASS sidebar and workspace data bindings",len(seen),"properties",len(links),"operators")
