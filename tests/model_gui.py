"""Export a linked model through Blender’s actual file chooser in a test window."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--model-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run in an isolated Blender window. See docs/format.md")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, project, workspace
from studio_events import button, event, find_area, hit, run

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


def exercise():
    with TemporaryDirectory() as scratch:
        source = Path(scratch)/"Vest.spp"
        output = source.with_name("Vest - Blender.spp")
        with workspace.override(ctx,find_area("VIEW_3D")):
            obj = ctx.active_object
            obj.name = "Sleeve"
            obj.location = (2.,0.,3.)
            assert bpy.ops.export_scene.painter_model(filepath=str(source),size="256")=={"FINISHED"}
            before = source.read_bytes()
            assert bpy.ops.import_scene.painter_spp(filepath=str(source),size="256",restore=True)=={"FINISHED"}
            obj = ctx.active_object
            assert tuple(obj.location)==(2.,0.,3.)
            obj.location.x += .125
            mat = obj.active_material
            mat.spp_size = "256"
            assert bpy.ops.spp.workspace()=={"FINISHED"}
        yield 1.8
        yield from hit(("ADD","PAINT"))
        yield from hit(("TOOL","PAINT"),"VIEW_3D")
        image = graph.selected(mat).paint
        assert ctx.tool_settings.image_paint.canvas==image
        xy = button(("SAVE",),deck.DOCK)
        event(xy)
        yield .12
        event(xy,"LEFT_CTRL","PRESS",ctrl=True)
        yield .13
        event(xy,"LEFTMOUSE","PRESS",ctrl=True)
        yield .13
        event(xy,"LEFTMOUSE","RELEASE",ctrl=True)
        event(xy,"LEFT_CTRL","RELEASE")
        yield 1.2
        win,area = next((w,a) for w in ctx.window_manager.windows
                        for a in w.screen.areas if a.type=="FILE_BROWSER")
        with ctx.temp_override(window=win,area=area):
            space = area.spaces.active
            assert space.params.filename=="Vest - Blender.spp"
            assert space.active_operator.bl_idname=="EXPORT_SCENE_OT_painter_spp"
            assert space.active_operator.mesh_mode=="ORIGINAL"
            space.active_operator.mesh_mode = "SURFACE"
            area.tag_redraw()
        yield .43
        reg = next(r for r in area.regions if r.type=="WINDOW")
        with ctx.temp_override(window=win,area=area,region=reg):
            assert Path(bpy.path.abspath(space.active_operator.filepath)).resolve()==output.resolve()
            assert bpy.ops.file.execute()=={"FINISHED"}
        yield 1.5
        assert len(ctx.window_manager.windows)==1 and ctx.mode=="PAINT_TEXTURE"
        assert ctx.tool_settings.image_paint.canvas==image and not interaction._errors
        assert source.read_bytes()==before and output.is_file()
        with project.open_project(source) as a,project.open_project(output) as b:
            base,new = project.load(a),project.load(b)
            assert base.model_hash!=new.model_hash
            delta = new.surfaces[0].vertices-base.surfaces[0].vertices
            assert abs(float(delta[:,0].min())-.125)<.00001
        print("PASS GUI shape update from Texture Paint and retained brush focus",flush=True)


run(exercise())
