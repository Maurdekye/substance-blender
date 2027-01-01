"""Exercise the add-on modal logic with Blender's 3D view matrices and synthetic events.
No GUI, window-system input, or external project required.
"""
import sys
from pathlib import Path
from types import SimpleNamespace
import bpy
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import io_scene_spp as addon
from io_scene_spp import graph,projection
addon.register()
obj=bpy.context.object
mat=bpy.data.materials.new("Box")
obj.data.materials.clear()
obj.data.materials.append(mat)
graph.initialize(mat,{},(.1,.1,.1))
mat.spp_size="256"
mat.spp_stamp=graph.packed("Dot",np.ones((16,16,4),np.float32),color=True,alpha=True)
area=next(a for a in bpy.context.screen.areas if a.type=="VIEW_3D")
region=next(r for r in area.regions if r.type=="WINDOW")
with bpy.context.temp_override(area=area,region=region):
    class TestPlacement:
        modal=projection.SPP_OT_project.modal
        def cancel(self,context):
            self.ended=True
        def report(self,level,message):
            print(level,message,flush=True)
    for mode in ("DECAL","ALPHA"):
        op=TestPlacement()
        op.obj=obj
        op.mat=mat
        op.area=area
        op.mode=mode
        op.factor=1
        op.angle=0
        op.region=region
        op.view=area.spaces.active.region_3d
        args=dict(shift=False,value='PRESS',mouse_x=region.x+region.width//2,
                  mouse_y=region.y+region.height//2)
        assert op.modal(bpy.context,SimpleNamespace(type="WHEELUPMOUSE",**args))=={"RUNNING_MODAL"}
        assert len(op.outline)==5 and op.factor>1
        assert op.modal(bpy.context,SimpleNamespace(type="LEFTMOUSE",**args))=={"FINISHED"}
        assert op.ended
        print(mode,op.outline)
    assert graph.selected(mat).mask
    print("PASS viewport ray cast, placement, scaling, stencil")
addon.unregister()
