# Save a new Painter project

**Experimental. Keep your original and an editable .blend.** The add-on can save a new `.spp` from an imported project. The output has been reopened in the add-on and checked with an independent HDF5 reader. Opening, editing and rendering those copies in the Painter application still need verification.

To include [model edits](model-edits.md) with the same topology, choose a **Model** option in the file browser. For a plain Blender mesh or a different topology, see [Create a project from a model](new-project.md). That command creates a fresh document.

## Make a copy

1. Import a trusted `.spp` with version 0.20 or later. Choose a texture set, add a paint layer and paint a mark. To work on an existing layer, [click it under **Original**](original-layers.md).
2. Save your Blender scene. The save icon packs edited images into a `.blend`. This is your working copy.
3. **Ctrl-click Save** in the Painter workspace. You can also click the arrow next to **Export**, then **Painter project (.spp)**. The same command is under **File → Export → Substance Painter Project Copy (.spp)**. It works in Object mode and Texture Paint.
4. Review the summary beside the file list and choose what to keep using the table below. The summary flags common cases. Full checks run on export. The suggested filename is new. If an output file already exists, choose a different name.
5. Save the copy. Import it into a fresh Blender scene and check the saved maps. Rebuild its layers to inspect masks and fills. For delivery to another artist, also check it in the intended version of Painter first.

| Contents | What the file contains | Best for |
| --- | --- | --- |
| **Editable layers** | Original layer data plus supported edits. A new painted layer becomes a fill with a project bitmap. Mask steps become a grayscale image. | Keeping the original material stack and the ability to move, tint or mask added layers. |
| **Bake edited layers** | The same stack with affected blends captured as images. For certain edits to existing single-tile layers the original goes into a hidden backup. | Keeping neighboring layers editable when one layer needs a bake. |
| **Combined appearance** | One fill with the current supported channels baked to images. A **Before Blender** folder retains the source stack underneath. | Reproducing a Blender effect, unsupported blend or reconstruction adjustment. |

The **Bake size** controls saved previews, generated layer inputs and the combined fill. **Layer size** uses each material’s new layer setting, up to 4096 px. A small preview gives a smaller file and a softer result when reopened. New editable paint uses the layer image’s own resolution. **All imported texture sets** includes other edited materials from the same import. Turn it off for just the active material. Combined appearance can change the quality of the original maps, especially if the scene was imported at low resolution.

## Example · tint a jacket and keep its mask

1. Choose the jacket texture set. Apply a fabric material, add a mask and paint over a seam. Adjust the hue and lower the layer opacity.
2. Choose **Editable layers**. The fabric channels and tint become images on the same row. The mask stays separate. Open the new file and rebuild the layers. Toggle the mask or adjust strength to check that the seam still responds.
3. For an Overlay logo, choose **Bake edited layers**. The logo captures its interaction with the fabric at full strength. Its mask and opacity still work. Changing the fabric underneath later cannot recalculate the Overlay operation. Keep your `.blend` for that.
4. For an adjusted new folder, look for **Baked folder result** above its children. Turn it off to reveal the unadjusted inputs. If an imported layer needed a replacement, check **Before Blender • Edited sources** at the bottom. It holds the original records and starts hidden.

## What stays editable

[Vector fills](vector-art.md#save-an-editable-vector-fill) keep the original paths in the .blend. An unchanged .spp retains its embedded artwork. Enable **Vector fills** to try exporting new UV color fills as paths in revisions 82 and 91. Fill pixels that no longer match their source artwork are saved as images. Keep the option off for normal bitmap output.

- Editing an existing original mask in **Editable layers** appends one opaque grayscale fill to its mask stack. [Recover the earlier mask](original-layers.md#recover-an-earlier-mask) by hiding this fill after unpacking. Removing the mask removes its inputs.
- Simple [shared colors](shared-colors.md) can use anchors and references. Keep the solid source below its linked fills. A new source with a color adjustment stores the resulting color. A supported original perceptive filter can keep its own slider values. Complex links and masks may need baked inputs.
- The original mesh stays in the file by default. You can include the current pose and same-topology geometry edits. The rig, shape key controls and live modifiers stay in the .blend.
- Original action records survive when left intact. Supported edits include renaming, visibility, opacity, selected blend modes, layer order, folders and some uniform color or value changes. Repainting a simple UV bitmap can replace its image while keeping the layer ID. Deleting or moving a reconstructed row changes the copy. Hide the **Rebuilt** folder to use the original source stack instead.
- New solid fills, image fills and folders keep separate rows. A painted mark or decal becomes an embedded texture. Stroke paths, pen telemetry, individual mask steps, brush settings, projector handles and generators do not become equivalent Painter tools. Each material input can carry its own coverage. Partial additive height and detail normals use image alpha for strength. After reopening, that first reduction is part of the image.
- Temporary solo previews are ignored for layered copies. Choose **Combined appearance** to capture exactly which layers are visible during solo.
- A single-tile set can save a [geometry mask](geometry-masks.md) based on original part names independently of the layer's paint mask. The names come from the project. Changing a Blender object name does not change the list in the project.
- Use [Separate UV tiles](uv-tiles.md) on import to paint individual tiles. The writer uses geometry mask exceptions to confine new rows to each tile. In combined mode the **Before Blender** group stays active on other tiles. A shared original layer can require combined mode. Import without separation to work on tile 1001 alone. Check seams and visibility before sharing. Multiple material stacks in one set remain unsupported.

## Troubleshooting

**The project copy command is missing.** Select the imported mesh and its material. A scene made before 0.20 lacks the required source identity. Keep your scene and reimport a fresh copy to start a new project round trip. For a material made in Blender choose **New project from model**.

**A surface changes when I rebuild it.** Procedural effects can differ. The [original layer list](original-layers.md) starts with **Match** enabled when saved images are available. Toggle it on the rebuilt folder to check what the correction contributes. At its original strength the automatic correction belongs to the preview. **Editable layers** can preserve the source effects while saving supported edits. If you adjust the correction or capture it manually with **Match saved channels**, use **Combined appearance** to include it in a project copy.

**The file moved.** Use **Original project** in the file selector to point to an unchanged copy. The document must match the one used at import. Keep it until you have finished saving new project copies.

**The layer edit needs baking.** Try **Bake edited layers** for a changed surface, a duplicate of a source fill or a different blend. Use **Combined appearance** for adjustments to saved-detail matching, shared multi-tile source edits, changes to original folder filters or other unsupported operations. If just one material needs baking, turn off **All imported texture sets**. The result always uses the original file as its starting point.

**The project was rejected.** A file may use a different document revision, an unsupported cache, a missing tile, excessive memory, ambiguous references or another layout. The writer stops when it cannot validate the source or result. For large files, try a single material at 1024 px. Keep the `.blend` and [export maps](reference.md#export-texture-maps) if the original layout is unsupported.

See [format details](format.md#project-copies) and [reproducible tests](testing.md#project-round-trips).
