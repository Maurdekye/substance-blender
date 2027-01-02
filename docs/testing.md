# Develop and test

Build the release ZIP with `python -B package.py`. The builder includes only the listed Python modules and credits. See [Windows x64 builds](fast-import.md) to compile the optional library and compare both import paths and raw stroke buffers. For background tests on Windows, set `BLENDER_BIN` to the Blender executable if you use a custom installation.

```powershell
.\test.ps1 -Script tests/native_batch_test.py
.\test.ps1 -Script tests/source_open_test.py
.\test.ps1 -Script tests/source_open_import_test.py -Inputs samples
.\test.ps1 -Script tests/original_mask_import_test.py -Inputs samples
.\test.ps1 -Script tests/fast_cache_test.py
.\test.ps1 -Script tests/fast_strokes_test.py
.\test.ps1 -Script tests/fill_raster_test.py
.\test.ps1 -Script tests/cache_view_test.py
.\test.ps1 -Script tests/cache_view_import_test.py -Inputs samples
.\test.ps1 -Script tests/symmetry_test.py
.\test.ps1 -Script tests/material_sample_test.py
.\test.ps1 -Script tests/material_ink_test.py
.\test.ps1 -Script tests/mat_layers_test.py
.\test.ps1 -Script tests/smart_recipe_test.py
.\test.ps1 -Script tests/color_link_test.py
.\test.ps1 -Script tests/reconstruction_test.py
.\test.ps1 -Script tests/rebuild_folder_test.py
.\test.ps1 -Script tests/geometry_test.py
.\test.ps1 -Script tests/projected_mask_test.py
.\test.ps1 -Script tests/path_geometry_test.py
.\test.ps1 -Script tests/path_layer_test.py
.\test.ps1 -Script tests/preset_test.py
.\test.ps1 -Script tests/material_preset_test.py
.\test.ps1 -Script tests/particle_test.py
.\test.ps1 -Script tests/letter_test.py
.\test.ps1 -Script tests/project_write_test.py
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
.\test.ps1 -Script tests/id_select_test.py
.\test.ps1 -Script tests/uv_tiles_test.py
.\test.ps1 -Script tests/vector_test.py
.\test.ps1 -Script tests/vector_write_test.py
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
.\test.ps1 -Script tests/adaptive_test.py
.\test.ps1 -Script tests/favorites_test.py
.\test.ps1 -Script tests/asset_search_test.py
.\test.ps1 -Script tests/paint_group_test.py
.\test.ps1 -Script tests/ink_test.py
.\test.ps1 -Script tests/modes_test.py
.\test.ps1 -Script tests/lighting_test.py
.\test.ps1 -Script tests/surface_test.py
.\test.ps1 -Script tests/topology_test.py
```

To check a folder of .spp copies, run `.\test.ps1 -Script tests/compat_test.py -Inputs 'samples'`. It checks material IDs, channel numbering and placement, finite packed pixels, original row counts and editable rebuilds at 256 px. Every project should open. Use copies of trusted files and keep them outside the repository’s tracked files.

To exercise native import and save/reload, put copies of your own projects in the ignored `samples/` directory and run `.\test.ps1 -Script tests/sample_test.py`. Run `tests/stack_test.py`, `tests/bitmap_test.py` or `tests/compare_test.py` in the same way to inspect reconstruction, bitmap copies and color differences. Use `tests/brush_import_test.py` to check stored tips and pressure, `tests/other_test.py` to verify unassigned sets, `tests/map_import_test.py` for embedded mesh maps, and `tests/retarget_test.py` with a project containing recorded marks and saved base color to compare shifted and original geometry. The optional standalone check `python -B tests/inspect_samples.py --full` requires NumPy. Check mask actions after reopening with `tests/mask_import_test.py`. Pass `-Inputs '--individual'` to split recorded paint actions. Use `-Inputs '--individual','--folders','samples','more-copies'` to include additional folders and deduplicate files by content. Use `tests/spare_levels_test.py` to check saved Levels in unassigned stacks and `tests/mapping_import_test.py` for recorded UV and projector mapping. Use `tests/paint_import_test.py` to split recorded colors and compare a Cycles bake before and after. Use `tests/binding_import_test.py` for manual slot matching and color picking on a shifted copy, and `tests/snapshot_import_test.py` to compare eight baked channels across reloads. Use `tests/import_workspace_test.py` for import-time reconstruction and UV diagnostics, and `tests/parity_test.py` to compare saved and rebuilt channels on occupied UVs. Add `-Inputs '--correct'` to the latter to check saved-detail correction. Use `tests/surface_import_test.py` to check supported tiled materials and `tests/polygon_import_test.py` for restored faces, UVs and part IDs. Use `tests/pattern_import_test.py` to measure preview, regeneration and occupied UV changes on 1024 px masks. Use `tests/smart_import_test.py` to apply seam and fade presets and count visible pixels per set. Use `tests/region_import_test.py` to check region selection, quad connectivity, first-tile coverage and mask writes on each set. No project files are distributed.

