# Save a new Painter project

**Experimental. Keep your original and an editable .blend.** The add-on can save a new `.spp` from an imported project. The output has been reopened in the add-on and checked with an independent HDF5 reader. Opening, editing and rendering those copies in the Painter application still need verification.

## Make a copy

1. Import a trusted `.spp` with version 0.20 or later. Choose a texture set, add a paint layer and paint a mark. To recover existing source layers, choose **Rebuild Original Layers**.
2. Save your Blender scene. The save icon packs edited images into a `.blend`. This is your working copy.
3. Click the arrow next to **Export**, then **Painter project (.spp)**. The same command is under **File → Export → Substance Painter Project (.spp)**. It works in Object mode and Texture Paint.
4. Choose what to keep using the table below. The suggested filename is new. If an output file already exists, choose a different name.
5. Save the copy. Import it into a fresh Blender scene and check the saved maps. Rebuild its layers to inspect masks and fills. For delivery to another artist, also check it in the intended version of Painter first.

| Contents | What the file contains | Best for |
| --- | --- | --- |
| **Editable layers** | Original layer data plus supported edits. A new painted layer becomes a fill with a project bitmap. Mask steps become a grayscale image. | Keeping the original material stack and the ability to move, tint or mask added layers. |
| **Combined appearance** | One fill with the current supported channels baked to images. A **Before Blender** folder retains the source stack underneath. | Reproducing a Blender effect, unsupported blend or reconstruction adjustment. |

The **Bake size** controls saved previews and the combined fill. **Layer size** uses each material’s new layer setting, up to 4096 px. A small preview gives a smaller file and a softer result when reopened. New editable paint uses the layer image’s own resolution. **All imported texture sets** includes other edited materials from the same import. Turn it off for just the active material. Combined appearance can change the quality of the original maps, especially if the scene was imported at low resolution.

## What stays editable

- The source mesh and existing embedded resources stay in the file. Changes to Blender geometry, UVs, armature, modifiers and object placement stay in the `.blend`.
- Original action records survive when left intact. Supported edits include renaming, visibility, opacity, selected blend modes, layer order, folders and some uniform color or value changes. Repainting a simple UV bitmap can replace its image while keeping the layer ID. Deleting or moving a reconstructed row changes the copy. Hide the **Rebuilt** folder to use the original source stack instead.
- New solid fills, image fills and folders keep separate rows. A painted mark or decal becomes an embedded texture. Stroke paths, pen telemetry, individual mask steps, brush settings, projector handles and generators do not become equivalent Painter tools. Independent material coverage can be recorded in the bitmap alpha.
- For a multi-tile material the active image corresponds to tile 1001. The writer uses geometry mask exceptions to confine additions to that tile. In combined mode the **Before Blender** group stays active on the other tiles. Check seams and visibility carefully. Changes to original rows shared with other tiles can require combined mode. Multiple stacks per set are unsupported.

## Troubleshooting

**The command is dimmed.** Select the imported mesh and its material. A scene made before 0.20 lacks the required source identity. Keep your scene and reimport a fresh copy to start a new project round trip. A material created entirely in Blender can be saved as a scene or as texture maps.

**The file moved.** Use **Original project** in the file selector to point to an unchanged copy. The document must match the one used at import. Keep it until you have finished saving new project copies.

**The layer edit needs baking.** Use **Combined appearance** for procedural effects, adjustments to saved-detail matching, duplicated original records, transformed inputs and other unsupported edits. If just one material needs baking, turn off **All imported texture sets**. The result always uses the original file as its starting point.

**The project was rejected.** A file may use a different document revision, an unsupported cache, a missing tile, excessive memory, ambiguous references or another layout. The writer stops when it cannot validate the source or result. For large files, try a single material at 1024 px. Keep the `.blend` and [export maps](reference.md#export-texture-maps) if the original layout is unsupported.

See [format details](format.md#project-copies) and [reproducible tests](testing.md#project-round-trips).
