# Smart masks

A smart mask is a reusable stack of effects that controls where a layer or folder shows. A mask has its own grayscale canvas. Use **Reveal** for white and **Hide** for black.

## Fade a denim jacket

1. Select the jacket’s texture set. Add a **Fill** with the bucket beside **Layers**. Pick a lighter denim color and set layer opacity near 40%.
2. Open **Masks** at the bottom. Search for **Stonewash**. Click the card to apply it to the selected layer.
3. Click **Upper panels** to change the fade. Select **Dye wear** to paint on the pattern or change its scale, width and seed. Click **Levels** to tighten or soften the transition.
4. To protect a badge, add a paint step above the other effects and use **Hide**. Keeping corrections on a separate step makes it easier to regenerate the pattern later.
5. Save your work as a `.blend`. Right-click the mask thumbnail and choose **Create smart mask** to reuse the stack on a different garment.

**Drag** a card to a specific layer, folder, texture set, the model or the UV view. **Ctrl-click** a card or hold **Ctrl** before dropping it to replace the existing mask. A normal drop combines the effects with the mask below. **Esc** cancels a drag and **Ctrl+Z** undoes an application.

## Bring in a library

Choose **Masks → Import** or **File → Import → Smart Masks**. Select one or more `.spmsk` or `.sbmask` files. You can also drop files into the Painter workspace, a 3D view or an image editor.

- **Painter** shows translated `.spmsk` files. Exact duplicates of the same preset record share one card. Renaming a card leaves that identity intact.
- **Saved** shows masks you created and portable `.sbmask` imports.
- **Built-in** includes 32 original presets. These are available without any external files.
- **All** combines the groups. The magnifying glass searches titles and effect descriptions. Try `grunge` or `occlusion` for translated masks. Clear the filter with **×**.

Right-click an imported card for its translation notes. You can also apply or replace a mask, rename the card, remove it from the shelf or export a portable `.sbmask`. Removing a card leaves previously applied copies on their layers. Saved masks can contain artwork and hidden steps. Check them before sharing.

## What drives a mask

| Input | How the add-on uses it |
| --- | --- |
| Curvature | Raised edges, recessed areas or both. Radius expands the effect around the edge. |
| Ambient occlusion and thickness | Grayscale estimates of exposed or sheltered areas and surface thickness. |
| Object normals and position | Directional lighting and fades in the project’s Y-up coordinates. |
| Grunge and fine detail | Seeded UV textures for mottling, wear, scratches, spots, drips and fibers. |
| Levels | Editable black and white points, midtones and output range. |

**Wrap a pattern around a seam.** Select a texture step such as **Dye wear**. In **Shape**, click **Triplanar**. The **3D** page replaces the UV page. Set the repeat, angle and sharpness to control how three projections meet on the object. Click **Triplanar** again to go back to the UV layout. The add-on keeps changed pixels as a hidden backup when it regenerates an edited step.

**Maps** lets you load or bake mesh maps before applying a preset. The latest assigned map of the required type takes priority for a new mask. If the map is missing, the add-on estimates direction and curvature from the current mesh. Automatic occlusion and thickness use a small ray bake up to 160 px. Bake higher-resolution inputs first for finer detail.

The shelf uses a rounded sample with a recessed seam. The mask on your mesh follows its own surfaces and UVs. A flat surface can have little curvature, and overlapping UV islands share pixels. Regenerate an effect or reapply the card after changing the mesh or assigning a different map.

## Compatibility

The importer reads numeric controls from supported local files. It translates common Mask Editor, Mask Builder, curvature, occlusion, edge wear, dirt, rust and texture controls into Blender effects. The add-on does not run Substance graphs. Noise, blending, edge response, filter strength and projection are estimates. Some placement controls use approximate triplanar projection. Other complex projections fall back to UV patterns. Some filters and mesh-specific strokes are skipped. An unsupported file is reported without discarding the rest of the batch.

During `.spp` reconstruction, some generators use embedded inputs from that particular action. Choose **Unpack mask** to edit supported steps and keep a hidden backup. A generator combined with an earlier mask or applied at reduced opacity can remain one image step so its blend stays intact.

Use a `.blend` for the full stack. **Export .sbmask** stores a transferable Blender preset. An [experimental .spp copy](project-copy.md) stores a changed mask as combined pixels. Opening the copy in Painter and matching its native rendering are still unverified.
