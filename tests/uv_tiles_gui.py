"""Select local UV tiles in the dedicated workspace and keep paint targets separate."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--uv_tiles-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run in an isolated Blender window. See docs/format.md")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, uv_tiles, workspace
from tile_fixture import make
from studio_events import find_area, hit, run

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


def exercise():
    with TemporaryDirectory() as scratch:
        source = Path(scratch)/"Panels.spp"
        make(source)
        with workspace.override(ctx,find_area("VIEW_3D")):
            assert bpy.ops.import_scene.painter_spp(filepath=str(source),size="256",separate_tiles=True,
                                                    open_workspace=True,first_layer=True)=={"FINISHED"}
        yield 2.1
        obj = ctx.active_object
        assert len(obj.material_slots)==4
        if ctx.mode!="PAINT_TEXTURE":
            yield from hit(("TOOL","PAINT"),"VIEW_3D")
        assert ctx.mode=="PAINT_TEXTURE"
        initial = ctx.tool_settings.image_paint.canvas
        assert initial and obj.active_material_index==0
        if obj.spp_show_sets:
            yield from hit(("SETS",))
        images = [initial]
        for j in (1,2,3):
            yield from hit(("SET","SELECT",j))
            assert obj.active_material_index==j and ctx.mode=="PAINT_TEXTURE"
            assert uv_tiles.number(uv_tiles.location(obj.active_material))==(1002,1011,1012)[j-1]
            canvas = ctx.tool_settings.image_paint.canvas
            assert canvas and canvas not in images and canvas==graph.selected(obj.active_material).paint
            images.append(canvas)
        yield from hit(("SET","SELECT",0))
        assert ctx.tool_settings.image_paint.canvas==initial
        assert not interaction._errors
        print("PASS GUI tile strip with collapsed texture sets and four distinct targets",flush=True)


run(exercise())
