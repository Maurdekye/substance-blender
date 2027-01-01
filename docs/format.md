# Importer notes and validation

This is a read-only implementation for a subset of Painter projects. No Adobe SDK or official specification of the complete project contents was used. Adobe’s [scripting interface](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/project) runs inside Painter. This add-on uses only project data and Blender’s bundled Python and NumPy.

## Observed in sample files

- The [HDF5 container](https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html) used superblock version 0, 64-bit addresses, symbol-table groups, v1 object headers and byte datasets with contiguous or chunked v3 layouts. `archive.py` reads only this subset. It does not follow external links.
- `paint/scene.assbin` contained an Assimp-derived binary model. Mesh records had indexed triangles, position arrays, normals, optional colors and UV channels. After the mesh records, the material property records included `?mat.name` and `$mat.uid`. Each mesh material index led to a UID that matched a document texture set and texture-cache group. No name similarity is necessary inside the project.
- `paint/document.bin` began with little-endian `0x1b7c2fdd`. The samples had two document encodings. Version 0 repeated tagged fields, with null markers and absolute end offsets. Version 1 used class schemas and instances. The reader validated the object end offsets and reached the exact end of each tested document. The encoding version is distinct from the Painter application version.
- `texture-cache/<UID>/<group>/<channel>` stored Qt-style properties and a raw LZ4 block for each available channel. Cached colors and emission used 8-bit sRGB, roughness and metal used pairs of bytes, and height and normals used half floats. Channels can be absent even in a valid texture set. The composite is a snapshot of the last cached result.
- Some source bitmaps are addressed by a version token ending in `.image` in the resources group. Direct data and short `.S4TID` redirects were observed. The supported v2 payloads contain Qt-style properties followed by raw LZ4 pixels or rectangular JPEG 2000 tiles. Decoding a JPEG 2000 resource uses Blender’s OpenImageIO bindings and one temporary tile file. Imported resources are packed as byte images with a vertically reversed row order. This can lose precision and cannot reproduce arbitrary color profiles. The resource reader doesn't follow external URLs.
- `DataStroke3D` records in these projects appear to have cubic control points grouped in sets of three after the starting point. The add-on samples the curves, looks up nearby mesh triangles and paints circular marks at the mapped UVs. A sampled point far from the active mesh can be skipped.
- The parser uses [SubCraft’s format notes](https://github.com/Aalzard/subcraft/blob/2f235b5029882f3802634aa6f246f6ba7ac1326e/docs/spp-research.md) and its [mesh layout research](https://github.com/Aalzard/subcraft/blob/2f235b5029882f3802634aa6f246f6ba7ac1326e/crates/mesh/src/spp/assbin.rs) as references. [Material Painter](https://github.com/alla2001/material-painter/blob/master/docs/substance-painter-import.md) also documents support for older project files. The add-on has its own Python readers.

## Interpretation and approximations

Painter mesh positions are treated as normalized Y-up coordinates. Node transforms, skinning and original scene units are not reconstructed. Exact repeated triangles with identical vertex order are discarded, and the count is added to the import report. Use an existing Blender avatar if you need its original geometry or armature.

The first stored UV map is used for a new mesh. Matching the cache row index to increasing V yielded lower color differences across most measured UV seams. This supports the orientation but is not a ground-truth comparison with Painter. The automatic normal format interprets `normalMapSyscoord = 0` as DirectX and 1 as OpenGL. Green is flipped for DirectX. Unwritten normals become flat and empty roughness pixels use a neutral fallback. Height drives Blender bump with a small fixed distance. Studio lighting, height scale, color management and material defaults can change the final appearance.

The importer records numeric instructions for selected fill and paint actions. Optional replay uses the active mesh’s BVH and UVs. Screen rays use the stored projection and view matrices. UV islands and connected components use shared edges. Rectangles test triangle centers. Brush replay uses approximate circles, spacing, opacity and one mirrored copy where supported. It cannot exactly reproduce Painter’s culling, stroke pressure, brush tips, geometry masks, procedural inputs or layer blending. A successful reconstruction means that marks were recovered, not that a visual match was measured.

For common procedural sources the add-on reads exposed numeric parameters and builds its own approximations. [SubCraft’s procedural notes](https://github.com/Aalzard/subcraft/blob/main/docs/spp-procedurals.md) also describe parameter storage and the uncertainty around numeric blend identifiers. Adobe documents [Painter blending modes](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/blending-modes) and [layer stack operations](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/layerstack-module/navigation). The file format’s numeric values were not established from those APIs. Many saved effects and per-channel blending modes have no equivalent in this importer. Lighting filters, anchor dependencies, triplanar sampling, grid deformation and exact layer isolation are incomplete or omitted.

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
