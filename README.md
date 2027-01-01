# Substance Blender

Open a Substance 3D Painter `.spp` project directly in Blender, paint on an avatar, add masked material layers and project decals. Save the result as an editable `.blend`. Everything runs locally in Blender. Painter, a separate Python installation and a network connection are unnecessary.

**Experimental v0.1.0 · tested on Blender 5.1.2 for Windows.** The starting material uses Painter’s saved channel images. New layers are fully editable. Recovery of individual original marks is partial. This version cannot save an `.spp` or reproduce the complete Painter engine.

[Download the add-on ZIP](https://github.com/Maurdekye/substance-blender/releases/download/v0.1.0/substance-blender-0.1.0.zip) · [Format and test notes](docs/format.md)

## Start with an avatar

1. In Blender, open **Edit → Preferences → Add-ons**. Use the menu at the top right to select **Install from Disk** and choose the release ZIP intact. Enable **Painter Project • Avatar Layers**. The GitHub source archive has a different folder layout.
2. In **Object Mode**, choose **File → Import → Substance Painter Project (.spp)**. Work from a copy of a trusted project. Choose the destination and map size in the file browser. The importer opens the file read-only.
3. Switch to **Material Preview**. In the 3D Viewport, press **N** and open **Painter**. Select a material slot to choose the texture set. If the new object is tiny or off screen, use **View → Frame Selected**.
4. Add a **Fill layer**, choose a color, add a **Black mask** and click **Paint mask**. Set the brush to white to reveal the fill and black to hide it. **Preview mask only** shows coverage. Turn it off to see the material.
5. Use **Exit painting** in the panel, then **File → Save As** to save a new `.blend`. The add-on packs dirty layer and mask images before saving. **Pack edits now** does this on demand. Keep the add-on enabled for layer controls when reopening the file.

### Import destinations

| Choice | Result |
| --- | --- |
| New mesh | A single triangulated mesh in Painter space, with UV sets, normals and material slots. This mesh has no avatar rig, shape keys or animation. |
| Separate objects | One object per distinct embedded mesh name. Parts sharing the same material use one texture set. |
| Active mesh • matching slots | Keep an existing Blender mesh and armature. Exact material names with saved maps receive new object-level materials. Unmatched and uncached slots stay as they were. Check the UV layout beforehand. This option changes material assignments on the active object. |

The default cap is **2048 px per side**. Pick 256 or 512 for a quick inspection, or increase the cap to retain larger maps. Choose the import size before painting. New layer size controls subsequent paint images and masks. Large projects can block the UI while decoding and packing. If automatic normal orientation looks inverted, import again with the other normal setting.

### Layers, masks and objects

- **Paint layer** creates transparent pixels. Click **Paint** beside Base Color to target that image with Blender’s Texture Paint brushes. **Fill layer** starts with constant material values. Enable roughness, metallic, height, emission and opacity as needed. A paint layer’s alpha and mask control coverage for its enabled channels.
- Rename layers in the list. The top row draws last. Toggle visibility, reorder with arrows, adjust opacity, or choose normal, multiply, add, subtract, screen or overlay color blending.
- Each layer can have one editable grayscale mask. Start with white or black, invert it, disable it, or paint on it directly. For a part-specific mask, add a layer with no mask, enter Edit Mode, select faces on the active material and use **Mask From Selected Faces**. Return to Object Mode to paint.
- Painting targets one material at a time. On a multi-material mesh the panel selects the active slot’s faces. Use **Exit painting** to restore the prior face selection. Linked mesh instances need single-user mesh data for this selection. Always check the canvas name above the brush controls before painting.
- Masks and paint live in UV space. Overlapping UVs share paint. The current editor expects one 0–1 UV tile. Use the same UV map for display and painting.

### Place a decal or paint through a stencil

1. In Object Mode, open **Decals & Stencils**. Select a loaded image or use the folder button to load and pack a PNG or other supported image.
2. Choose **Place color decal**, **Brightness** or **Alpha**. Brightness multiplies intensity by transparency. Alpha uses transparency alone. Use a transparent PNG for a cutout.
3. Hover over the active material. The outline shows the projected area. Scroll for size, Shift-scroll for rotation, click to place, or press Esc to cancel. Adjust **Depth / width** to reduce projection through thin surfaces.
4. A decal becomes a new editable image layer. A stencil creates a new transparent layer with a projected mask. Click **Paint** to brush through it. The mask hides out-of-shape pixels non-destructively, so disabling it can reveal paint outside the stencil.

Projection rasterizes onto UVs at placement time. Reposition by undoing and placing again. It uses the evaluated mesh and a front-facing depth slab. Nearby overlapping faces can also receive the projection. Apply the decal in the intended pose. Quad-view and nonuniform object scale can affect placement.

### What survives from Painter

Open **Original Painter Stack** to inspect names, folder nesting, visibility and action types. This list describes the source. Hiding an imported decal in the original composite or removing an original brush stroke from it is not possible. Recovered layers are copies above that composite.

- **Copy solid values to new fill** reuses supported constant fill parameters without original masks or effects.
- **Recover marks as new layer** attempts to rasterize recorded polygon fills, UV clicks, projected clicks, brush strokes and mask marks onto the current mesh. The result can be paint, a mask, or both. If a mask has no matching solid fill, adjust the new fill color yourself. Inspect the result before relying on it. Some actions may miss the mesh, overlap or be skipped.
- Look for **SPP •** in Blender’s Text Editor for an import report. Uncached sets keep a fallback material on a new mesh. Channels never cached by Painter may be absent. The importer does not run generators, compiled materials, smart masks, procedural filters, anchor chains or Painter’s original brush engine. Original per-layer bitmap resources, exact brush dynamics, multiple tiles, original rigging, texture baking and native Painter export are outside this version.

## Develop and test

Build the release ZIP with `python -B package.py`. The builder includes only the listed Python modules and credits. For background tests on Windows, set `BLENDER_BIN` to the Blender executable if you use a custom installation.

```powershell
.\test.ps1 -Script tests/projection_test.py
.\test.ps1 -Script tests/placement_test.py
.\test.ps1 -Script tests/stroke_test.py
```

To exercise native import and save/reload, put copies of your own projects in the ignored `samples/` directory and run `.\test.ps1 -Script tests/sample_test.py`. The optional standalone check `python -B tests/inspect_samples.py --full` requires NumPy. No project files are distributed.

Independent project. See [credits and references](io_scene_spp/CREDITS.txt).
