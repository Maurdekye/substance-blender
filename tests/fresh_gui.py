"""Open and cancel the new-model chooser without losing the painting session."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--fresh-test"}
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
        source = Path(scratch)/"Vest.spp"
        source.write_bytes(b"existing")
        with workspace.override(ctx,find_area("VIEW_3D")):
            obj = ctx.active_object
            obj.name = "Vest"
            assert bpy.ops.spp.new_material()=={"FINISHED"}
            mat = obj.active_material
            mat.spp_size = "256"
            assert bpy.ops.wm.save_as_mainfile(filepath=str(Path(scratch)/"Outfit.blend"),relative_remap=False)=={"FINISHED"}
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
            assert area.spaces.active.params.filename=="Vest - Blender.spp"
            win.event_simulate(type="ESC",value="PRESS",x=30,y=30)
            win.event_simulate(type="ESC",value="RELEASE",x=30,y=30)
        yield .8
        assert len(ctx.window_manager.windows)==1
        assert ctx.mode=="PAINT_TEXTURE" and targets.session(ctx,mat)
        assert ctx.tool_settings.image_paint.canvas==image
        assert not interaction._errors
        assert source.read_bytes()==b"existing" and not source.with_name("Vest - Blender.spp").exists()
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
            assert space.params.filename=="Vest - Blender.spp"
            assert space.active_operator.bl_idname=="EXPORT_SCENE_OT_painter_model"
            assert space.active_operator.mode=="LAYERS"
            space.active_operator.mode = "MODEL"
            area.tag_redraw()
        yield .43
        win.event_simulate(type="ESC",value="PRESS",x=30,y=30)
        win.event_simulate(type="ESC",value="RELEASE",x=30,y=30)
        yield .85
        assert len(ctx.window_manager.windows)==1 and ctx.mode=="PAINT_TEXTURE"
        assert ctx.tool_settings.image_paint.canvas==image and not interaction._errors
        assert source.read_bytes()==b"existing" and not source.with_name("Vest - Blender.spp").exists()
        print("PASS GUI new model, Ctrl-click, fresh filename, cancellation and brush focus",flush=True)


run(exercise())
