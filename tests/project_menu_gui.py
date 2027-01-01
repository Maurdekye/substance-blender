"""Opt-in window test for the export menu, its file selector and brush focus."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--project_menu-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run in an isolated Blender window. See docs/format.md")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, targets, workspace
from studio_events import button, event, find_area, hit, run

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


def exercise():
    with TemporaryDirectory() as scratch:
        source = Path(scratch)/"Example.spp"
        source.write_bytes(b"fixture")
        source.with_name("Example - Blender.spp").write_bytes(b"existing")
        with workspace.override(ctx,find_area("VIEW_3D")):
            bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
            assert bpy.ops.spp.new_material()=={"FINISHED"}
            mat = ctx.active_object.active_material
            mat.spp_size = "256"
            mat.spp_uid = "15"
            mat.spp_report = bpy.data.texts.new("Fixture")
            mat.spp_report["spp_document"] = "0"*64
            mat.spp_report["spp_file"] = str(source)
            assert bpy.ops.spp.workspace()=={"FINISHED"}
        yield 1.8
        yield from hit(("ADD","PAINT"))
        yield from hit(("TOOL","PAINT"),"VIEW_3D")
        image = graph.selected(mat).paint
        assert ctx.tool_settings.image_paint.canvas==image
        xy = button(("MENU","export"),deck.DOCK)
        yield from hit(("MENU","export"))
        yield .2
        # The first entry appears below the pointer near the window corner.
        # A release over it must not execute it until it is clicked.
        assert len(ctx.window_manager.windows)==1
        event(xy,"LEFTMOUSE","PRESS")
        yield .14
        event(xy,"LEFTMOUSE","RELEASE")
        yield 1.3
        chooser, = [(w,a) for w in ctx.window_manager.windows
                     for a in w.screen.areas if a.type=="FILE_BROWSER"]
        win,area = chooser
        with ctx.temp_override(window=win,area=area):
            assert area.spaces.active.params.filename=="Example - Blender 2.spp"
            win.event_simulate(type="ESC",value="PRESS",x=30,y=30)
            win.event_simulate(type="ESC",value="RELEASE",x=30,y=30)
        yield .8
        assert len(ctx.window_manager.windows)==1
        assert ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat)
        assert ctx.tool_settings.image_paint.canvas==image
        assert not interaction._errors
        assert source.read_bytes()==b"fixture" and len(list(Path(scratch).iterdir()))==2
        # Ctrl-click Save should open the same non-overwrite .spp chooser.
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
            assert space.params.filename=="Example - Blender 2.spp"
            assert space.active_operator.bl_idname=="EXPORT_SCENE_OT_painter_spp"
            space.active_operator.mode = "EDITED"
            area.tag_redraw()
        yield .43
        win.event_simulate(type="ESC",value="PRESS",x=30,y=30)
        win.event_simulate(type="ESC",value="RELEASE",x=30,y=30)
        yield .85
        assert len(ctx.window_manager.windows)==1 and ctx.mode=="PAINT_TEXTURE"
        assert ctx.tool_settings.image_paint.canvas==image and not interaction._errors
        assert source.read_bytes()==b"fixture" and len(list(Path(scratch).iterdir()))==2
        print("PASS GUI project menu, Ctrl-click, fresh filename, cancellation and brush focus",flush=True)


run(exercise())
