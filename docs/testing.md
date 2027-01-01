# Develop and test

Build the release ZIP with `python -B package.py`. The builder includes only the listed Python modules and credits. For background tests on Windows, set `BLENDER_BIN` to the Blender executable if you use a custom installation.

```powershell
.\test.ps1 -Script tests/action_test.py
.\test.ps1 -Script tests/stencil_view_test.py
.\test.ps1 -Script tests/brush_settings_test.py
.\test.ps1 -Script tests/tip_stack_test.py
.\test.ps1 -Script tests/workbench_test.py
.\test.ps1 -Script tests/pattern_ui_test.py
.\test.ps1 -Script tests/pattern_edit_test.py
.\test.ps1 -Script tests/mask_file_test.py
.\test.ps1 -Script tests/mask_geometry_test.py
.\test.ps1 -Script tests/smart_mask_test.py
.\test.ps1 -Script tests/mask_stack_test.py
.\test.ps1 -Script tests/effect_ui_test.py
.\test.ps1 -Script tests/region_test.py
.\test.ps1 -Script tests/region_paint_test.py
.\test.ps1 -Script tests/uv_repair_test.py
.\test.ps1 -Script tests/hits_test.py
.\test.ps1 -Script tests/drop_test.py
.\test.ps1 -Script tests/uv_stamp_test.py
.\test.ps1 -Script tests/order_test.py
.\test.ps1 -Script tests/sheet_test.py
.\test.ps1 -Script tests/palette_test.py
.\test.ps1 -Script tests/reader_test.py
.\test.ps1 -Script tests/projection_test.py
.\test.ps1 -Script tests/placement_test.py
.\test.ps1 -Script tests/stroke_test.py
.\test.ps1 -Script tests/mask_test.py
.\test.ps1 -Script tests/export_test.py
.\test.ps1 -Script tests/projector_test.py
.\test.ps1 -Script tests/clip_test.py
.\test.ps1 -Script tests/mesh_test.py
.\test.ps1 -Script tests/pick_test.py
.\test.ps1 -Script tests/anchor_test.py
.\test.ps1 -Script tests/transfer_test.py
.\test.ps1 -Script tests/tip_test.py
.\test.ps1 -Script tests/padding_test.py
.\test.ps1 -Script tests/history_test.py
.\test.ps1 -Script tests/batch_test.py
.\test.ps1 -Script tests/fill_test.py
.\test.ps1 -Script tests/shadow_test.py
.\test.ps1 -Script tests/panel_test.py
.\test.ps1 -Script tests/selection_test.py
.\test.ps1 -Script tests/paint_history_test.py
.\test.ps1 -Script tests/material_brush_test.py
.\test.ps1 -Script tests/blend_test.py
.\test.ps1 -Script tests/color_pick_test.py
.\test.ps1 -Script tests/slot_test.py
.\test.ps1 -Script tests/snapshot_test.py
.\test.ps1 -Script tests/screen_test.py
.\test.ps1 -Script tests/target_test.py
.\test.ps1 -Script tests/stack_tools_test.py
.\test.ps1 -Script tests/quick_test.py
.\test.ps1 -Script tests/gesture_test.py
.\test.ps1 -Script tests/tool_test.py
.\test.ps1 -Script tests/detail_test.py
.\test.ps1 -Script tests/ink_test.py
.\test.ps1 -Script tests/modes_test.py
.\test.ps1 -Script tests/lighting_test.py
.\test.ps1 -Script tests/surface_test.py
.\test.ps1 -Script tests/topology_test.py
```

To check a folder of .spp copies, run `.\test.ps1 -Script tests/compat_test.py -Inputs 'samples'`. It checks material IDs, channel numbering and placement, finite packed pixels, original row counts and editable rebuilds at 256 px. For a corpus that includes an intentionally unsupported document version 4294967295, add `,'--future'` after the folder name. Other read errors fail the test.

To exercise native import and save/reload, put copies of your own projects in the ignored `samples/` directory and run `.\test.ps1 -Script tests/sample_test.py`. Run `tests/stack_test.py`, `tests/bitmap_test.py` or `tests/compare_test.py` in the same way to inspect reconstruction, bitmap copies and color differences. Use `tests/brush_import_test.py` to check stored tips and pressure, `tests/other_test.py` to verify unassigned sets, `tests/map_import_test.py` for embedded mesh maps, and `tests/retarget_test.py` with a project containing recorded marks and saved base color to compare shifted and original geometry. The optional standalone check `python -B tests/inspect_samples.py --full` requires NumPy. Check mask actions after reopening with `tests/mask_import_test.py`. Pass `-Inputs '--individual'` to split recorded paint actions. Use `tests/spare_levels_test.py` to check saved Levels in unassigned stacks and `tests/mapping_import_test.py` for recorded UV and projector mapping. Use `tests/paint_import_test.py` to split recorded colors and compare a Cycles bake before and after. Use `tests/binding_import_test.py` for manual slot matching and color picking on a shifted copy, and `tests/snapshot_import_test.py` to compare eight baked channels across reloads. Use `tests/import_workspace_test.py` for import-time reconstruction and UV diagnostics, and `tests/parity_test.py` to compare saved and rebuilt channels on occupied UVs. Add `-Inputs '--correct'` to the latter to check saved-detail correction. Use `tests/surface_import_test.py` to check supported tiled materials and `tests/polygon_import_test.py` for restored faces, UVs and part IDs. Use `tests/pattern_import_test.py` to measure preview, regeneration and occupied UV changes on 1024 px masks. Use `tests/smart_import_test.py` to apply seam and fade presets and count visible pixels per set. Use `tests/region_import_test.py` to check region selection, quad connectivity, first-tile coverage and mask writes on each set. No project files are distributed.

For interactive studio and preview checks, see [Blender window tests](format.md#blender-window-tests).