For interactive studio and preview checks, see [Blender window tests](format.md#blender-window-tests).

## Test shared colors

Run `.\test.ps1 -Script tests/color_link_import_test.py` with trusted copies in `samples/`. It checks a live color edit on supported existing references, adds linked fills to each distinct project, saves a Blender file, writes a project copy, checks the saved map and reopens the project. The next save with no edits must match that file byte for byte. Finally it detaches a fill, duplicates its source, edits the colors separately and checks another project copy. The original hash must stay unchanged.

For the interactive test, see the [Blender window commands](format.md#blender-window-tests). The test opens a shared swatch, links a second fill, checks undo and redo, navigates to the source and detaches a link.

## Separate reconstruction from stored pixels

By default, `tests/measure_rebuild.py` excludes direct copies of stored inputs. Add `--saved-inputs` to include the isolated-layer fallback used in the workspace. It prints a `RESTORED_INPUT` line for every affected channel, with project and set numbers. Direct recovery measures how close Blender’s displayed result is to the saved image. It cannot show that the original simulation or material graph was reproduced.

## Test geometry masks and the saved maps

```powershell
.\test.ps1 -Script tests/geometry_import_test.py -Inputs 'samples'
.\test.ps1 -Script tests/measure_rebuild.py -Inputs 'samples'
```

The first test deduplicates by file content, checks mesh labels and the independence of a new painted and geometry mask on all texture sets, then saves a .blend and one single-tile project copy per project. It checks the source records as well as the reconstructed selection. The separate [graphical test](format.md#blender-window-tests) paints on a second surface behind an excluded front piece. It checks that the brush hit only the back piece, then undoes the stroke.

The second test logs one row per available saved channel on occupied UVs at 256 × 256. Each row contains the project and material indices, channel, mode, pixel count, mean and 95th percentile absolute differences, then the saved and rebuilt means and standard deviations. The summary weights each map equally. A project without a saved image for a channel cannot supply a comparison for it. These numbers measure reconstruction before editing. They do not measure whether Painter renders an exported project correctly.

## Test paths and ribbons

The geometry test checks point data, fitting, pressure, mirroring and seam coverage. The layer test revises a path after saving and reopening the scene. It verifies masks, source images and preservation of later edits. To include real projects, run the following on **copies** in your local samples folder.

```powershell
.\test.ps1 -Script tests/path_import_test.py -Inputs 'samples'
```

Pass additional folders as separate arguments. The script deduplicates by content. It draws a known line on a face inside tile 1001 of each texture set and checks low-coverage results against a larger render. It adds a second path on a mask in one set per project. It then reopens the .blend, exports an .spp copy, reimports that file, checks the layer count and compares the chosen set’s saved color and rebuilt mask. Keep the [project round trip](#project-round-trips) as a separate test.

The [window tests](format.md#blender-window-tests) check point placement, handle movement, selected points, hiding the old stroke, cancel, undo and editing in both views. The GPU test compares live placement and tiled baking against a CPU render on split UVs and a curved surface. Neither comparison uses Painter as its renderer.

## Test particle paint

Run the following on local copies of projects. Duplicate files are skipped by content.

```powershell
.\test.ps1 -Script tests/particle_import_test.py -Inputs 'samples'
```

The script checks that the particle solver deposits ink on every texture set. The synthetic test separately checks disconnected parts. For each unique project, it paints a layer and its mask on one set, saves and reloads the .blend, exports a new .spp at 256 px and reimports that file. It compares the cached color and the recovered paint and mask pixels. It verifies the original file digest again after the test.

The [Blender window tests](format.md#blender-window-tests) cover particle gestures, a fast sweep, cancellation, undo, imported cards, both views, mask ink, CPU and GPU rendering, and 4K output. Use a disposable Blender process.

## Test a brush library

The preset and lettering tests run on original synthetic files. To include real brush files, supply a folder of local copies with `.\test.ps1 -Script tests/preset_test.py -Inputs 'samples/brushes'`. This checks import, repeat import, saved settings and packed images after reloading the scene. The folder can contain up to 512 files at the default 256 px. Use `.\test.ps1 -Script tests/material_preset_test.py -Inputs 'samples/brushes'` to include fill materials, dynamic particle settings and reimport of a mixed batch.

To test actual paint marks, run the following in a disposable Blender process. Leave the window alone during input simulation. Replace the folder argument with your own path.

```text
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/preset_batch_gui.py -- --preset-batch-test --brush-folder=samples/brushes
```

The test activates each readable brush on a sphere. Particle tools use their static Blender stamp in this particular test. Draw brushes use a 108 px radius and must leave a mark in each view. Smudge tools must change a colored checkerboard. The test logs unsupported files separately. These are functional checks. They do not compare strokes to the Painter application.

## Texture templates

```powershell
.\test.ps1 -Script tests/output_test.py
.\test.ps1 -Script tests/output_import_test.py -Inputs 'samples'
.\test.ps1 -Script tests/output_library_test.py -Inputs 'my-local-output-templates'
```

The [synthetic test](../tests/output_test.py) decodes the generated PNGs independently of Blender’s image loader. It checks CRCs, bit depth, sRGB tagging, channel order, straight alpha, naming, direct and converted maps, explicit image assignment, mesh map blending, duplicate output names and overwrite refusal. The [project test](../tests/output_import_test.py) opens each distinct project, applies a known fill to all sets and checks texture output after saving and reopening a Blender scene. The [library test](../tests/output_library_test.py) needs a folder of local revision 5 PNG templates. A missing input is counted before assigning test images. The [window check](../tests/output_gui.py) exercises cancel and confirm from Texture Paint.

## Project round trips

Use local, trusted copies in a project folder. The command below tests every distinct file in the folder. It compares SHA-256 values to detect duplicates. Case generation stops on an error. The comparison step records failures and continues to the next case. Use a new directory for each retained set of cases. Allow room for two permanent copies of each project plus temporary working files.

```powershell
.\test.ps1 -Script tests/project_copy_test.py -Inputs 'samples','--cases=work/cases'
.\test.ps1 -Script tests/compare_projects.py -Inputs 'work/cases','--local-only'
python -B tests/verify_spp.py work/cases
.\test.ps1 -Script tests/surface_copy_test.py -Inputs 'samples'
.\test.ps1 -Script tests/edited_copy_test.py -Inputs 'samples'
.\test.ps1 -Script tests/blend_copy_test.py -Inputs 'samples'
```

- [Project copy](../tests/project_copy_test.py) imports the scene at 256 px, saves an unmodified copy and verifies exact file equality, checks refusal to overwrite and validates the source identity. It paints a fixed asymmetric RGBA patch, cuts out a rectangle with a mask, saves a Blender scene, reopens it and writes editable and combined copies. The test reimports the copies, compares pixels to the pre-export bake, inspects the original rows and re-edits the exported stamp. It also verifies the input checksum and the cached payloads on other UV tiles. With `--cases`, an available single-tile material is selected for comparison. Run again without that option to test the default material, including a multi-tile case.
- [Channel and layer editing](../tests/project_layer_test.py) accepts one or more local project filenames with `-Inputs`. It tests nesting, editing the reopened bitmap, changing the original uniform values, 16-bit height and normal images, mask effects, separate stroke coverage and stable layer IDs across a Blender save and reload.
- [Material copies](../tests/surface_copy_test.py) saves a fabric with a mask effect, tint and channel-specific opacity plus a translucent stroke. It compares each input and the recomposed material before and after two rounds of editing. This includes a change to the height and normal strengths.
- [Edited sources](../tests/edited_copy_test.py) selects a single-tile material and changes a recovered fill. The default mode must stop without writing a partial project. With **Bake edited layers** the original must appear in a disabled folder. All unaffected records must survive. The test reports how many files had a suitable material.
- [Blend copies](../tests/blend_copy_test.py) checks adjusted folders, a disabled mask over active strokes, several color and data blends and a local solo preview. It checks the full-stack color, roughness and normal result. For additive height, the original reconstructed surface can differ from the saved cache before editing. The test measures that gap first, compares the saved result and the additive change against the analytic stroke, then checks the corrected result and hides the stroke again. For each of these tests, an unchanged save must match byte for byte and the original file must retain its digest.
- [Project menu](../tests/project_menu_gui.py) exercises Ctrl-click Save and cancel in the Painter workspace, checks a filename collision and verifies the canvas and paint mode after dismissal.
- [Independent HDF5 validation](../tests/verify_spp.py) uses separate Python with h5py and NumPy. It compares original payloads in 4 MiB strips, checks added resources and their references, and inspects the document tree with the add-on’s own decoder. After removing the new layer, the document must equal the source. This fixed test expects a material with a Base Color channel.
- [Image comparison](../tests/compare_projects.py) with `--local-only` checks the embedded paint, mask and current preview against the input and the Blender bake. It never substitutes a local result for a missing Painter reference.

### Optional Painter comparison

Use a trusted, licensed Painter installation with the Python layer stack API. No Painter component is needed to use the add-on. Keep all case files private. Start from a closed project, use the absolute path of the [reference script](../tests/painter_reference.py) and choose one generated case directory containing `case.json`. In Painter’s Python console, run the following with those paths filled in.

```python
import runpy
reference = runpy.run_path(r"<absolute path to tests/painter_reference.py>")["run"]
case = r"<absolute path to one case directory>"
reference(case)
```

Wait for the saved comparison message. Inspect the disposable working project, then close it without saving. Run `reference(case, check_export=True)` with no other project open. The first invocation uses a separate copy of the original and applies the same paint and mask through Painter’s [fill layer](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/layerstack-module/layers-and-effects/fill) and [resource APIs](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/resource). The second opens a copy of Blender’s output without adding another layer. Both [render the same channel](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/export) and [save a separate project](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/project). Each requires a fresh output subdirectory.

After both runs, close the disposable project and run the following command with the case’s actual directory. Use the parent folder once all cases have both references.

```powershell
.\test.ps1 -Script tests/compare_projects.py -Inputs 'work/cases/<case directory>'
```

This compares layer order, labels, visibility, masks, embedded images and 256 px Base Color. The pixel check allows one 8-bit level per component. It reports the mean, 95th percentile and maximum absolute difference before asserting. The encoded file bytes may differ because Painter can change internal IDs, metadata and storage layout. This reference procedure has not yet been run in Painter.

### Compare every generated case in Painter

Use a trusted installation with the Python layer stack API in a dedicated, empty Painter session. Let the test finish before interacting with that session. It makes two working copies and two saved projects per case, in addition to the files already created in Blender. Check free disk space first. Each case requires fresh **painter** and **reopened** subdirectories. Keep the projects and reports private.

In the Painter Python console, point the script at the parent folder of the generated cases.

```python
import runpy
reference = runpy.run_path(r"<absolute path to tests/painter_reference.py>")
status = reference["run_batch"](r"<absolute path to work/cases>")
```

The runner checks every case and its input hashes before opening the first one. It applies the fixed edit to a copy of the source and renders it. It then opens a copy of Blender’s export and renders it without adding a second layer. For each pass it uses the [Painter project API](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/project) to save a new result. It will only close the expected test output when the path matches, the file is present, the export exists and the project reports no unsaved edits. A change of active project or a failed native step stops the batch. Inspect the current project before closing anything manually.

Wait for **All reference projects saved** and check `status["finished"]`. Then run the following in the repository.

```powershell
.\test.ps1 -Script tests/compare_projects.py -Inputs 'work/cases','--report=work/native-results.json'
```

The comparison visits every case, records a pass or error with available pixel statistics and returns failure if any case failed. Choose a fresh report name. With `--local-only` the report marks `native` false and omits all Painter results. The simulated callback test in [native_batch_test.py](../tests/native_batch_test.py) covers the queue, unsaved work, changed inputs, collisions and unexpected project switches. It does not run Painter. The native workflow still needs verification.

## Smart mask libraries and edits

`tests/smart_recipe_test.py` builds two original mask files with different record encodings. It checks batch import, malformed input, duplicate names, search, field continuity, assigned and generated maps, edits, portable masks and .blend reload. Use `-Inputs 'samples'` to apply each local .spmsk in a folder to a synthetic material. The output counts distinct previews and nonuniform masks. Neither count measures visual agreement with the Painter application.

`tests/smart_recipe_import_test.py` takes project folders as arguments. It deduplicates by file content, applies the same generated mask on every assigned set, edits Levels and paints a stripe over a generated input. It writes a temporary project, reloads every edited set and compares mask pixels. The test also unpacks supported original procedural masks and checks the backup. Original files are hashed before and after.

For the disposable window test use `tests/smart_recipe_gui.py` with `--smart_recipe-test` and the same isolated launch procedure as the other event tests. It exercises shelf filtering, a live pattern control, replacement, undo and UV application.

## Layered materials

Run `tests/mat_layers_test.py` with optional folders of local .spsm files. It checks original synthetic groups in both record encodings, the starter shelf, duplicate detection, failed insertion, independent masks, editable colors and reopening the .blend after removing the fixtures. The optional library check applies each local preset, measures nonuniform masks and counts different shelf previews.

Run `tests/mat_layers_import_test.py` with folders of .spp copies. Each distinct project receives a five-row synthetic material on every texture set. The test changes the color, per-channel opacity, generated mask opacity and painted pixels. It writes a new .spp, reads the serialized folder structure, reimports the result and checks names, depth, color, opacity and two masks per set. It also verifies the original files by digest.

Use `tests/mat_layers_gui.py` with `--mat_layers-test` in the same disposable graphical setup as the other simulated window tests. It covers click, cancellation, undo and redo, moving to another texture set, painting a folder through a black mask and dropping on UVs. `tests/preview_gui.py` compares the two new four-color prints against Cycles after dye edits.

## New projects from a model

Run `tests/fresh_test.py` in a clean background Blender session. Optional arguments are folders of local .spt templates. A synthetic template is always checked. To keep the results, pass `--cases=work/new-model` after Blender’s argument separator and choose a new private directory. Use `python tests/verify_new.py work/new-model` with a separate local h5py installation to check every container, dataset checksum, texture set, bitmap URL and cache link. Only run that audit on your own test outputs.

The synthetic model uses a mirrored, rotated mesh, a second mesh with subdivision, multiple slots, two UV sets, a color attribute, image and alpha links, and a layered material. Other checks cover an n-gon, rejected UVs and links, non-overwrite behavior, comparing combined and layered caches, reimport, byte-identical second save and a subsequent name edit.

Run `tests/fresh_import_test.py` on folders of private .spp copies. For every distinct file it imports the model, adds a fixed masked fill to each used set, writes a new project independent of the source, checks normalized positions and corner UVs, reopens, changes the name and opacity, exports again and verifies those changes. It checks that each original digest stays the same.

Use `tests/fresh_gui.py` with `--fresh-test` in the isolated window setup described in [Format notes](format.md). The test opens the chooser from Export and Ctrl-click Save, checks the non-overwriting suggestion and returns to the active brush after cancellation. These checks establish local interoperability. Opening the new projects in native Painter still needs a separate test.


## Linked mesh tests

Run `tests/model_test.py` to exercise shape keys, original placement, working UV maps, rejected topology and saving a changed pose and layer name after reopening the .blend. Use `tests/model_gui.py` with `--model-test` in the disposable graphical setup. The test uses a synthetic model, Ctrl-clicks Save from Texture Paint, chooses a surface update and submits Blender’s file selector.

`tests/model_import_test.py` takes private folders of .spp copies. It checks an untouched save, applies the same deformation, UV and point color edits to each model, compares all retained dataset checksums, then reopens in separate parts with polygon recovery and performs a second unchanged save. Both unchanged copies must be byte-identical to their inputs.


## Color ID tests

Use `tests/id_select_test.py` for point and corner colors, baked maps, color matching, swatch editing, copy and paste, making a selection paintable and reopening a packed .blend. The [window command](format.md) for `id_select_gui.py` uses the mask icon in Texture Paint, picks through the two views, cancels, removes a swatch, adjusts output, undoes and paints on the converted result.

Run `tests/id_select_import_test.py` with the folders of private project copies. It takes up to two common ID colors in each set, adjusts four selection controls and effect opacity, saves and reopens the .blend and exports all sets to a new .spp. It verifies the reopened layer, mask and source digest and reports the largest absolute mask difference. The swatches remain editable in Blender. The .spp check covers the resulting pixels.

## Multi-tile projects

`tests/uv_tiles_test.py` creates colored panels with four tiles. It checks tile-specific maps and texture names, changes one UV, reopens a packed .blend and verifies a linked .spp copy. It then edits reconstructed layers on all four tiles and checks the layered and combined results. A second generated document has six tiles with gaps and no origin. Run `tests/uv_tiles_gui.py` with `--uv_tiles-test` to exercise the tile strip and the four brush targets in a disposable window.

`tests/uv_tiles_import_test.py` uses supplied private folders of project copies. It checks a byte-identical unchanged surface save, then applies a fill with a known mask and opacity on each local canvas. The test reopens the result, compares the original records, checks which rows each tile sees and measures the maximum mask difference.

`tests/vector_test.py` builds a vector badge and two simple PDF-compatible path pages. It checks shape coverage, holes, curves, opacity, a fixed crop, page order and invalid data. It saves a .blend, removes the temporary inputs and edits again after opening it. The graphical test `tests/vector_gui.py` uses `--vector-test` to check the artwork preview, cancellation, right-click, undo, brushes and stencil activation.

`tests/vector_import_test.py` takes folders of .spp copies. It checks that a no-edit copy matches byte for byte, then creates a cropped version with one path hidden and a known mask. On reimport it compares source records, color multiplied by alpha, alpha, mask and opacity on every set. The vector option is enabled here. Revisions 82 and 91 are checked for actual vector sources and the other revisions for bitmap fallback. A project with one compatible named Illustrator fill also exercises its pages.

`tests/vector_write_test.py` creates original SVG and PDF-path artwork, applies a crop and a separate brush change, reopens a .blend and exports a model with and without vector sources. It checks that new SVGs contain only drawing data, that the brushed fill is an image and that a second layer edit still writes a vector. Pass `--cases=work/vector-examples` to retain the generated files in a new folder. Run `python -B tests/verify_new.py work/vector-examples` with h5py to independently open the containers, read all datasets and check bitmap and vector links.

## Material picker

`tests/material_sample_test.py` paints Blender strokes on a color image, a mask and a coverage image. It checks the color transfer, all eight material fields and the effect of switching materials before and after a stroke, including repacking.

The graphical test `tests/material_picker_gui.py` uses `--material_picker-test` in a disposable factory-startup window with simulated events. It checks the foremost of two overlapping faces, an independent UV sample, selected channels, cancel, the shortcut and toolbar, painting, undo and mask ink.

`tests/material_sample_import_test.py` takes folders of .spp copies. It reads fixed texels of saved maps and uses defaults for missing channels. On every set it pins and recalls the material, applies it to a fixed feathered disk, saves and reopens the result and checks each value, coverage, previous stack and mesh. It also compares an unchanged export byte for byte. This background test exercises the data path separately from the graphical picker.

## Material brush

`tests/material_ink_test.py` changes channel switches, paints an actual stroke, saves several materials, opens a .blend and paints again. It checks channel isolation, limits on pins and malformed entries. `tests/ink_panel_gui.py` uses `--ink_panel-test` with simulated clicks and drags in an isolated window. It covers value preview and cancellation, material selection, undo and interaction with a mask.

## Mirror check

Run `tests/mirror_test.py` in a factory-startup background process. It compares the alpha of a 3D paint stroke with the same stroke reflected along X, Y and both axes, then checks the original one-sided result again. The button state alone cannot establish that painting was mirrored. The isolated graphical test `tests/mirror_gui.py` uses `--mirror-test` and simulated pointer events.


Run `tests/adaptive_gui.py` with `--adaptive-test` for a half-erased mask, 2D pixel checks and undo. Run `tests/quick_match_gui.py` with `--quick_match-test` for fast mode, repeated snapshots, CPU fallback and undo. For a timing and difference report on your own projects, use `tests/quick_compare_gui.py` with `--quick_compare-test samples` in a clean, isolated session. Allow time for every project. It discards the test scene between projects and closes Blender on completion. It reports mean and peak errors before correction on occupied UVs. The timing excludes packing the baseline images.

`tests/source_open_gui.py` with `--source_open-test` checks the original layer list, disclosure arrows, mask selection, undo and the saved correction toggle. The [source tests](original-layers.md#verification) also cover a saved .blend and exported .spp copies.

`tests/symmetry_test.py` checks plane intersections at edges and vertices, disconnected Polygon Fill groups, rotated and scaled particle strokes, undo-safe identifiers and persistence across a .blend save. Run `tests/symmetry_gui.py` with `--symmetry-test` in the same isolated window setup. It uses real controls, tests four painted quadrants, verifies separate cursor locations and checks the Polygon Fill shortcut context.


`tests/cache_view_test.py` compares packed Blender images to an independent calculation for sRGB color, emission and tangent normals. `tests/cache_view_import_test.py` samples the original blocks used by every distinct input, checks the image buffers at the 256-pixel preview cap and checks the original file digests again. These checks exercise the shading calculations documented in [Saved color and normal coverage](format.md#saved-color-and-normal-coverage).


## Mask edit history

`tests/source_open_test.py` creates a project, edits the same mask twice in successive .spp copies and hides the first edit after unpacking to check that the prior mask survives.

`tests/original_mask_import_test.py` accepts folders of .spp copies. It deduplicates by content and edits one original row in each project, preferring an existing mask on a single tile. The test paints the same white patch, black inset and gray stripe in every project. It saves and reopens a .blend, exports and reimports a .spp, checks source file digests, layer identifiers, hierarchy, color actions, the earlier mask actions in order and every edited mask pixel. It then hides the new fill on existing masks and measures the restored coverage. These checks use the add-on's own reader. For comparison with a native save see the [separate application test](project-copy.md).


## Favorites and recent assets

`tests/favorites_test.py` checks matching order in all five tabs, narrow layouts, corner hit targets, recent ordering, brush filters, independent stars for the same image and restoring favorites after renaming, saving and reopening. Run `tests/favorites_gui.py` in the standalone Blender window harness with `--favorites-test` to exercise pin, undo, redo, choose, open a context menu, remove and save a new brush while the view is filtered.


## Search and saved queries

`tests/asset_search_test.py` checks words, quoted phrases, alternatives, exclusions, bounded character patterns, favorites, input editing, sidebar filters, 80 width and category combinations, malformed bookmarks and .blend persistence. Pass an optional folder of your own .sppr, .spsm and .spmsk copies with `-Inputs` to check project results and time repeated searches in that library.

Use `tests/asset_search_gui.py` with `--asset_search-test` in the standalone window harness. It sends Blender events to the shelf and viewport. It checks keyboard entry, switching types, picking a brush without painting, cancel, save, clicking a filter while typing and recalling a search.
