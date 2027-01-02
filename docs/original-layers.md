# Edit an original layer

Open a Painter project and look below the live layers in **Layers**. **Original** lists what the project contains, including collapsed folders. You can expand folders and compare names, colors, paint and mask icons before choosing a layer. Each texture set opens separately.

## Try a mask edit

1. Pick the texture set. Click a folder arrow in **Original** to find a masked layer. You can keep painting above the saved result without opening anything.
2. Click the small mask thumbnail next to the layer. On the first click, the add-on rebuilds that texture set and selects the mask. This can take time on a large stack. Subsequent clicks use the editable layers already in memory.
3. Paint in white to reveal, black to hide or gray for partial coverage. **Alt-click** a mask to inspect it. **Shift-click** the mask to toggle it. Click the layer thumbnail to return to its content.
4. Save your editable **.blend**. To make a new **.spp**, keep the source file available and choose **Editable layers** in the project export dialog. Keep the original and use a new filename.

You can also click an eye to change visibility or click a name to select the layer. A paintable thumbnail selects its canvas. Fill layers expose their material properties. Select the original folder’s resolution control before the first edit to choose a different working size. Large stacks may open at a smaller size to limit memory use. The reconstruction limit is 500 rows per stack.

## Recover an earlier mask

Open the newly exported project, select the same mask and choose **Unpack Original Mask**. Turn off the last visible image step, just above the hidden backup in processing order. The earlier mask shows through. Turn it back on to restore the edit. **Before unpacking** holds a separate backup of the whole mask as it looked when you opened this copy.

**Editable layers** writes the current coverage of an edited original mask as one full bitmap fill named **Blender mask**. It keeps the original stack identifier, initial value and earlier actions below that fill. Earlier operations stay covered everywhere until you hide the new fill. Reopening the copy, painting again and exporting adds another fill. Repeatedly exporting from the same .blend starts from the same source.

An unchanged mask needs no extra image. Removing a mask removes the mask stack on export. A newly added mask has no earlier stack to preserve. Use the .blend to edit the individual strokes, generators and filters you added in Blender. A reconstructed earlier mask can still differ from Painter, especially with procedural inputs.

## Paint groups

Reimport the .spp to read group settings that older imports skipped. Select a mask and use **Unpack mask** to reveal the paint effects. A group with its own opacity or blend stays together so overlapping strokes only receive that blend once. When you separate ordinary strokes, erasers carry an image of the underlying mask at that point. You can disable each step, or enable **Before unpacking** to restore the previous base.

Adobe [describes how blends combine colors](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/blending-modes). The numeric codes inside .spp files remain inferred. We applied the same Multiply interpretation to saved group code 29 as to projected mask inputs with that code. This kept a white island selection from replacing the thin bands below it.

Across 17 projects and 122 saved channels at 256 px, the mean absolute error before **Match** went from 0.03058 to 0.02898, averaging channels equally over occupied UVs. The largest improvement was one metallic map, from 0.16295 to 0.03565. Three Base Color maps and one height map changed slightly for the worse, by at most 0.0004 on these measurements. The initial matched result stayed within a mean error of 0.000024 per channel. The comparison uses saved maps inside the files. A fresh render inside Painter may differ.

## What Match does

**Match** starts on when the project includes saved channel images. It takes a snapshot of the reconstructed folder and adds the difference between that snapshot and the saved result to the live preview. The first view stays close to the original while your edits change the reconstructed layers underneath.

Hide the whole folder to compare against the original saved images. You can switch off **Match** before the first click for a quicker reconstruction. A project without saved maps has no correction. If the reference images alone would exceed 512 MiB, the stack opens without the automatic correction. Select the reconstructed folder to match just the current channel, or undo and open at a smaller working size.

With **Editable layers**, the automatic match belongs to the preview. The exporter preserves the original sources and writes supported changes into their layers. Changing the correction itself, including a custom strength, can require **Combined appearance**. That option bakes the visible result and keeps the original layers underneath. Unsupported effects, shared UV tiles, brushes and procedural materials can still differ from Painter. Check the export dialog for limitations of the current selection.

## Follow edits

When you open a source layer with **Match** enabled, the new folder shows **Auto**. Paint an edge into a mask. The unchanged area keeps the saved detail. Where the edit clearly reveals another layer, the correction fades so that the old surface is less likely to show through. A soft transition protects subtle edits. Blender makes that choice separately for each pixel and channel.

- **Click Auto** to see the raw reconstruction. Click again to bring the detail back.
- **Shift-click Auto** to switch to a fixed **Match** that keeps applying the same difference everywhere. Shift-click **Match** on the rebuilt folder to return to **Auto**.
- In the layer properties, toggle **Follow edits** or reduce an individual channel under **Saved detail**. Older scenes and manually matched folders start with fixed corrections.

An effect the add-on could not reconstruct can leave a trace if hiding it makes little or no change to the raw pixels. Turn saved detail off for that channel if this happens. Check procedural surfaces, fine edges and areas where reprojected UVs overlap.

## Open faster

**Shift-click Match** before choosing an original layer to switch the button to **Fast**. Shift-click it again for precise matching. A regular click turns matching off or restores the standard setting. The choice applies to the next unopened set in the workspace. A folder that already has a baseline keeps it.

Fast uses the 2D canvas renderer to calculate the initial reference on your GPU. Subtle details can differ from the CPU result, especially near high-contrast edges and on tiled materials. Use standard **Match** when comparing pixels or preparing final textures. If the graphics context cannot support the requested snapshot, Blender falls back to the standard CPU path. The default remains precise. Both paths leave the editable layers in Blender and save the frozen reference in the .blend.

In a private Blender window on Windows, 122 reference maps across 17 projects were measured at 256 px. The snapshot phase alone took 1.01 s on the GPU against 10.61 s on the CPU in Blender 5.3.1, and 0.97 s against 9.59 s in Blender 5.1.2. Those are totals for this test set on a busy machine. They exclude decoding, replaying strokes, storing reference images and updating materials. The largest mean absolute difference on occupied UVs was 0.00139. The largest individual difference was 0.02063, measured in the unlit channel before correction.

## Verification

The [sample test](../tests/source_open_import_test.py) opens an original layer or mask in each stack. It compares the starting result against the saved channels over occupied UVs, checks a byte-identical untouched export and edits one original layer’s visibility in each project. It checks all layer IDs, nesting and visibility in the resulting project. The [self-contained test](../tests/source_open_test.py) saves a .blend, reopens it, edits the original mask, exports another .spp and reimports the pixels.

These checks run in Blender. They cannot establish how Painter will recalculate the result. See [project copy and reference tests](project-copy.md).
