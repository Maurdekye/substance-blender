"""Build an installable legacy add-on ZIP from a strict file list."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from hashlib import sha256

root = Path(__file__).resolve().parent
package = root / "io_scene_spp"
files = ["__init__.py", "activation.py", "unified.py", "archive.py", "archive_write.py",
         "spp_checksum.py", "document_write.py", "spp_layers.py", "spp_assets.py",
         "spp_save.py", "spp_bridge.py", "spp_export.py",
         "asset_search.py", "asset_query.py",
         "favorites.py",
         "fill_raster.py",
         "fast_strokes.py",
         "quick_match.py",
         "source_view.py",
         "fast_cache.py",
         "cache_view.py",
         "symmetry.py", "mirror_guide.py",
         "material_ink.py", "ink_panel.py",
         "material_sample.py", "material_picker.py",
         "vector_write.py",
         "vector_shapes.py", "vector_svg.py", "vector_ai.py", "vector_ui.py", "vector_assets.py",
         "uv_tiles.py",
         "id_maps.py", "id_select.py", "id_ui.py",
         "model_binding.py", "model_write.py",
         "scene_write.py", "mesh_capture.py", "project_create.py", "spp_fresh.py",
         "mat_recipe.py", "mat_apply.py", "mat_ui.py",
         "smart_fields.py", "smart_recipe.py",
         "color_links.py", "color_write.py",
         "geometry_masks.py", "geometry_ui.py",
         "output_template.py", "output_maps.py", "output_ui.py",
         "spp_bake.py", "document.py", "graph.py", "importer.py",
         "project.py", "projection.py", "replay.py", "scene.py", "textures.py",
         "channels.py", "effects.py", "exporter.py", "folders.py", "images.py",
         "library.py", "mask_tools.py", "mask_stack.py", "effect_ui.py", "patterns.py", "rebuild.py", "ui.py",
         "pattern_edit.py", "pattern_panel.py", "pattern_transform.py",
         "stencil_view.py", "stencil_move.py",
         "preset_read.py", "preset_shapes.py", "preset_import.py", "letters.py",
         "tip_stack.py", "brush_panel.py", "brush_pad.py", "brush_settings.py",
         "mask_file.py", "mask_presets.py", "smart_masks.py", "smart_ui.py",
         "mesh_bake.py", "mesh_maps.py", "projectors.py", "stencils.py",
         "anchors.py", "pick.py", "tips.py", "brush_assets.py", "padding.py",
         "mask_history.py", "fills.py", "selection.py", "paint_history.py", "blending.py",
         "color_pick.py", "slot_tools.py", "snapshot.py",
         "gestures.py", "quick.py", "sets.py", "shortcuts.py", "stack_tools.py",
         "topology.py", "surface.py", "finishes.py", "detail.py", "inks.py", "modes.py", "lighting.py", "studio.py", "targets.py", "thumbs.py", "tools.py", "workspace.py",
         "deck.py", "interaction.py", "drawkit.py", "interface.py", "palette.py", "popups.py", "shapes.py", "stamp_preview.py",
         "path_curve.py", "path_surface.py", "path_raster.py", "path_layers.py",
         "path_preview.py",
         "path_editor.py", "path_ui.py", "path_tool.py",
         "path_render.py",
         "particle_styles.py", "particle_sim.py", "project_base.py", "mat_starter.py", "stored_channels.py", "mask_fields.py", "mask_projection.py", "spp_plan.py", "particle_render.py", "particle_gpu.py",
         "particle_tool.py", "particle_ui.py", "particle_shelf.py", "material_preset.py",
         "region_raster.py", "region_components.py", "region_mesh.py", "region_paint.py", "region_gpu.py", "region_tool.py", "region_ui.py", "uv_repair.py",
         "hits.py", "drop.py", "shelf_drag.py", "uv_stamps.py", "drag.py", "order.py", "sheet.py", "sheet_shader.py", "sheet_render.py", "CREDITS.txt"]
out = root / "dist" / "substance-blender-0.48.0.zip"
out.parent.mkdir(exist_ok=True)
assert set(files)=={p.name for p in package.glob('*.py')}|{'CREDITS.txt'}
with ZipFile(out, "w") as z:
    for name in files:
        data = (package / name).read_bytes()
        if name.endswith(".py"):
            compile(data, name, "exec")
        entry = ZipInfo("io_scene_spp/" + name)
        entry.external_attr = 0o100644 << 16
        z.writestr(entry, data, compress_type=ZIP_DEFLATED)
with ZipFile(out) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == len(files)
print(out.name, sha256(out.read_bytes()).hexdigest())
