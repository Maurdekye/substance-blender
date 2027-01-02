# Importer notes and validation

This add-on reads a subset of Painter projects. The [experimental project writer](project-copy.md) only creates new files. No Adobe SDK or official specification of the complete project contents was used. Adobe’s [scripting interface](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/project) runs inside Painter. This add-on uses only project data and Blender’s bundled Python and NumPy.

## Observed in sample files

- The [HDF5 container](https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html) used superblock version 0, 64-bit addresses, symbol-table groups, v1 object headers and byte datasets with contiguous or chunked v3 layouts. `archive.py` reads only this subset. It does not follow external links.
- `paint/scene.assbin` contained an Assimp-derived binary model. Mesh records had indexed triangles, position arrays, normals, optional colors and UV channels. After the mesh records, the material property records included `?mat.name` and `$mat.uid`. Each mesh material index led to a UID that matched a document texture set and texture-cache group. No name similarity is necessary inside the project.
- `paint/document.bin` began with little-endian `0x1b7c2fdd`. The samples had two document encodings. Version 0 repeated tagged fields, with null markers and absolute end offsets. Version 1 used class schemas and instances. The reader validated the object end offsets and reached the exact end of each tested document. The encoding version is distinct from the Painter application version.
- Additional schema-based documents used a 16-byte field for channel flags. In those files `DataChannel.type` used property type 9, with base color at 0, height at 1, roughness at 7, metallic at 13 and normals at 22. The new cache keys have the same indices. The older property type 21 and tagged files use flags such as 1 for color, 2 for height and 128 for roughness. Treating the newer numbers as flags can silently put height in the color slot. A brush alpha or stencil can be a single object or a list.
- `texture-cache/<UID>/<group>/<channel>` stored Qt-style properties and a raw LZ4 block for each available channel. Cached colors and emission used 8-bit sRGB, roughness and metal used pairs of bytes, and height and normals used half floats. The additional samples included RG32F heights and RGBA16 normals. The reader also understands RG16 pixels. Channels can be absent even in a valid texture set. The composite is a snapshot of the last cached result.
- Some source bitmaps are addressed by a version token ending in `.image` in the resources group. Direct data and short `.S4TID` redirects were observed. The supported v2 payloads contain Qt-style properties followed by raw LZ4 pixels or rectangular JPEG 2000 tiles. Decoding a JPEG 2000 resource uses Blender’s OpenImageIO bindings and one temporary tile file. Imported resources are packed as byte images with a vertically reversed row order. This can lose precision and cannot reproduce arbitrary color profiles. The resource reader doesn't follow external URLs.
- `DataStroke3D` records in these projects appear to have cubic control points grouped in sets of three after the starting point. The add-on samples the curves, looks up nearby mesh triangles and paints supported brush tips at the mapped UVs. A sampled point far from the active mesh can be skipped.
- The parser uses [SubCraft’s format notes](https://github.com/Aalzard/subcraft/blob/2f235b5029882f3802634aa6f246f6ba7ac1326e/docs/spp-research.md) and its [mesh layout research](https://github.com/Aalzard/subcraft/blob/2f235b5029882f3802634aa6f246f6ba7ac1326e/crates/mesh/src/spp/assbin.rs) as references. [Material Painter](https://github.com/alla2001/material-painter/blob/master/docs/substance-painter-import.md) also documents support for older project files. The add-on has its own Python readers.

For a set with multiple cache groups, ordinary import uses the origin group `3864292196`. The optional [Separate UV tiles](uv-tiles.md) layout infers decimal cache names for additional tile coordinates. It checks the entire name set against the archive before assigning faces. In one observed document the predicted names matched all four groups, including the two with distinct resolution overrides. The [coordinate lookup](../io_scene_spp/uv_tiles.py) is consistent with an earlier [Boost ContainerHash combination](https://www.boost.org/doc/libs/latest/libs/container_hash/doc/html/hash.html#combine). This association is inferred from samples. Larger layouts have only been checked on generated projects.

## Interpretation and approximations

Painter mesh positions are treated as normalized Y-up coordinates. Node transforms, skinning and original scene units are not reconstructed. Exact repeated triangles with identical vertex order are discarded, and the count is added to the import report. Use an existing Blender avatar if you need its original geometry or armature.

A new mesh starts with the first stored UV map. As of v0.15, an entirely collapsed set can use another stored layout on a separate working map. The alternative must have finite coordinates in the first tile and nonzero UV area for at least 95% of that set’s triangles. The importer chooses the highest count and retains each original layout. This is a heuristic for missing coordinates. It makes no automatic UV changes to an existing avatar. When no usable alternate is available, **Fix UVs** can create a new layout using Blender's Smart UV Project. That requires a free UV layer. Matching the cache row index to increasing V yielded lower color differences across most measured UV seams. This supports the orientation but is not a ground-truth comparison with Painter. The automatic normal format interprets `normalMapSyscoord = 0` as DirectX and 1 as OpenGL. Green is flipped for DirectX. Unwritten normals become flat and empty roughness pixels use a neutral fallback. Height drives Blender bump with a small fixed distance. Studio lighting, height scale, color management and material defaults can change the final appearance.

The importer records numeric instructions for selected fill and paint actions. Optional replay uses the active mesh’s BVH and UVs. Screen rays use the stored projection and view matrices. UV islands and connected components use shared edges. Rectangle fills use triangle overlap in UV space or a projected view, with clipping at the camera’s near and far planes. Rectangle replay can still include hidden faces. Brush replay samples pressure, brush shapes, spacing, opacity and one mirrored copy where supported. It cannot exactly reproduce Painter’s culling, stroke pressure, brush tips, geometry masks, procedural inputs or layer blending. A successful reconstruction means that marks were recovered, not that a visual match was measured.

For common procedural sources the add-on reads exposed numeric parameters and builds its own approximations. [SubCraft’s procedural notes](https://github.com/Aalzard/subcraft/blob/main/docs/spp-procedurals.md) also describe parameter storage and the uncertainty around numeric blend identifiers. Adobe documents [Painter blending modes](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/blending-modes) and [layer stack operations](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/layerstack-module/navigation). The file format’s numeric values were not established from those APIs. Many saved effects and per-channel blending modes have no equivalent in this importer. Lighting filters, anchor dependencies, triplanar sampling, grid deformation and exact layer isolation are incomplete or omitted.

## Blender window tests

Run each command in a dedicated test process from the repository root. Each opens a new factory-startup Blender window and quits that test process. The first command exercises the add-on loader in a temporary folder. The others simulate input or compare the GPU preview with CPU bakes. Leave the test windows alone. Look for `PASS GUI` in each output. The other tests use [background mode](testing.md).

```text
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/studio_gui.py -- --studio-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/drop_gui.py -- --drop-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/colors_gui.py -- --colors-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/geometry_gui.py -- --geometry-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/region_gui.py -- --region-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/effect_gui.py -- --effect-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/smart_gui.py -- --smart-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/pattern_gui.py -- --pattern-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/enable_gui.py -- --enable-test dist/substance-blender-0.34.0.zip
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/project_menu_gui.py -- --project_menu-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/preset_gui.py -- --preset-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/letter_gui.py -- --letter-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/path_gui.py -- --path-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/path_gpu_gui.py -- --path_gpu-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/particle_gui.py -- --particle-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/particle_gpu_gui.py -- --particle_gpu-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/brush_gui.py -- --brush-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/stencil_gui.py -- --stencil-test
blender --factory-startup --disable-autoexec --python-exit-code 1 --python tests/preview_gui.py -- --preview-test
blender --factory-startup --disable-autoexec --enable-event-simulate --python-exit-code 1 --python tests/id_select_gui.py -- --id_select-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/uv_tiles_gui.py -- --uv_tiles-test
blender --factory-startup --disable-autoexec --enable-event-simulate -p 0 0 1580 970 --python-exit-code 1 --python tests/vector_gui.py -- --vector-test
```

## Shared colors and isolated inputs

A direct solid-color anchor is identified by a single uniform color fill and a following `DataActionAnchor`. The reader also handles a supported perceptive filter between the two. A color reference must point to the anchor’s unmodified channel through a `DataSourceReference` with neutral levels and no extra bindings. Recovered filters use an estimated HSL operation on display-encoded colors. Blender keeps the consumer’s RGB in sync for the shader, texture sheet and export paths.

A new link in a project copy appends an anchor to a compatible source if necessary and replaces the consumer’s uniform input with a reference. An original compatible anchor keeps its ID. Some schema layouts are inferred from nearby versions. Structural checks and reimports in Blender do not validate the native rendering or establish file compatibility in Painter.

The mask reader can use embedded position, curvature and ambient occlusion inputs. It estimates local contrast, multiscale curvature and bevel width. The cylindrical mapping uses longitude around the local Y axis, with positive X at the center. Screen-size 3D strokes now use half the former diameter estimate. UV strokes keep their own size. Blend code 5 is interpreted as Color Burn. The full-strength result is clamped before applying opacity. These decisions come from measured sample behavior and can differ on other data.

[Vector artwork](vector-art.md) reads path-based SVG and regular PDF-compatible Illustrator pages, including an embedded DataSourceVectorial with an automatic resolution and a supported full document scope. The AI page names can come from the artboard_ids string list. The first page of the observed AI fill uses an empty artBoardId. Rendering its paths with a centered square crop and a black base produced a close match to the saved RGB map. Confirm other projects by comparing the saved composite. Standalone artwork uses the same path renderer and has no external resource loader.

[Optional vector export](vector-art.md#save-an-editable-vector-fill) reuses the observed automatic DataResolutionOverride and DataSourceVectorial fields, a local Alg::ResourceVectorial entry and the existing class-table metadata footer. Revision 82 supplied the observed layout. The revision 91 channel type and SVG registration are inferred. Reimport checked a page change with the same original resource, new path-only resources and preservation of hand-painted edits. No native application round trip has been verified.

For an isolated unsupported input, the workspace can copy its saved image to a separate paintable layer. The selector rejects multiple contributors to the same channel, geometry restrictions, layer masks, nontrivial blend records, multi-tile and multistack data. Recovered vector, material and particle pixels represent the resolved channel, including its background. Editing them cannot change the original curves, simulation or procedural graph. The original record survives an unchanged save. Try **Bake edited layers** for repainted pixels.

The [reconstruction measurement](testing.md#separate-reconstruction-from-stored-pixels) disables that fallback by default. On 17 local projects, 122 stored maps were measurable at 256 pixels. Three projects had no saved maps to compare. Across 28 base colors on occupied UVs, mean absolute error dropped from 0.1145 in 0.25 to 0.1002 with the fallback disabled. A separate run with ten isolated inputs restored across three projects lowered the color error to 0.0436. These are per-map means with equal weight. One project’s height error increased from 0.084 to 0.123. Inspect the result before relying on the rebuilt stack.

## Mesh-name masks and projected mask fills

In the observed documents, a layer with `geometryMaskType` equal to 1 has a Boolean `enabledMeshDefault`, an exception list of `DataByteArrayBox` mesh names and a separate `enabledGeometryMask` switch. The interpretation is inferred from the sampled projects. Names shared by several surfaces select all of them. Type 0 stores UV tile selection. Writing both kinds on the same row is unsupported.

The [mesh mask](../io_scene_spp/geometry_masks.py) labels UV triangles once per working resolution, extends part IDs into empty neighboring pixels, then looks up the current selection. A second coverage term gates both the material and the split-view preview. The optional paint-through control saves and restores Blender polygon flags separately from the texture set restriction. Overlapping UVs, a changed mesh and modifiers can change the visible result.

[Projected fills](../io_scene_spp/mask_projection.py) reconstruct a position field at UV texel centers for planar and selected cylindrical placements. Local rotation, size, wrapping and the 2D transform come from the recorded fill. Gradient, circular and repeated tile profiles, height noise and concrete detail are approximations. The importer never executes a compiled graph. The [test guide](testing.md#test-geometry-masks-and-the-saved-maps) describes the per-map comparison.

## Surface paths

The [curve](../io_scene_spp/path_curve.py) stores triangle references and barycentric weights for the evaluated material surface. Tangents live in a local frame. The [surface query](../io_scene_spp/path_surface.py) constrains a curve to a connected region and checks the material faces and UV signature before reopening it. The [CPU renderer](../io_scene_spp/path_raster.py) samples a strip in surface space and writes its coverage through the triangle UVs. Very small features use up to 8 × 8 samples per pixel. A [tiled GPU bake](../io_scene_spp/path_render.py) accelerates larger paths in a Blender window. Both use the active local UV square, including one separated tile at a time.

A .blend stores the control points, style, source image reference and a digest of the rendered mark. A change to the mark protects the painted revision during the next edit. [Project copies](#project-copies) use the generated images and the existing layer writer. See the [path tests](testing.md#test-paths-and-ribbons) for per-set checks.

## Brush preset files

The tool preset reader tries numbered preset documents in descending order, then the unnumbered document. It requires a complete `DataToolPreset` record. It handles tagged and class-table encodings. Resource links are resolved against embedded data only. Embedded 16-bit grayscale tips include a v1 numeric format with value 4 and a v2 named format. The byte order of the older samples was inferred from spatial continuity.

An offline corpus of 275 tool presets produced 273 local brushes and two fills. The brushes included 250 drawing tools, four smudge tools and 19 particle effects. The drawing tools included 11 embedded bitmaps and six text ribbons. No Painter program, commercial brush library, example project or generated asset from those files is included.

[Preset tests](../tests/preset_test.py) check selection, pressure switches, color and mask images, duplicate import, a smudge tool and saved assets. [Window tests](../tests/preset_gui.py) paint in the UV and 3D views. [Lettering tests](../tests/letter_test.py) check alpha, color, multiline alignment, stencils and reopening. These tests cover Blender behavior. Appearance and dynamics can differ from Painter. See [known limitations](brushes.md#what-transfers).

## Particle simulation

A local emitter maps numerical settings to bounded surface trails. Lengths are relative to the texture set. The solver follows a triangle mesh, applying wind, gravity, branching, curl or spreading as appropriate. An emission stays on its connected part. Mirroring looks for a compatible surface across object X. Each trail is a sequence of tapered segments with a time and a coverage value. Rasterization checks triangle interiors, depth, surface component and width in UV space. Contributions combine by maximum coverage. The preview reveals the same marks over time.

The add-on stores a numeric recipe and a generated brush stamp for a supported imported effect. The reader identifies known particle families from emitter and receiver references and selected parameters. It never opens referenced executables or simulates them through an external runtime. Timing, color, spacing and trajectories can differ. Fill presets use supported constants and material settings. They do not embed the original source graphs.

[Particle tests](../tests/particle_test.py) check 19 effects, fixed seeds, pen width, gravity direction, UV seams, mirrored marks and disconnected parts. [Renderer checks](../tests/particle_gpu_gui.py) compare CPU and GPU results on a split UV plane and a sphere, with an extra 4K comparison. [Window checks](../tests/particle_gui.py) use real press, motion and release events for the preview, undo and redo, mask ink and local shelf cards. See [project tests](testing.md#test-particle-paint) for the file checks.

## Texture output templates

The [template reader](../io_scene_spp/output_template.py) translates a class-table document with a `DataExportPreset` root. In this sample group, revision 5 stores lists of maps and per-channel assignments. A map ID contains a big-endian integer or a UTF-16BE conversion label. The slot mapping is inferred from the data and from [Adobe’s export concepts](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/getting-started/export/export-window/output-templates). The writer creates a new revision 5 template and checks it with the reader. The output has not been opened in Painter.

A local corpus of 34 files contained 33 distinct byte streams. All 34 re-encoded identically in an initial probe. The 33 distinct layouts describe 206 maps and 485 assignments. The [library test](../tests/output_library_test.py) imports them as editable definitions, saves and reloads a Blender scene, then re-encodes each one and checks the files produced. On a controlled fixture with standard channels and mesh images, 183 outputs had inputs. Assigning explicit fixture images to the remaining auxiliary channels exercised the other 23. This verifies the assignments and file layout. It does not establish equality with Painter’s conversion filters.

For the [PNG renderer](../io_scene_spp/output_maps.py), the eight main inputs use the layer stack. Other saved channels can be retained as packed auxiliary images at import, up to 2048 px and 24 million pixels total. Those images bypass live material edits. A project’s height, bent normal and opacity bakes have observed usage IDs 6, 7 and 8. In templates those appear as mesh map indices 7, 8 and 9 because the latter also includes the tangent normal at 6. The local template test across 17 projects and 45 assigned sets checked 25 extra channel images and 22 such mesh maps.

## Project copies

The source remains open for reading throughout export. The add-on compares the imported document digest against the chosen original. The writer rejects an unknown layout or a document it cannot decode and serialize back to the same bytes. Tested document revisions are 68, 78, 80, 81, 82 and 91. One revision 81 file used an all-ones encoding marker. The class table, object length, root type and class count matched, including a byte-identical document rewrite. Other unknown revisions with that marker are rejected.

The [archive writer](../io_scene_spp/archive_write.py) emits a version-zero HDF5 superblock, byte datasets, local heaps, symbol tables and B-trees. It retains untouched datasets and recreates their physical layout. Changed byte streams receive a MurmurHash3 x64/128 consistency attribute using the observed project convention. An untouched export copies the complete original byte stream instead. Before publishing any file the add-on reopens the temporary output, checks its hierarchy, compares new payloads and original checksum attributes, and parses the document again. It publishes the copy only if the requested filename remains available.

The [layer writer](../io_scene_spp/spp_layers.py) retains each document’s field definitions and learns new class descriptions from the layouts observed for that revision. It allocates fresh object IDs, encodes fills and folders, and creates bitmap records in the resource table. Images are stored top down. Saved channel maps are stored bottom up. New image version names and map index tokens identify local data. The exact values that Painter would generate are unknown. Painter might invalidate cached previews, evaluate layers differently or reject the copy. Live application verification is pending.

For [per-layer copies](../io_scene_spp/spp_bridge.py), a temporary Cycles material provides individual generated inputs in UV space. The bake isolates unmasked, full-strength values and keeps the alpha socket in use to prevent premultiplication of translucent brush colors. The writer stores color and emission as sRGB, maps signed height from −1…1 to 0…1 and converts normal Y for the project convention. It records masks, visibility and supported channel blends separately. Height and normals use 16-bit bitmap inputs. Other new inputs use 8 bits. When an explicit normal or height blend would turn detail or addition into ordinary mixing, the writer uses image alpha to carry the weight. The local importer recognizes normal detail by a writer-generated bitmap name with no overriding blend. This convention and the inferred numeric blend codes need checking in Painter.

The opt-in **Bake edited layers** setting evaluates unsupported blends at full factor against the existing background. This is an image of the interaction, so editing lower layers afterward cannot rerun that operation. Adjustments on new groups become a top child fill containing the affected channels. When a single-tile original would need replacing, the writer places the original record in a disabled group and creates a replacement with new IDs. Other layers can retain their identities, including ordinary UV bitmap sources edited again after reopening. Changes that cannot be confined to one tile or one layer may still need a combined copy.

The [blend test](../tests/blend_copy_test.py) separates error in the original reconstruction from error introduced by a new edit. In one case, a saved height map ranged from −0.88037 to 0.02982, while the initial procedural rebuild was flat. The test compares the stroke against an analytic depth change and checks the saved channel against the pre-export render. Matching the saved detail recovered the height, including after hiding the new stroke. The private bake uses nearest-neighbor sampling for saved maps and frozen references already aligned with the output texels. A second linear sampling pass at an abrupt edge had increased one matched-height error from roughly 0.00061 to 0.00697. Directly rebuilding procedural sources remains approximate.

The [round-trip tests](testing.md#project-round-trips) distinguish local import, byte preservation, independent HDF5 checks and a comparison rendered in Painter. The Painter comparison requires two runs on a trusted installation. A successful local test covers only the file and Blender behavior.

## Validation for v0.19.4

[Add-on loader](../tests/enable_gui.py). Blender restricts data access while enabling add-ons. Workspace recovery now starts on the next event loop. The test enables, immediately disables, enables again, creates a workspace and checks that a second disable and enable restores it. Append `--previous dist/substance-blender-0.18.0.zip` to the loader command to test a retry after the original activation failure. This option accepts only the verified 0.18.0 release ZIP.

[Channel coverage](../tests/reader_test.py). A saved scalar map can have two components. The first holds the contribution of the painted channel and the second its coverage. At an unpainted pixel the first may read zero even on a solid object. For opacity and ambient occlusion we add the uncovered fraction, and for roughness we add 30% of it, following [Adobe’s published sampler](<https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/scripting-and-development/shader-api-reference/libraries-shader-api/lib-sampler-shader-api>). We test fully painted, untouched, intentionally transparent and partially covered samples at full and reduced size. Other custom shaders can choose different defaults.

A separate 2048 × 2048 project had seven saved maps, 19 original rows and two mesh parts. In Blender 5.3.1 the add-on opened the workspace, added a controlled patch to a new paint layer, saved the scene and reopened it. All seven saved map files survived byte for byte. Opacity, roughness and ambient occlusion matched the published sampling rules at all 12,582,912 pixels across the three maps. The check used Painter’s stored data and the project’s shader selection. Rendered lighting and a live comparison in Painter remain unverified.

[Empty folders](../tests/action_test.py). Some stack entries have children and no actions field. They remain in the source list and their children can be rebuilt.

[Brush window test](../tests/brush_gui.py) in Blender 5.1.2 on Windows. The test opened the inspector over a sphere, drew in the pad, checked the canvas stayed unchanged, moved the panel, toggled pressure, canceled a drag, saved a brush and changed the tip under a stencil. It also tested undo and redo and releasing **N** during a stroke in either view.

[Stencil window test](../tests/stencil_gui.py) and [native stroke checks](../tests/stencil_view_test.py) exercised the handles, reset, cancel, S gestures, snapping, drawing and erasing in both views. Stripe tests covered horizontal and vertical repetition, negative offsets, a quarter turn, saving and reopening. Tool switches with and without the mask kept texture and image counts stable.

The stencil uses a separate screen-space guide behind the controls. A shader failure falls back to Blender’s overlay. The repeating mask is finite. It uses odd repeat counts up to 511 on each axis so the original copy stays centered. The guide samples the same image, but filtering at subpixel edges can differ.

[Coverage check](../tests/tip_stack_test.py). In the paired local tool a half-strength tip through a half-strength screen stencil gave about 25% coverage at full flow and 12.5% at half flow in 3D and 2D. A displaced stencil blocked the mark. The alpha eraser initially squared the combined input, so that tool uses separate square-root textures and adjusts the Blender strength. These checks cover constant single dabs. Edge interpolation, falloff, pressure and overlapping dabs can differ. The sketch pad illustrates the settings with a synthetic stroke and an approximate taper. Blender’s native texture brush determines the final pixels. Separate stroke opacity, object-relative radius, tangent wrapping and the complete Painter brush engine are outside this test.

[Additional project check](../tests/compat_test.py). Eight further documents, five with the new numbering, opened at 256 px. Across 13 assigned materials Blender packed 42 supported maps and reconstructed 214 source rows. Four materials in two projects had no cached maps. The test checks channel identity, image dimensions, finite data and row counts. It does not compare images against a live Painter session. Version 0.19.4 rejected one file whose encoding marker was 4294967295. The revision 81 case is described above. The additional files are private test data.

No hardware tablet or other graphics driver was tested. In a separate diagnostic, quitting during stencil painting sometimes reported one unreleased 512-byte GLTexture. A factory-startup test without the add-on reproduced the same message.

## Validation for v0.18.0

In Blender 5.1.2 on Windows, the packaged add-on passed 55 focused background tests, nine project suites and seven Blender window tests. The [pattern window test](../tests/pattern_gui.py) ran with simulated events. It checked drag previews, Shift precision, Escape, undo, redo, snapped placement and rotation, uniform and independent scaling, centering, returning to the brush, preserving hand-painted pixels and keeping the same UV bounds in Stack and Target. The [background edit test](../tests/pattern_edit_test.py) includes numeric entry, filters and saving during a preview. The [layout test](../tests/pattern_ui_test.py) exercises generated bases and image steps on three pages at 120 dock dimensions.

The 204 recorded measurements for 68 channels at 256 px matched v0.17.0 across saved maps, rebuilt layers and saved-detail correction. For the 17 base color maps, mean absolute error on occupied UVs was 0.00004 for saved maps, 0.04890 for rebuilt layers and 0.00014 with detail correction. Reconstructed height averaged 0.07526 across 14 maps. These values compare the initial rendering to cached project maps. They cannot predict how an original Painter effect would respond to a new edit.

The [project test](../tests/pattern_import_test.py) changed the inset of a seam and the size of a halftone on 29 assigned texture sets across six distinct project copies. At 1024 px each edit changed at least one occupied pixel by more than 0.01 on all 29 sets. In one local background run the medians were 16.7 ms to start a 512 px preview, 8.2 ms to update it and 63.9 ms to apply the 1024 px result. These timings include two pattern types and exclude import, window drawing and event latency. Other patterns, resolutions, meshes and machines can differ substantially.

A reduced preview uses a temporary shader image. The real paint canvas keeps its dimensions and pixel data until release. A packed image and its settings get a local fingerprint when generated by this version. If an edit can’t verify both, it keeps the previous image in a hidden row. The combined Islands view draws the current slot’s UV triangles over a dimmed tile without altering the exported maps.

Adobe’s [generator documentation](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/effects/generators/generator) describes Painter’s use of mesh maps. These controls edit the add-on’s own supported patterns and snapshot filters. The add-on does not execute Painter graph assets. Tests use one platform, software-simulated window input and a limited project corpus. The tablet and other graphics drivers remain untested.

## Validation for v0.17.0

The installable ZIP passed 53 focused background tests, eight project suites and six window tests on Blender 5.1.2 for Windows. A separate comparison of 68 channel maps across six distinct projects produced the same 204 recorded measurements as v0.15.0 across saved, rebuilt and detail-corrected modes. Rebuilding remains approximate.

The new [smart mask window test](../tests/smart_gui.py) uses Blender input events for click, drag, cancel, merge, switching to Ctrl-replace during a drag, undo, redo, the save dialog and drops on the model, a UV view and a texture set. It checks that an empty paint layer previews the applied mask and selecting color returns to Texture Paint.

The [project check](../tests/smart_import_test.py) applied topstitch and hem fade at 512 px to the 29 assigned sets across six distinct project copies. Before the UV fixes, 19 sets showed any stitches and 28 showed a fade. After the fixes, all 29 had values above 0.01 for both masks on at least one occupied pixel. This checks coverage. It cannot tell whether a UV seam matches a particular garment seam.

The [geometry test](../tests/mask_geometry_test.py) checks mirrored islands, flat surfaces, overlapping positions and batched interpolation against a face-by-face reference. On one local comparison across those 29 sets, global Y interpolation at 512 px took 0.35 seconds combined, down from 7.40 seconds, with identical pixel values. This timing excludes project import, node construction, shading and the new first-tile normalization.

The [preset test](../tests/smart_mask_test.py) checks the 16 built-in masks, single-pixel edits to generated images, hidden steps, live controls, links, resampling, separate image copies, .blend reload and .sbmask exchange. The [format test](../tests/mask_file_test.py) checks declared sizes, malformed data, unknown settings, extra bytes and truncated compressed data.

The workflow follows Adobe’s [description of smart masks](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/masking-and-effects). These presets use original Blender-side recipes. The add-on does not open Adobe smart mask files. Patterns regenerate on application, then become editable images. The swatches estimate the result on a reference shape. Stitch previews show a magnified corner.

**Preset limits.** Version 1 uses an eight-byte signature, a little-endian 32-bit byte count, a UTF-8 JSON header and a zlib stream of 8-bit grayscale pixels with optional interleaved alpha. See [the schema and decoder](../io_scene_spp/mask_file.py). Files are limited to 64 MiB compressed, 256 KiB of metadata, 128 MiB of expanded samples, a square base up to 4096 px and 128 steps. A separate limit restricts newly generated images to 128 × 1024² pixels per application. The frame buffer and shader budget can be lower. Imported presets have no file references or executable code.

## Validation for v0.16.0

The installable ZIP passed 50 focused background tests, seven project suites and five window tests on Blender 5.1.2 for Windows.

The [mask import test](../tests/mask_import_test.py) rebuilt six distinct project copies at 256 px. It unpacked 126 masks with supported records into 194 steps, or 1,076 with individual recorded actions. Counts exclude the hidden backups. Four steps were live Levels or inversions and one was a live uniform fill. In each run all 126 top steps were images. The test checked Blender’s active paint canvas, restored each pre-unpack base from the backup and checked persistence after reopening a .blend.

The largest per-mask mean absolute difference before and after unpacking was 0.00119 on a 0–1 scale. Both sides of that comparison come from this reader. It measures consistency when splitting the reconstructed masks. No independent Painter reference was available for the intermediate steps.

The [GPU preview test](../tests/preview_gui.py) compared a synthetic stack containing a live grayscale fill and transparent mask paint with Cycles. Mean absolute error at 128 px was 0.00029 on mask coverage and 0.00043 on base color. The [effect test](../tests/mask_stack_test.py) checks active targets, copies between different resolutions, links and save/reopen. The [dock test](../tests/effect_ui_test.py) checks row order, insertion and hit bounds at 80 sizes. The [window test](../tests/effect_gui.py) checks brush input, alpha erasing, Levels handles, Escape, drag, keyboard moves and undo. A separate 1190 × 752 window exercised Shift-click, the generator dialog and mask settings.

**Limits.** The active mask chip uses a 64 px GPU preview when available. On failure it falls back to the base chip. Small marks can disappear at thumbnail size. The Classic panel lists steps in application order, the reverse of the dedicated dock. Existing generators and spatial filters produce snapshots. Mask links work within one material. Large stacks can exceed Blender’s shader or memory limits. Only the first UV tile is editable. The window tests used simulated events on Blender 5.1.2 for Windows. Physical tablets, custom keymaps, installation dialogs and other graphics backends remain unverified.

## Validation for v0.15.0

On six distinct project copies the [region test](../tests/region_import_test.py) exercised 29 texture sets and 270,451 triangles. All 29 produced paintable coverage at 256 px. The test applied a mask per set, compared its pixels to the UV raster and checked the saved color node. It made 261 sample point checks and 202 quad loop picks. The separate [coverage test](../tests/region_test.py) compares the raster with an independent per-triangle implementation. One set with 3,952 triangles had only zeroes on the first UV map. Every triangle had area on a second saved map. The flat saved image cannot establish which layout the artist intended.

The [Polygon Fill window test](../tests/region_gui.py) uses two overlapping surfaces on different UVs. It checks which image pixels change with visibility, center-based selection, X symmetry, loop and patch selection, undo and redo. A viewport pixel changed for the front selection and stayed at its baseline for the rear selection. A separate 1190 × 752 window exercised the unwrap dialog, opacity adjustment, first fill on a uniform layer and brush handoff.

The previous [67-map comparison](#measured-differences) on occupied UVs reproduced all 201 earlier records at 256 px. The added UV layout let the comparison cover one more base color map with 2,241 occupied pixels. It was uniform white. The mean error across the 17 rebuilt color maps is 0.04890. The same 16 maps as before still average 0.05196.

In Blender 5.1.2 for Windows the ZIP passed 48 focused background tests, six project suites and the four window tests above. The window tests use simulated input. Physical tablets, custom keymaps, installation dialogs, other Blender versions and other graphics backends remain unverified.

**Selection limits.** Region picks use only the active object and texture set. The visibility pass tests mesh depth without evaluating transparency or instances. It caps the buffer at about eight million pixels. A CPU fallback uses rays through triangle centers, which can miss partially visible faces. Large modifiers can make the tool slower or unavailable. The mesh limit is two million evaluated triangles and six million corners. The live fill and decal overlays use a separate, cached depth image to support Material Preview with overlays off. The project still uses one UV tile. The native brush, fill and replay rasterizers can differ at subpixel edges. Connectivity uses welded positions, so coincident geometry may join. The fill blend works directly on image values and can differ from layer blending in the shader.

## Validation for v0.14.0

The shelf uses Blender window coordinates to resolve the destination at release. The 3D picker tests evaluated meshes visible in that viewport and compares world-space hit distances. It skips wire and bounds displays. Visible meshes without a Painter material can still block a drop. This does not evaluate alpha cutouts, custom view clipping regions, set dressing made of instances or every possible modifier stack.

The model preview uses the depth buffer and a temporary overlay. The corresponding projected shape in the UV pane is an approximation. The final **First surface** pass checks occlusion along the projection direction within the target mesh. The projected result can differ from both previews, especially on folded fabric. The model overlay skips meshes over three million vertices or 1.1 million triangles. A flat decal paints the first UV tile directly, including empty space and overlapping islands. Repositioning uses the original stamp and keeps the old pixels on a hidden layer.

The [67-map comparison](#measured-differences) on six distinct project copies at 256 px produced the same 201 comparison records as v0.13.0. These compare saved maps, rebuilt layers and optional matched results. The mean absolute color difference was 0.05196 for the rebuilt stack and 0.00004 for the saved maps.

The release ZIP passed 45 focused background tests and five project suites in Blender 5.1.2 for Windows. All three graphical tests also ran from the ZIP. The new window test includes an occluding cube inside and outside local view, a canceled drag from an active mask, cross-set undo and redo, keeping a mask when replacing a material, moving a brush to a mask, placing a screen stencil, both directions of the split preview and a 2D-only placement. Separate checks covered mirrored nonuniform scale, a subdivision modifier, a hidden material slot, transparency, flat rotation and clipping. A saved scene retained the source image, mask copies, transforms and hidden decal after reopening. A neutral gray swatch with an input value of 128 displayed as 127 in the model preview. A second run at 1190 × 752 checked scrolling the shorter layer list and placing a decal while seeing both panes.

## Validation for v0.13.0

In Blender 5.1.2 on Windows the combined UV preview was measured against a Cycles bake of the **same Blender layers**. The test used each available saved channel on the six distinct supplied project copies at 256 × 256, before and after matching saved details. The preview and bake were compared across the entire tile, including unoccupied areas. The mean of the 136 per-map absolute errors was 0.00022. The highest mean for any map was 0.0012 on height. The largest single sample difference was 0.0395 or less. Color uses sRGB, normals use encoded RGB and height keeps its signed values. These measurements check the preview renderer. They do not measure agreement with Painter.

The live view samples Blender’s paint textures and reusable RGBA16F buffers. Scratch allocations are limited to 12,582,912 pixels per cached window, about 96 MiB excluding input images and geometry. The renderer handles the visible area of a single UV tile. Above 640 passes or 48 simultaneous intermediate buffers, the original target image remains available. The UV overlay skips meshes above four million corners. Overlapping islands can share edits. The preview has no scene lighting and its texture filtering can differ from export at other zoom levels.

The v0.13.0 ZIP passed 42 focused background tests and five project suites. The 67-map comparison on occupied UVs reproduced the [v0.11 results](#measured-differences). The packaged graphical tests exercise nested folder moves, copying a mask, undo and redo, switching UV overlays and checking a neutral gray data channel on screen. A separate graphics test compares the GPU with Cycles on paint alpha, per-channel coverage, linked masks, Levels, blend modes and rotating tiled normals. Additional local checks exercised scrolling while dragging, immediate thumbnail and UV updates during strokes, and reopening a scene saved with the add-on disabled. Re-enabling restores the hosts on an unchanged layout. An earlier scene opened **without** the add-on may still display missing editor types. Tests used Blender’s simulated events. Physical pen input, custom keyboard mappings, installation dialogs and other graphics backends are unverified.

## Validation for v0.12.0

The same 67-map comparison at 256 px reproduced the [0.11 measurements](#measured-differences). The parser and resize changes were checked separately against the previous code on six distinct project copies and a public sample. Parsed documents, 234 serialized mask records and 73 decoded channel images matched. Downsampling to the 1024 px cap gave identical pixels where resizing was necessary. On one large local project, opening with polygon recovery and a 1024 px cap took about 12 seconds to reach Texture Paint, down from about 16 seconds on the same machine. These are individual runs. Blender can still pause while importing.

The release ZIP ran 40 focused background tests in Blender 5.1.2 for Windows, plus five suites using private project copies. The graphical test used Blender’s simulated window events on a generated UV sphere. It checked pixel changes from 3D and 2D painting, matching paint and mask pixels through four undo and redo steps, local brushes, a movable stencil and a placed decal. Additional graphical checks covered laptop-sized controls, set scrolling, import and cancellation, local view, view transitions, projection previews, returning to the same mask after reopening a saved file, and shortcut persistence.

The controls use Blender draw handlers inside the dedicated workspace. The dock and shelf occupy two node editor areas. Keep the add-on enabled to display them. Blender may log missing editor types if it is disabled while this layout is open. The standard workspace and the material data stay in the scene. Live projected artwork is a guide. Final placement runs a separate UV rasterizer with occlusion checks. The outline remains available when the preview shader cannot run. Physical tablets, customized input maps, operating system file drops, other GPU backends and the installation dialog remain unverified.

## Validation for v0.11.0

The release ZIP ran 37 focused tests in Blender 5.1.2 on Windows. Additional tests used local project copies. A graphical test checked the material shelf on an original jacket and switched between a saved material and a reconstructed set on an imported multi-material object.

### Polygon boundaries and filling

The stored mesh examples have a word immediately before each triangle’s vertex count. Treating 1 as a polygon start and 0 as a continuation produces consistent oriented boundaries in these examples. The importer validates adjacent triangle pairs and traces a single perimeter for groups up to 64 triangles. Invalid runs fall back to individual triangles. This interpretation is inferred. The importer records both polygon and part identity on faces. The optional **Restore polygons** uses these groups for mesh construction and keeps the stored triangles for replay.

Across the six distinct project copies, the check found 67,480 triangles, 101,460 quads and 17 pentagons after excluding 5,380 duplicate triangles. It compared the UV loops and verified 15 retained triangulations with usable UVs. Restored faces can shade or triangulate differently on nonplanar surfaces. The embedded mesh can have split vertices.

We interpret fill values 0 through 3 as polygon, triangle, connected part and UV island. [Adobe’s Polygon Fill guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/paint-tools/polygon-fill) describes the interaction. The numeric mapping comes from the local samples. The rectangle and occlusion behavior of recorded gestures is still approximate.

### Local surfaces

The thirteen presets generate a periodic 512 px tile with relief, roughness variation and accent coverage, plus a tangent normal texture. They use original mathematical patterns. The importer reads supported UV-mapped inputs for jersey, herringbone, leather, suede, rubber, grip, composite, brushed metal and polished metal. One seven-slot project yielded 20 such rows and seven distinct pairs of generated textures. The add-on reads available parameter values and estimates the rest. It cannot execute the source graph. Synthetic tests check tile repetition, rotated normals, offsets, height, painting, duplication and reopening.

### Measured differences

The same 67 maps, masks and units as in v0.10.0 were compared at 256 px. Each value summarizes per-map mean absolute errors on occupied UVs. **Matched** includes the frozen saved detail before any edits. **Saved** uses the imported cache alone. Small matched errors do not imply that the source instructions were recovered.

| Channel | Maps | Rebuilt mean | Rebuilt median | Rebuilt worst | Matched worst | Saved worst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base Color | 16 | 0.05196 | 0.04967 | 0.12746 | 0.00053 | 0.00013 |
| Roughness | 13 | 0.02691 | 0.01339 | 0.16394 | 0.00008 | 0.00006 |
| Metallic | 13 | 0.00000 | 0.00000 | 0.00004 | 0.00001 | 0.00000 |
| Height | 14 | 0.07526 | 0.03133 | 0.28596 | 0.00041 | 0.00019 |
| Normal | 10 | 0.01558 | 0.01035 | 0.04228 | 0.00009 | 0.00009 |
| Emission | 1 | 0.00000 | 0.00000 | 0.00000 | 0.00000 | 0.00000 |

## Validation for v0.10.0

Blender 5.1.2 for Windows ran 35 focused tests from the release ZIP. The project comparison checked all 67 maps in the table, including each saved-detail correction. Additional runs on project copies exercised the layer stack, recorded paint and mask actions, snapshots, manual assignment, mesh maps, brush inputs, image mapping and retargeting. A graphical test selected an independent Roughness mask in the Painter workspace and checked the lighting controls on a three-material jacket.

### Reading layers and brushes

- The importer records exposed uniform brush values, per-action channel flags and supported erasers. It assigns a separate grayscale image when a channel’s footprint differs from Base Color. That image replaces color alpha for the channel. The layer mask, shared material brush coverage and opacity then apply. A channel-only eraser can be replayed without erasing color. Separating that action into independent rows is unsupported.
- [Adobe’s height guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/advanced-channel-painting/height-map-painting) describes signed additive height. The importer now preserves signed brush values and interprets some procedural grayscale sources as signed height. A custom blend can override the default.
- Layer mode numbers are estimates. The mapping in [modes.py](../io_scene_spp/modes.py) draws on comparisons with local projects and [SubCraft’s observations](https://github.com/Aalzard/subcraft/blob/2f235b5029882f3802634aa6f246f6ba7ac1326e/crates/app/src/spp_stack.rs). For example, treating layer mode 2 as Hard Light helped on one set. Applying the layer table to masks made its color error worse. Mask codes 2, 4 and 29 currently use a Multiply approximation. Imported settings are editable. These trials cannot establish the original enumeration.
- The folder light estimates a directional term and a constant reflection. It uses a stored object normal map when present, otherwise geometry sampled in UV space at up to 1024 px. A stored occlusion map can modulate its result. Only neutral source rotation was observed. Material shading, custom HDR environments, directional reflections and exact light placement are outside this model.
- Saved detail freezes the initial unlit reconstructed output per channel in a floating-point image. At full strength, the mixer adds the saved cache and subtracts the frozen output from the current reconstruction. This explains why the initial comparison can be close even when an action is missing. The frozen difference can leave ghosts after edits.

### Measured differences from the stored maps

The same six distinct private copies and 67 maps as in v0.9.0 were compared with Blender 5.1.2 at 256 px on occupied UVs. The first three columns of measurements summarize the per-map mean absolute errors for the editable reconstruction. The last two show the largest per-map mean error with saved detail fully enabled before editing, and with the saved cache alone. Base Color and Emission use sRGB. Normals use encoded RGB components. Height is signed.

| Channel | Maps | Rebuilt mean | Rebuilt median | Rebuilt worst | Matched worst | Saved worst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base Color | 16 | 0.05961 | 0.05107 | 0.13316 | 0.00065 | 0.00013 |
| Roughness | 13 | 0.04069 | 0.03251 | 0.16629 | 0.00009 | 0.00006 |
| Metallic | 13 | 0.00000 | 0.00000 | 0.00004 | 0.00001 | 0.00000 |
| Height | 14 | 0.09713 | 0.07311 | 0.28692 | 0.00042 | 0.00019 |
| Normal | 10 | 0.01554 | 0.01035 | 0.04229 | 0.00009 | 0.00009 |
| Emission | 1 | 0.00000 | 0.00000 | 0.00000 | 0.00000 | 0.00000 |

The single Emission example was black. Opacity and ambient occlusion corrections were checked on synthetic data only. Values are rounded to five decimals. These figures compare the imported cache with the Blender graph and say little about files outside this sample. They measure no rendered lighting or behavior after edits.

## Validation for v0.9.0

- Blender 5.1.2 for Windows ran 31 focused tests from the release ZIP. The panel harness checked 106 property bindings and 33 operator types. The importer opened eight local files at a 256 px cap and rebuilt the assigned stacks on the active object. These included a duplicate and a separate example. Private files stay outside this repository.
- A graphical Blender session with scripted events verified view switching, layer and mask targeting, brush controls, channel previews and straight strokes. In a synthetic test the initial dab, line and snapped line yielded 8, 218 and 296 painted pixels in succession. Changing brush settings added no pixels. A jacket with three materials retained its 3D framing across split, swapped, 2D and 3D views. A fresh instance reopened its saved workspace and painted mask target. The test used Blender input simulation. Physical tablet pressure, custom keymaps and the install dialog have not been verified.
- The new comparison test sampled 67 available channel images across six distinct projects at 256 px. A seventeenth material with a saved color had 3,952 triangles with zero UV area. It was excluded because there were no occupied texels to compare. This corrects the earlier explanation that the count of 16 was due to map size.
- Each error is the average absolute difference over occupied UV pixels and components of a single map. The table gives the mean, median and maximum across those map averages. Base color and emission are encoded sRGB, normals use encoded RGB components, and height uses signed values. **Saved** shows the worst mean error when displaying the original cached channel through the Blender graph. **Rebuilt** uses the reconstructed folder before any saved-color correction. A lower value is closer to the saved image.

| Channel | Maps | Rebuilt mean | Rebuilt median | Rebuilt worst | Saved worst |
| --- | ---: | ---: | ---: | ---: | ---: |
| Base color | 16 | 0.08705 | 0.06995 | 0.20431 | 0.00013 |
| Roughness | 13 | 0.04172 | 0.03007 | 0.16629 | 0.00006 |
| Metallic | 13 | <0.00001 | <0.00001 | 0.00004 | <0.00001 |
| Height | 14 | 0.15746 | 0.06624 | 0.97478 | 0.00019 |
| Normal | 10 | 0.01554 | 0.01035 | 0.04229 | 0.00009 |
| Emission | 1 | 0 | 0 | 0 | 0 |

The emission example was black. It says little about other emissive materials. The comparisons measure stored texture values, without Painter running. They cannot establish visual equivalence under different lighting, disprove missing actions or show that unsupported files will open. Keep the saved maps visible for the closest starting point, especially when working with height.

## Validation for v0.8.0

- The packaged add-on was exercised in Blender 5.1.2 for Windows using 26 focused tests and eight local import cases. The sidebar harness checked 93 property bindings and 24 operator types. This tests the controls programmatically. Physical pen input, drawing of the overlay and the installation dialog still need manual inspection.
- A native Texture Paint stroke was blocked by a displaced screen stencil. Centering it yielded 0.851 coverage through an alpha value of 0.85. A black brightness stencil also blocked the stroke. A saved local brush retained its stencil image and rotation after reopening. The keyboard combinations in the guide were checked in the installed default keymap.
- On six distinct private project copies, new object-level assignments matched 17 saved color images and nine ID images to points on translated UV meshes with changed slot names. Tests verified the clicked UV location, nonempty packed masks, shape keys and previous slot materials after reopening. The earlier color error reports used 16 materials. The v0.9.0 investigation identified a zero-area UV map on the excluded set. Eleven of the 12 slots without cached maps contained empty paint groups. The twelfth had recorded hits that did not reach its mesh.
- Color matching uses Euclidean distance in the source pixel representation. It uses image alpha for coverage and a smooth transition outside the tolerance. When dimensions divide evenly, a smaller destination mask averages matched source pixels. Other sizes use nearest sampling. A test checked a one-pixel mark, face and UV-island restrictions, transparent pixels and additive and subtractive picks.
- For each of the six distinct copies, the set with the longest recorded stack was rebuilt and baked into a new material at 256 px. All 48 packed channel outputs were read back after saving and reopening. The largest mean absolute difference was below 0.002 in the channels’ storage range. Byte channels were compared with their source after clipping to 0–1. A separate test exercised negative height, UV padding and switching among three materials on a single slot. These comparisons check a Blender round trip and do not establish equivalence to Painter.

## Validation for v0.7.0

These are headless Blender 5.1.2 checks, using 256 px maps for project comparisons. No original projects or derived artwork are included in the release.

- Recorded rectangle selections previously tested triangle centers. Using triangle overlap improved eight of 16 measured material rebuilds. Six remained unchanged at the reported precision. Two changed for the worse by less than 0.05 each. The mean of the 16 per-material absolute errors fell from 25.92 to 22.20 on a 0–255 sRGB scale, with a median of 17.84 and largest error of 52.10. These are differences between the uncorrected rebuilt color and the saved cache over occupied UVs. The maximum per-material mean was 0.034 for the default saved-map view and 0.166 for optional color correction. Other channels and final lighting can differ.
- Across six distinct project copies, 24 recovered paint layers separated into 84 editable color steps and 34 eraser folders. Four more steps produced no contributing marks. Comparing each affected material before and after separation gave a largest mean absolute difference of 0.039 on the same 0–255 scale, measured over the whole texture. This compares the importer’s own paint representations. Three additional original rows were already unrecovered before the split.
- An independent test rendered a known color and eraser sequence. It checked recoloring, disabling the eraser, recovering the original, preserving a mask link and rolling back after an intentional error. Saved paint instructions are grouped by consecutive colors within an action. An action can contain several strokes.
- A native Blender stroke changed four Cycles outputs together. The test checked a second mask, duplication, restored brush colors and saved images after reopening. The channel tests checked scalar blending, signed height constants, whiteout and reoriented tangent normal math, and independent channel preview and export.
- The sidebar test checked 83 property bindings and 21 operators. Physical pen behavior, viewport overlays and manual installation remain unverified. The new blend controls are user options. The importer still does not know the exact meaning of all recorded mode numbers.

## Validation for v0.6.0

- In Blender 5.1.2 the grouped unpacker converted 126 of 128 assigned source masks into 194 editable operations on six distinct project copies at 256 px. The other two masks were left as base images. This count excludes the hidden backups. Enabling each backup recovered the old mask. The largest per-mask mean absolute change when unpacked was 0.00119 on the 0–1 scale. This test compares two representations produced by the same reader and does not establish visual parity with Painter.
- With the same files and resolution, separating paint actions produced 1,076 steps across the same 126 masks, excluding backups. Both tests check saved and reopened scenes. A project with 46 masks produced 436 individual steps, including one mask with 208 recorded paint actions. The largest per-mask mean absolute change for the individual setting was also 0.00119.
- The individual option uses the boundaries of the original paint, polygon-fill and eraser actions. A paint action may cover multiple strokes. These are editable image steps with coverage in alpha. An eraser records where to return to the initial grayscale value. Its coverage does not remove data from the underlying image.
- All six Levels operations found in unassigned sets were checked against the CPU mask evaluation and Cycles. A synthetic stack verified live Levels, inversion, alpha, revising a generator and a filter as copies, toggling individual actions, backup restoration, duplication, save and reopen. Common edits update only the relevant mask branch. A separate three-material batch test checked preservation of existing edits, shared materials and the active slot.
- The mapping test recreated 16 embedded UV image fills and three saved planar placements in the six distinct project copies. Reapplying the recorded values produced mean absolute RGBA changes below 0.001. The comparison is internal to this importer. Imported 3D placement uses an approximate rectangular box without grid warping. The new first-surface mode casts rays within that box on a single evaluated mesh, including all its material slots. Synthetic tests exercised occlusion, depth limits, transforms, packed-channel reads and UV and triplanar fills.
- The sidebar binding test checked Blender data properties and operator arguments by calling the layout functions with a test layout. It does not check the appearance of the sidebar, the installation dialog, or interactive overlays.
- Generated mask steps store the settings needed to make new images. Only live Levels, inversion, blending and same-material mask links evaluate continuously. Recalculate filter snapshots after editing earlier steps. Very large splits can exhaust renderer resources. Reduce rebuild resolution, or group consecutive paint operations.

## Validation for v0.5.0

- `DataStroke.pressure` in one tested project used time-value pairs. Pressure samples and position keys did not always coincide. The add-on interpolates pressure by key time, applies size and flow minima and interpolates 3D path pressure along cubic segments. The mapping is inferred. It does not model exact stylus curves, tilt, jitter, per-dab randomness or all spacing conventions.
- `sourceTransparent` supplied procedural shapes and embedded images. Unknown shapes fall back to a circle. The replay approximates hardness and uses the bitmap’s brightness times alpha where available. The original alignment, culling and projection of each dab may differ. UV symmetry projects the mirrored surface point onto nearby triangles of the same set, using an approximate tolerance.
- After saving and reopening six distinct projects, the test read 2,420 supported brush and path records on assigned sets. Of these, 326 had varying or reduced pressure samples and 87 used bitmap tips. The test created local brushes from a representative of each available tip family or bitmap in each file. A separate rerun with shifted avatar meshes reproduced all 33 checked images.
- In Blender 5.1.2, native painting through black and half-alpha tips produced zero and approximately half coverage. Tests checked asset reuse and restoration, independent texture data, pressure interpolation, an asymmetric bitmap, 3D reflection in a UV view, and packing and reopening brush assets. These checks used Blender’s stroke operator and synthetic inputs. Pen hardware was not tested.
- On 16 materials at 256 px the median per-material mean absolute base-color difference dropped from 26.98 in 0.4 to 18.71 after the new replay and swatch changes. The largest mean dropped from 79.02 to 69.98. One material showed a small increase. These comparisons use the cached image in the same project and only occupied UV pixels. They do not evaluate the other material channels or arbitrary projects.
- The avatar export preset produced five PNGs with checked channel values. An eight-pixel padding test on two UV islands assigned to the same material on separate objects verified the exported color pixels, including the padding boundary. Padding grows by eight-connected rings and uses axial neighbors first. Nearby islands can meet within the requested margin.

## Validation for v0.4.0

- Blender 5.1.2 loaded the release ZIP for these tests. Across the six distinct private projects, three contained an additional 23 document texture sets without matching embedded scene material IDs. Their 174 rows are separate from the 237 rows on assigned materials. The stored row counts agreed with the document after saving and reopening. Each set could be copied to a hidden folder without changing the mesh material slots. No inference of a missing UV layout or intended destination is possible from these counts.
- In one project, four mask inputs referred to earlier anchors. The reader stores a snapshot at the anchor and approximates a position generator using the reference. Six grayscale Levels operations appeared on unassigned stacks. Their ranges and gamma are approximations. This does not execute arbitrary graphs or track edits to an imported anchor.
- New mask links were exercised across reordering, duplication, deletion, detachment, Cycles evaluation and file reload. Synthetic viewport events exercised region picking in Blender. A transfer test checked copying between two slots and preserving the original when no marks hit. In a private project one of the three missed rows hit another material and covered its UV area. Its intended destination remains uncertain. No automatic remapping is applied.
- At 256 px, over occupied UVs for 16 materials, the median per-material mean absolute base-color error was 0.009 for the saved-map view, 26.98 for the rebuilt stack and 0.034 with saved-color correction, in sRGB units from 0 to 255. The largest respective means were 0.034, 79.02 and 0.157. The reference is the cached image from the same project. This measures the initial color only, before edits.

## Validation for v0.3.0

- The document’s additional maps were linked to resource keys both with and without an `.image` suffix. IDs 0 through 5 were interpreted as color ID, occlusion, curvature, object normals, position and thickness from the supplied resource names. Tangent normals had a separate bitmap field. For the first mapped set in each of three projects, positions and normals sampled at triangle centroids correlated with mesh data in Y-up coordinates. The position maps differ in normalization. The add-on converts tangent normal green when the chosen input format is DirectX.
- Loaded 61 mesh maps from three private projects and seven from a public sample. Used the maps as masks, removed and reread individual entries, saved scenes and verified packed images on reopen. Native baking on synthetic offset planes checked ray occlusion from another slot, thickness at a known spacing, flat curvature and position direction. These maps are standalone estimates. No high-poly transfer, dilation, supersampling or external blocker meshes are used.
- In a native Blender texture-paint stroke test, a black mask blocked the stroke, inversion allowed it and a half-alpha image applied about half strength. The prior stencil settings were restored. Synthetic projector tests covered moving, scaling, rotating and resetting decal and stencil boxes, preserving old pixels and reopening the file.
- On two avatar body sets, compared the original imported geometry with the same mesh translated away from its recorded location and matched by material name. The 33 reconstructed paint and mask images agreed exactly after saving, reopening and replaying via the recorded mesh at 256 px. This is a consistency check between two instances of the importer. The three previously unresolved source paint rows remain unresolved.

## Validation for v0.2.0

All tests below ran in Blender 5.1.2 for Windows using copies. No separate Painter installation was used. The measurements describe the tested projects only.

- Across six distinct projects, reconstructed 237 layer and folder rows on 29 materials. The 67 source folders and the depth and order of the child rows were retained. All 128 source masks received editable images, including blank masks. Three paint rows produced no matching pixels and remained hidden placeholders. Other source effects were omitted or approximated. Saving and reopening preserved the stack and its packed images.
- Decoded 16 distinct bitmap inputs across these projects. Reused bitmaps as stamps and as editable copies. Changed copies independently and checked the source images after reopening.
- Tested moving folders and children, independent mask painting targets and snapshots, generated mesh position and UV border masks, channel opacity, layer duplication, mask preview and PNG export. The export test opens all eight channel files and checks known colors, scalar values, DirectX normal orientation, mask direction and channel packing. It checks that temporary scenes, materials, objects, meshes and images are removed.
- `tests/compare_test.py` uses Cycles to evaluate the base-color output. The comparison below uses 256 px square maps and only pixels inside UV triangles on each material. Sixteen materials had a saved map of that size and occupied pixels. Each material’s score is its mean absolute RGB difference from the imported saved map, in 8-bit sRGB levels. The median and maximum are over those material scores.

| View | Median difference | Largest mean difference |
| --- | ---: | ---: |
| Rebuilt folder hidden | 0.009 | 0.034 |
| Raw reconstruction | 39.596 | 79.020 |
| After Match Saved Colors | 0.034 | 0.157 |

The last row measures the initial fit to an image already in the file. It gives no evidence for the fidelity of edits, other channels or individual material effects. The correction stores a linear render of the current rebuilt color in a packed image. The shader adds the difference between the original cache and that frozen render to the live rebuild. This can leave visible remnants if a source layer is removed, especially where the raw reconstruction differs substantially.

## Earlier validation for v0.1.0

- Tested on Windows with Blender 5.1.2 in background mode. The six distinct private projects covered both document encodings, 29 material slots and 68 saved channel maps. Twelve slots lacked any cached channels. A separate public sample from [NVIDIA’s SimReady Foundation](https://github.com/NVIDIA/simready-foundation) was also tested. No test artwork is included.
- Parsed documents, matched material IDs, decoded all saved channel maps and checked dimensions and finite values. Ran Blender imports with a 256 px cap, changed layer and mask pixels, saved a new scene and verified those pixels after reopening. Repeated at 2048 px on two avatar projects. Checked object-level slot replacement against a shared mesh and an armature modifier, and checked separate-object import.
- Synthetic Blender tests exercise native brush strokes, independent mask and color canvases, decal transparency, stencil brightness, rotation, clipping, selected faces and placement rays. The placement test feeds synthetic events to the add-on in a real Blender view context. It does not exercise a human dragging the mouse, the rendered viewport overlay or the graphical installation dialog.
- Original mark recovery was spot-checked on project copies. Some of the selected layers produced color and mask images, and some recorded hits produced no pixels. There was no side-by-side comparison with Painter.

Use copies of trusted files. This reader has size and structure checks but has not been audited for hostile input. Unexpected object types, material layouts, HDF5 variants or oversized maps can fail import. A large project may require substantial memory, even with a small preview cap.

## Smart mask records

The [preset reader](../io_scene_spp/preset_read.py) checks the record signature, version, class and final offset. Only local `DataSmartMask` records are accepted for .spmsk. The [translator](../io_scene_spp/smart_recipe.py) takes parameters from the action stack and supported nested sources. It stores validated .sbmask steps in the scene with a digest of the chosen record for duplicate detection. Graph names select local algorithms. Embedded code and remote resources are never evaluated.

Some .spp mask actions use explicit bitmap references for curvature, position, object normals, thickness or ambient occlusion. Input indices are scoped to the individual action. The reader can separate a supported, full-strength first generator on an initially black mask when unpacking its effects. It preserves a composite when separate operations would change the surrounding blend. Generator internals, numeric blend codes and grading conversions remain inferences. See [smart masks](smart-masks.md) for user-facing limits.

[Adobe’s blend descriptions](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/blending-modes) describe what artists see. The mapping from stored integers is inferred separately. In a comparison of 13 blend operations across six saved maps, treating layer code 10 as Multiply had the lowest combined absolute error. Individual results varied. Existing records keep their original code on an unchanged save. New Multiply edits still use the earlier observed code 4. The add-on no longer assumes that explicit Linear Burn can use code 10 in a layer-preserving project copy.

For approximate triplanar mapping, explicit generator switches and selected projection records choose three samples from an object-space frame. Axis weights come from the absolute normal components. Sharpness raises those weights before normalization. This uses shared mesh positions across UV cuts. It cannot reproduce all Painter projector transforms or independently edited materials.

## Smart material records

The [reader](../io_scene_spp/mat_recipe.py) expects a complete `DataLayersPreset` with a `DataLayerGroup` root. It walks each substack in reverse storage order and interprets the supported per-channel flags. The local asset retains a validated numerical recipe and display labels. It does not retain the input path or an executable graph. Depth, size, layer count, generated fields and mask step count are bounded. A recipe is validated again before use after reopening a .blend.

On the 121 local test presets, Blender created 684 rows including folders and 342 masks on a test mesh. All 121 shelf previews were distinct, and 315 masks were nonuniform on this particular mesh. The others include inputs that depend on geometry or are missing. These are coverage checks. The procedural textures, color handling, per-channel blending and projections are approximations. Some filters such as spatial sharpening are omitted along with unsupported auxiliary channels and resource references. See [smart materials](smart-materials.md) for editing and export limits.

## Authoring a project from a Blender mesh

[Model capture](../io_scene_spp/mesh_capture.py) evaluates a temporary mesh for every selected object. Corner attributes determine where vertices must split. The active UV map goes first. Positions rotate from Blender Z up to Y up and normals use the inverse transpose. Mirrored objects reverse winding. Blender supplies tangent frames for triangles and quads. N-gons use the UV gradient on their loop triangles.

[Scene serialization](../io_scene_spp/scene_write.py) writes a 512-byte Assimp-derived header, length-prefixed nodes, mesh records, material properties and empty trailing tables. The child references point to static surfaces. A center and half of the longest extent normalize the model. Root metadata and the scene’s Qt value table store the original bounds. This interpretation follows the sampled projects. Material IDs are deterministic local identifiers. Their generation in Painter is unknown.

[Document creation](../io_scene_spp/project_create.py) builds a revision 91 class table and a metallic/roughness default stack, or reads a local single-stack .spt. The latter option retains template editor settings and resources. The writer checks both document and default material byte round trips before using the supplied fields. Each texture set gets new object IDs and a separate copy of the material settings. No external shader or environment is bundled with the built-in setup.

The layer and cache paths are shared with source-preserving copies. The model ID check runs on the temporary output before it is published. The tests independently inspect the container via h5py. These checks cannot establish that Painter accepts or renders the output. In particular the binary header, shader defaults and cache regeneration are inferences.


## Linked model geometry

The first length-prefixed node in the static scene contains optional metadata after the child nodes. The reader looks for the three-component `ALG_PRE_NORMALIZATION_CENTER` and scalar `ALG_PRE_NORMALIZATION_RADIUS`. The latter behaves like a half-extent in the test files. We rotate the center to Blender coordinates and place the object with a uniform scale. Units vary across projects.

A fresh import records a source scene digest, part indices, slot bindings, a topology digest and a vertex index attribute. [The update path](../io_scene_spp/model_write.py) reads evaluated geometry in the original normalized space and writes only arrays supported by the existing scene records. A UV seam must already have separate source vertices. Edited shapes can update normals and tangent frames. Updating only the UVs preserves positions and normals. Geometry edits cannot update existing stroke projections or baked maps by themselves.


## Saved color and normal coverage

The final component of a cached Base Color texel records how much paint contributed to the channel. It is independent of material opacity. For example, a white mark surrounded by unpainted texels can have black RGB where its coverage is zero. Displaying just RGB makes that region black. The standard Painter shader shows neutral gray there.

For each observed sRGB cache, [the reader](../io_scene_spp/cache_view.py) decodes stored RGB into linear light and adds 0.5 times the uncovered fraction for Base Color. It averages in linear light when preparing a smaller preview. Emission has a black background. This follows the Base Color calculation in [Adobe’s public sampler](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/scripting-and-development/shader-api-reference/libraries-shader-api/lib-sampler-shader-api). The same neutral value starts reconstructed Base Color in the shader graph and the 2D preview. Old scenes retain their stored images and earlier reconstruction rules.

A partially covered tangent normal needs its direction recovered before attenuation. We unweight its components, reconstruct the tilt angle, scale that angle by coverage and encode it for Blender. A zero contribution gives a flat normal. The implementation keeps fully covered normal components for editing, with the selected green-axis convention. Blender normalizes those when shading. See [Adobe’s normal shader reference](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/scripting-and-development/shader-api-reference/libraries-shader-api/lib-normal-shader-api).

[The synthetic tests](../tests/cache_view_test.py) use an independent scalar calculation. [The project test](../tests/cache_view_import_test.py) compares original cache values to Blender pixels across the image and along coverage transitions. Both check the reader. Neither establishes the look of a particular custom shader or a live comparison in Painter.
