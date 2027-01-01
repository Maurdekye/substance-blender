"""Region mask behavior for adjacent faces, seams and disconnected geometry."""
from pathlib import Path
from types import SimpleNamespace
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,pick,mask_tools,projection,color_pick,mesh_maps
addon.register()
assert "EYEDROPPER" in bpy.types.Window.bl_rna.functions["cursor_modal_set"].parameters["cursor"].enum_items.keys()
ctx=bpy.context
ob=ctx.object
mat=bpy.data.materials.new("Box")
ob.data.materials.clear()
ob.data.materials.append(mat)
graph.initialize(mat,{},(.25,.25,.25))
mat.spp_size="256"
area=next(a for a in ctx.screen.areas if a.type=="VIEW_3D")
region=next(r for r in area.regions if r.type=="WINDOW")
with ctx.temp_override(area=area,region=region):
    class Pick:
        modal=pick.SPP_OT_pick.modal
        def cancel(self,context):
            self.ended=True
        def report(self,level,msg):
            raise AssertionError(msg)
    op=Pick()
    op.object=ob
    op.slot=ob.active_material_index
    op.area=area
    op.region=region
    op.view=area.spaces.active.region_3d
    op.kind="FACE"
    op.action="ADD"
    e=SimpleNamespace(type="LEFTMOUSE",value="PRESS",shift=False,
                      mouse_x=region.x+region.width//2,mouse_y=region.y+region.height//2)
    assert op.modal(ctx,e)=={"FINISHED"} and op.ended
    assert projection.rgba(graph.selected(mat).mask)[:,:,0].any()
    image=np.ones((256,256,4),np.float32)
    image[:,:,:3]=(.5,.25,.1)
    graph.initialize(mat,{1:graph.packed("Saved",image,color=True)},(.4,.4,.4))
    op.kind="COLOR"
    op.action="NEW"
    assert op.modal(ctx,e)=={"FINISHED"}
    fill=graph.selected(mat)
    assert fill.name=="Recolor" and fill.blend=="COLOR"
    assert np.allclose(fill.color,(.214,.051,.01),atol=.003)
    assert mask_tools.coverage(fill).min()>.99
    op.action="ADD"
    e.shift=True
    assert op.modal(ctx,e)=={"FINISHED"}
    assert mask_tools.coverage(fill).max()==0

bpy.ops.wm.read_factory_settings(use_empty=True)
verts=[(i,j,0) for j in range(2) for i in range(4)]+[(6,0,0),(7,0,0),(7,1,0),(6,1,0)]
mesh=bpy.data.meshes.new("Strip")
mesh.from_pydata(verts,[],[(0,1,5,4),(1,2,6,5),(2,3,7,6),(8,9,10,11)])
uv=mesh.uv_layers.new()
rects=[(0.,.125),(.125,.25),(.5,.625),(.75,.875)]
uv.uv.foreach_set("vector",np.array([[(a,0),(b,0),(b,1),(a,1)] for a,b in rects],np.float32).ravel())
mesh.update()
obj=bpy.data.objects.new("Strip",mesh)
ctx.collection.objects.link(obj)
ctx.view_layer.objects.active=obj
obj.select_set(True)
mat=bpy.data.materials.new("Strip")
mesh.materials.append(mat)
graph.initialize(mat,{},(.5,.5,.5))
mat.spp_size="256"

field=np.ones((256,256,4),np.float32)
field[:,:,:3]=(1,0,0)
field[:,64:128,:3]=(0,1,0)
field[:,128:160,:3]=(0,.5,.5)
field[:,192:224,:3]=(.9,.1,0)
field[:,240:,3]=0.
origin=graph.packed("Palette",field,color=True,alpha=True)
mat.spp_pick_source="LAYER"
paint=graph.add_layer(mat,"Paint",paint=origin)
mat.spp_tolerance=.01
mat.spp_feather=0.
def sample(action="MIX"):
    return color_pick.fill(obj,mat,0,(.5,.25,0),action)
assert np.allclose(color_pick.lookup(mesh,0,(.5,.25,0)),(.0625,.25))
assert np.allclose(color_pick.lookup(mesh,2,(2.8,.8,0)),(.6,.8))
assert sample()==paint
assert mask_tools.coverage(paint).sum()==112*256
mat.spp_feather=.3
sample()
fraction=mask_tools.coverage(paint)[:,201].mean()
assert .44<fraction<.64,fraction
mat.spp_tolerance=.2
sample()
assert mask_tools.coverage(paint).sum()==144*256
mat.spp_pick_limit="ISLAND"
sample()
assert mask_tools.coverage(paint).sum()==64*256
mat.spp_pick_limit="FACE"
sample("SUBTRACT")
assert mask_tools.coverage(paint).sum()==32*256
try:
    color_pick.pixels(origin,np.array([1.,.05]),256,.02,.1)
    raise AssertionError("Should skip invisible pixel")
except ValueError:
    pass
detail=np.ones((512,512,4),np.float32)
detail[0,0,:3]=0
small_image=graph.packed("Detail",detail)
mask,swatch=color_pick.pixels(small_image,np.array([.0001,.0001]),256,0,0)
assert not swatch.any() and mask[0,0]==.25 and mask.sum()==.25
mesh_maps.add(mat,0,field,"Test ID")
mat.spp_pick_source="ID"
mat.spp_pick_limit="MESH"
recolor=sample("NEW")
assert recolor.blend=="MIX" and mask_tools.coverage(recolor).sum()==64*256
recolor.color=(.2,.5,.7)
bpy.ops.wm.save_as_mainfile(filepath=str(root/"work"/"color_pick.blend"),check_existing=False)
bpy.ops.wm.open_mainfile(filepath=str(root/"work"/"color_pick.blend"))
mat=ctx.object.active_material
assert mat.spp_pick_source=="ID" and np.allclose(graph.selected(mat).color,(.2,.5,.7))
assert graph.selected(mat).mask.packed_file and mask_tools.coverage(graph.selected(mat)).sum()==64*256
addon.unregister()
print("PASS color and ID picking, viewport ray, UV barycentrics, tolerance, feather, region and persistence")
