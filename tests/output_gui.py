"""Exercise the texture export dialog without losing the active brush."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy

required = {"--factory-startup","--disable-autoexec","--enable-event-simulate","--output-test"}
if bpy.app.background or bpy.data.filepath or not required.issubset(sys.argv):
    raise RuntimeError("Run in an isolated Blender window. See docs/format.md")

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root),str(root/"tests")]
import io_scene_spp as addon
from io_scene_spp import deck, graph, interaction, output_template as spec, output_ui, workspace
from studio_events import button, event, find_area, hit, run

addon.register()
ctx = bpy.context
ctx.preferences.view.show_splash = False


def exercise():
    with TemporaryDirectory(dir=root/"work") as scratch:
        source = Path(scratch)/"Example.spp"
        source.write_bytes(b"fixture")
        source.with_name("Example - Blender.spp").write_bytes(b"existing")
        with workspace.override(ctx,find_area("VIEW_3D")):
            bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,3))
            assert bpy.ops.spp.new_material()=={"FINISHED"}
            mat = ctx.active_object.active_material
            mat.spp_size = "256"
            mat.spp_uid = "15"
            mat.spp_set = "Denim"
            mat.spp_report = bpy.data.texts.new("Fixture")
            mat.spp_report["spp_document"] = "0"*64
            mat.spp_report["spp_file"] = str(source)
            assert bpy.ops.spp.workspace()=={"FINISHED"}
        yield 1.8
        yield from hit(("ADD","PAINT"))
        yield from hit(("TOOL","PAINT"),"VIEW_3D")
        image = graph.selected(mat).paint
        assert ctx.tool_settings.image_paint.canvas==image
        mat = ctx.active_object.active_material
        settings = ctx.scene.spp_output
        settings.directory = scratch
        settings.margin = 6
        outputs = [spec.Output("$textureSet_Base",spec.rgb("color")+spec.gray("alpha")),
                   spec.Output("$textureSet_ORM",spec.gray("ao")+spec.gray("rough")+spec.gray("metal")),
                   spec.Output("$textureSet_Normal",spec.rgb("dx"),16),
                   spec.Output("$textureSet_Height",spec.gray("height"),16)]
        preset = output_ui.create(settings,"Game textures",outputs)
        preset.index = 1
        settings.expand = True
        xy = button(("TOOL","EXPORT"),deck.DOCK)
        yield from hit(("TOOL","EXPORT"))
        yield .25
        assert ctx.mode=="PAINT_TEXTURE"
        event(xy,"ESC","PRESS")
        event(xy,"ESC","RELEASE")
        yield .5
        assert not list(Path(scratch).rglob("*.png"))
        assert ctx.tool_settings.image_paint.canvas==image
        yield from hit(("TOOL","EXPORT"))
        yield .35
        event(xy,"RET","PRESS")
        event(xy,"RET","RELEASE")
        yield 1.1
        assert ctx.mode=="PAINT_TEXTURE" and ctx.tool_settings.image_paint.canvas==image
        files = list(Path(scratch).rglob("*.png"))
        assert {p.stem for p in files}=={"Denim_Base","Denim_ORM","Denim_Normal","Denim_Height"},files
        assert not interaction._errors and source.read_bytes()==b"fixture"
        print("PASS GUI export dialog, cancel and confirm, four files and paint focus",flush=True)


run(exercise())
