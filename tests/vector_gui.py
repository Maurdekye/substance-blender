"""Opt-in Blender window test. Run only in a disposable factory-startup process."""
from pathlib import Path
import sys
import bpy
import numpy as np

required = {"--factory-startup", "--disable-autoexec", "--enable-event-simulate", "--vector-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("See docs/format.md for the standalone graphical test command")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/'tests')]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, projection, sheet, sheet_render, targets, tools, workspace

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


from studio_events import button, canvas, center, drag, event, find_area, hit, run, undo

from tempfile import TemporaryDirectory
from io_scene_spp import vector_assets as art, vector_ui, thumbs
from vector_fixture import BADGE, illustrator

def brush():
    return ctx.tool_settings.image_paint.brush


def press(point,key):
    event(point)
    yield .08
    event(point,key,"PRESS")
    yield .1
    event(point,key,"RELEASE")
    yield .33


def active():
    return ctx.active_object.active_material


def exercise():
    with TemporaryDirectory() as folder:
        svg = Path(folder)/"Midnight badge.svg"
        ai = Path(folder)/"Two boards.ai"
        svg.write_bytes(BADGE)
        ai.write_bytes(illustrator())
        with workspace.override(ctx,find_area("VIEW_3D")):
            bpy.ops.mesh.primitive_plane_add(size=3,location=(0,0,3))
            assert bpy.ops.spp.new_material()=={"FINISHED"}
            active().spp_size = "512"
            assert bpy.ops.spp.workspace()=={"FINISHED"}
        yield 1.8
        assert deck.active(ctx)
        with workspace.override(ctx,find_area("VIEW_3D")):
            from mathutils import Quaternion
            rv = ctx.region_data
            rv.view_perspective = "ORTHO"
            rv.view_rotation = Quaternion()
            rv.view_location = (0,0,3)
            rv.view_distance = 3.
            rv.update()
            bpy.ops.ed.undo_push(message="Before vector")
            result = bpy.ops.spp.vector_art("EXEC_DEFAULT",True,filepath=str(svg),use="FILL")
            assert result=={"FINISHED"}
        yield .65
        layer = graph.selected(active())
        assert art.vector(layer.fill_image)
        expected = projection.rgba(layer.paint)
        old = layer.fill_image.name
        count = len(bpy.data.images)
        layers = len(active().spp_layers)
        pos = button(("VECTOR_EDIT",),deck.DOCK)
        yield from drag(pos)
        assert vector_ui.ICON in thumbs._icons
        yield from press(pos,"ESC")
        assert len(bpy.data.images)==count and len(active().spp_layers)==layers
        assert np.array_equal(expected,projection.rgba(graph.selected(active()).paint))
        yield from hit(("TAB","IMAGE"),deck.SHELF)
        image = bpy.data.images[old]
        pos = button(("ASSET","IMAGE_FILE",str(image.session_uid)),deck.SHELF)
        yield from press(pos,"RIGHTMOUSE")
        yield from press(pos,"ESC")
        assert len(bpy.data.images)==count
        pos = button(("VECTOR_EDIT",),deck.DOCK)
        yield from drag(pos)
        yield from press(pos,"RET")
        yield .5
        assert len(active().spp_layers)==layers+1
        assert not active().spp_layers[1].visible and graph.selected(active()).fill_image.name!=old
        yield from undo()
        assert len(active().spp_layers)==layers and graph.selected(active()).fill_image.name==old, (layers,len(active().spp_layers),[l.name for l in active().spp_layers])
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert bpy.ops.spp.vector_art(filepath=str(ai),use="BRUSH",board=2)=={"FINISHED"}
        yield .6
        assert ctx.mode=="PAINT_TEXTURE"
        assert art.vector(brush())
        assert art.packed(brush())[1]["board"]==2
        pos = button(("ASSET","LOCAL",brush().name),deck.SHELF)
        before = canvas()
        yield from press(pos,"RIGHTMOUSE")
        yield from press(pos,"ESC")
        assert np.array_equal(before,canvas())
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert bpy.ops.spp.vector_art(filepath=str(svg),use="STENCIL")=={"FINISHED"}
        yield .45
        from io_scene_spp import tip_stack
        assert tip_stack.screen(brush()) and art.vector(brush().get(tip_stack.IMAGE))
        assert not interaction._errors and not sheet_render._warned
        with workspace.override(ctx,find_area("VIEW_3D")):
            bpy.ops.object.mode_set(mode="OBJECT")
        yield .3
        print("PASS GUI vector fill, preview, cancel, shelf, undo, artboard brush and stencil",flush=True)


run(exercise())
