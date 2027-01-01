"""Region mask behavior for adjacent faces, seams and disconnected geometry."""
from pathlib import Path
from types import SimpleNamespace
import sys
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,pick,mask_tools,projection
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
    e.shift=True
    assert op.modal(ctx,e)=={"FINISHED"}
    assert not mask_tools.coverage(graph.selected(mat)).any()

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
for n,kind in enumerate(("FACE","ISLAND","MESH","OBJECT"),1):
    result=pick.mask_for_face(obj,0,256,kind)
    assert result.sum()==n*256*32,(kind,result.sum())
layer=pick.fill(obj,0,"MESH","ADD")
pick.fill(obj,1,"FACE","SUBTRACT")
assert mask_tools.coverage(layer).sum()==2*256*32
pick.fill(obj,3,"FACE","MIX")
assert mask_tools.coverage(layer).sum()==256*32
addon.unregister()
print("PASS viewport pick, UV seam, connected component, face, add, subtract and replace")
