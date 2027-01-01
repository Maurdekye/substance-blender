# Substance Blender

Open a Substance 3D Painter `.spp` project directly in Blender, paint on an avatar, add masked material layers and project decals. Save the result as an editable `.blend`. Everything runs locally in Blender. Painter, a separate Python installation and a network connection are unnecessary.

**Experimental v0.2.0 · tested on Blender 5.1.2 for Windows.** The starting material uses Painter’s saved channel images. You can rebuild the original stack as editable Blender layers or paint directly above the saved maps. Rebuilding is approximate. Keep your original project. This add-on cannot save an `.spp` or reproduce the entire Painter engine.

[Download the add-on ZIP](https://github.com/Maurdekye/substance-blender/releases/download/v0.2.0/substance-blender-0.2.0.zip) · [Format and test notes](docs/format.md)

## Start with an avatar

1. In Blender, open **Edit → Preferences → Add-ons**. Use the menu at the top right to select **Install from Disk** and choose the release ZIP intact. Enable **Painter Project • Avatar Layers**. The GitHub source archive has a different folder layout.
2. In **Object Mode**, choose **File → Import → Substance Painter Project (.spp)**. Work from a copy of a trusted project. Choose the destination and map size in the file browser. The importer opens the file read-only.
3. Switch to **Material Preview**. In the 3D Viewport, press **N** and open **Painter**. Select a material slot to choose the texture set. If the new object is tiny or off screen, use **View → Frame Selected**.
4. Add a **Fill layer**, choose a color, add a **Black mask** and click **Paint mask**. Set the brush to white to reveal the fill and black to hide it. **Preview mask only** shows coverage. Turn it off to see the material.
5. Use **Exit painting** in the panel, then **File → Save As** to save a new `.blend`. The add-on packs edited images before saving. **Pack edits now** does this on demand. Keep the add-on enabled for layer controls when reopening the file.

To start on an existing Blender model without an `.spp`, select a UV mesh and use **New Painter Material** in the Painter sidebar. This assigns a new material to the active slot and starts with the old material’s diffuse color. An existing shader network stays on the old material. Save a copy of your scene first.

Upgrading from 0.1? Reimport an `.spp` in a new scene to populate the new source records. Older `.blend` files lack some source information.

### Import destinations

| Choice | Result |
| --- | --- |
| New mesh | A single triangulated mesh in Painter space, with UV sets, normals and material slots. This mesh has no avatar rig, shape keys or animation. |
| Separate objects | One object per distinct embedded mesh name. Parts sharing the same material use one texture set. |
| Active mesh • matching slots | Keep an existing Blender mesh and armature. Exact material names with saved maps receive new object-level materials. Unmatched and uncached slots stay as they were. Check the UV layout beforehand. This option changes material assignments on the active object. |

The default cap is **2048 px per side**. Pick 256 or 512 for a quick inspection, or increase the cap to retain larger maps. Choose the import size before painting. New layer size controls subsequent paint images and masks. Large projects can block the UI while decoding and packing. If automatic normal orientation looks inverted, import again with the other normal setting.

### Layers, masks and objects

- **Paint layer** creates a transparent base-color image. **Fill layer** starts with constant values. Enable any of the eight channels. Click the brush beside a channel to paint it. A constant becomes an image filled with that value. The **X** beside a channel returns it to its constant. On a paint layer the base-color image’s alpha controls coverage for every channel, even if its color contribution is off.
- Choose a color blend mode, adjust hue, saturation and value, or use **Channel strengths** to change individual contributions. **Multiply AO in preview** darkens base color using ambient occlusion. The exported base color stays independent.
- Rename, show, hide and reorder layers. The top layer draws last. Create a folder above the layers you want to group. Select the row below it and use the right arrow to move inside. Left moves a row outside. Deleting a folder ungroups its children. Duplicate a layer or folder for a separate editable copy.
- Start with a white or black mask. Paint on it, invert it or disable it. For part-specific coverage, add a layer without a mask, enter Edit Mode, select faces on the active material and use **Mask From Selected Faces**. Return to Object Mode to paint.
- **Mask Layers & Filters** adds paintable images to the base mask, including UV borders, position, noise, wear, stitches and geometric patterns. Choose how each image combines with the result above it. Extra masks apply from top to bottom. A black base needs Add, Screen or Replace to reveal a new pattern. **Paint selected mask** targets one image. **Merge into base mask** flattens the visible masks before the whole-mask invert switch.
- Filters such as Levels, Blur, Outline and Grow create a snapshot of the current combined mask in Replace mode. Edit or hide that image, or delete it and generate a new one after changing lower inputs. Generated patterns and filter snapshots are raster images.
- Painting targets one material at a time. On a multi-material mesh the panel selects the active slot’s faces. Use **Exit painting** to restore the prior face selection. Linked mesh instances need single-user mesh data for this selection. Always check the canvas name above the brush controls before painting.
- Masks and paint live in UV space. Overlapping UVs share paint. The current editor expects one 0–1 UV tile. Use the same UV map for display and painting.

### Place a decal or paint through a stencil

1. In Object Mode, open **Decals & Stencils**. Select a loaded image or use the folder button to load and pack a PNG or other supported image.
2. Choose **Place color decal**, **Brightness** or **Alpha**. Brightness multiplies intensity by transparency. Alpha uses transparency alone. Use a transparent PNG for a cutout.
3. Hover over the active material. The outline shows the projected area. Scroll for size, Shift-scroll for rotation, click to place, or press Esc to cancel. Adjust **Depth / width** to reduce projection through thin surfaces.
4. A decal becomes a new editable image layer. A stencil creates a new transparent layer with a projected mask. Click **Paint** to brush through it. The mask hides out-of-shape pixels non-destructively, so disabling it can reveal paint outside the stencil.

Projection rasterizes onto UVs at placement time. Reposition by undoing and placing again. It uses the evaluated mesh and a front-facing depth slab. Nearby overlapping faces can also receive the projection. Apply the decal in the intended pose. Quad-view and nonuniform object scale can affect placement.

### What survives from Painter

**Original Painter Stack** lists the source rows. To edit the stack, switch to Object Mode, choose the rebuild size, then click **Rebuild Original Layers** for the active material. The result appears in a folder below any edits. Hide the folder to compare with the saved maps. The reference list and source images stay separate from the editable copies.

- Rebuilding reconstructs nested folders, visibility, many scalar and color fills, mask images, UV bitmap fills, selected projected images, polygon fills, brush marks and some 3D paths. It also approximates a subset of material values, mask generators and filters. The info icon flags approximations and omitted inputs. Unsupported layers may be hidden placeholders.
- **Match Saved Colors** on the rebuilt folder captures the current reconstruction and adds the difference from the saved base color. Use it immediately after rebuilding, before editing. The slider sets how much of that difference to keep. It can retain unwanted detail after hiding or recoloring a source layer. Lower the slider to inspect the raw reconstruction. The operation does not reconstruct any missing strokes or correct other channels.
- **Pack original layer images** during import keeps supported bitmap inputs, including some masks, brush images and stencils. Select a source row and use **New layer** for an independent copy or **Use as stamp** for projection. The source image size is capped at 4096 px or the import limit, whichever is smaller.
- **Copy solid values to new fill** reuses exposed constants. **Recover marks as new layer** replays supported strokes and clicks without their effects. Both can be used directly above the saved composite.
- Blender’s Text Editor contains a report named **SPP •** followed by the project name. A texture set with no saved maps starts with a fallback color. Rebuild it to see what recorded actions are available.

The importer doesn’t execute compiled Substance graphs. Smart materials, geometry masks, projection warping, brush-tip shapes, pressure, anchors, lighting effects and Painter’s channel blend rules can differ or be omitted. Large stacks, multi-tile projects and other file variants may fail or be incomplete. The original rig, animation and shape keys are absent from a new mesh.

### Export texture maps

In Object Mode, use **Export Texture Maps**, choose an existing directory and select a size. Each set gets a fresh subfolder. Select all eight maps, base color, the selected layer’s combined mask, packed occlusion/roughness/metallic (RGB), or metallic with smoothness in alpha. Turn on **All Painter materials on object** for a batch.

Blender’s Cycles CPU baker evaluates the layer mixer on a temporary UV plane. Base color and emission are sRGB PNGs. Scalar outputs and normals use raw values. Height is a 16-bit PNG with zero at mid-gray. Normal maps are OpenGL by default, with an option to flip green for DirectX. Normal and height export separately. The viewport’s height bump is not included in the normal PNG. All channels clip to the PNG range. Export covers a single UV tile without padding or scene lighting.

## Develop and test

Build the release ZIP with `python -B package.py`. The builder includes only the listed Python modules and credits. For background tests on Windows, set `BLENDER_BIN` to the Blender executable if you use a custom installation.

```powershell
.\test.ps1 -Script tests/projection_test.py
.\test.ps1 -Script tests/placement_test.py
.\test.ps1 -Script tests/stroke_test.py
.\test.ps1 -Script tests/mask_test.py
.\test.ps1 -Script tests/export_test.py
```

To exercise native import and save/reload, put copies of your own projects in the ignored `samples/` directory and run `.\test.ps1 -Script tests/sample_test.py`. Run `tests/stack_test.py`, `tests/bitmap_test.py` or `tests/compare_test.py` in the same way to inspect reconstruction, bitmap copies and color differences. The optional standalone check `python -B tests/inspect_samples.py --full` requires NumPy. No project files are distributed.

Independent project. See [credits and references](io_scene_spp/CREDITS.txt).
