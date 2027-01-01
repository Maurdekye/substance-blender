# Avatar painting in Blender

For the dedicated Painter workspace, see [workspace and shortcuts](workspace.md). These examples use the **3D Viewport → N → Painter** sidebar in Blender 5.1. Start in Object Mode, use Material Preview, and save to a new `.blend`. The add-on reads a trusted copy of the project locally. For installation and a feature reference see the [main guide](../README.md).

## Quick start in the Painter workspace

Choose **Painter** above the viewport, then **Open .spp** or **Paint selected mesh**. On an imported saved-map project, choose a texture set on the right and try one of these edits.

- **Fill a cuff** by Ctrl-dragging the material to the sleeve and pressing **4**. Choose **Island** and click its UV island. For a thinner stripe, use **Loop** and drag across one or two rows of quads. **X** switches between reveal and hide. **1** resumes painting.
- **Try an embroidered emblem** on a new paint layer. Choose **Brushes → Stitch**, then drag **Stencils → Heart** to the chest. Right-click the model and open **Stencil**. Adjust **Width**. Use **Brush** to set spacing and test a line at the top. Paint rows across the shape, then close the stencil with **×**. [See the brush controls](workspace.md#brush-stencil-or-decal).
- **Add contrast stitching** by creating a fill, setting its color and clicking **Masks → Topstitch**. Right-click the mask thumbnail to [save it for reuse](workspace.md#reuse-a-smart-mask).
- **Lay out a print** by choosing **Masks → Halftone** on a fill. Drag **Repeat** for density, then choose [UV → Transform](workspace.md#place-a-pattern). Drag a corner for size or the round handle for rotation. Use **Done** to leave the handles.
- **Weather a cuff** by clicking the mask thumbnail and choosing the sparkles beside **Effects**. Select **Noise** and **Multiply**. Add **Levels** and drag the gray handle. Add a transparent [paint step](workspace.md#edit-mask-effects) for touch-ups.
- **Paint a seam** by choosing **Brushes → Stitch**, then dragging on the model. Adjust Size and Spacing at the top.
- **Add a patch** by clicking an image under **Decals**, moving onto the sleeve, scrolling for size and clicking once. Use **Reposition as copy** to try another location.
- **Paint through a shape** by selecting a mask thumbnail, clicking **Reveal**, then choosing the shape under **Stencils**. Hold S and middle-drag to move it. For a single emblem, leave **Tile X** and **Tile Y** off. They repeat a design along a sleeve or across a fabric.
- **Refine an edge** with **F1**. Paint a mask on the model and watch the combined channel update in the 2D view. Switch from **Stack** to **Target** for just the mask. Click **Islands** to see internal edges and click **Wire** to hide them.
- **Reuse a mask** by dragging its thumbnail onto another layer or folder without a mask. Each copy can be painted separately.
- **Inspect original layers** by clicking **Saved maps** in the stack. Rebuild at 512 px for a quick comparison.

For the native controls in the walkthrough below, use the original Blender workspace or **Painter → Classic controls**.

## Choose the right starting point

| Goal | Start here |
| --- | --- |
| Keep the existing rig and shape keys | Select the avatar body, then import with **Active mesh • matching slots**. The UV layout must match the project. Only exact material names with cached maps are replaced. |
| Inspect the mesh inside the project | Import as **New mesh**. Use **Separate objects** for selectable parts divided by stored mesh name. |
| Keep the saved color while adding details | Leave rebuilt folders hidden. Create a new paint or fill layer over the saved maps. |
| Change an original layer or mask | Open **Original Painter Stack** and rebuild at 256 or 512 px for a quick check. Rebuild at the intended size before doing detailed work. |
| Start from a Blender mesh | Select an object with UVs and click **New Painter Material**. This assigns a fresh shader to the current slot. |

## Match an avatar with different slot names

1. Import the project as a new mesh. Keep it in the scene for the moment.
2. Select the rigged avatar and choose the destination slot in the Painter panel. Click **Assign Painter Set to Slot**. Choose the imported object and its source texture set.
3. Leave **Share edits with the source** off to keep your paint separate. Check UV placement around eyes, seams and clothing. Compare with **Show previous material** and return using **Show assigned set**. Changing the object’s slot does not replace the shared mesh.

## Recolor just one part

1. Select the object and choose its material slot. Add a **Fill layer**. Set the base color. Turn on Roughness or Metallic if the finish should change as well.
2. For a whole piece, set **Pick region** to **Connected part**. Click **Add mask** and click the piece. To stop at a UV seam, choose **UV island** instead. Use **Subtract** to remove a region.
3. For hand-drawn coverage, start with a **Black mask** on a fresh fill. Click **Paint mask**. White reveals the fill. Black hides it. When multiple mask images exist, select the one you intend to change and choose **Paint selected mask**.
4. Use **Preview mask only** to inspect coverage and turn it off to check the material. **Exit painting** restores the prior face selection and any temporary stencil.
5. Add a second fill, such as a different finish. In **Mask Layers & Filters**, choose **Link another mask** and select the first fill. Paint on the source to update both layers. **Make independent** freezes the link if the second finish needs its own shape.

## Recolor a saved detail when its original layer is unavailable

Choose **Pick region → Image color**. Set **Sample** to **Saved Base Color** and **Limit** to **UV island**. Click **Pick to recolor**, then click the marking on your avatar. Adjust the new layer’s color. Use Normal blending if the original is nearly black. Choose **Preview mask only** and paint its mask to refine a boundary. If you need broader coverage, increase Tolerance and use Replace on the layer.

To select colors from the edited result instead, first use **Bake Editable Snapshot**. The snapshot has a new saved Base Color and seven other packed channels. **Show previous material** returns to the original editable stack.

## Paint a raised seam

1. Click **New material brush layer**. Choose the seam color on the layer and set roughness a little higher than the surrounding material. Enable Height with a small positive value. A negative value cuts into the surface.
2. Choose a Draw brush and paint white where the seam should go. Use black to trim the stroke. The same edges now control color, finish and relief. Change the layer’s color after drawing to compare threads.
3. Use **View → Stroke coverage** to inspect the marks, then **View → Height** to check the combined height. Switch back to **Material** for normal shading. **Exit painting** restores the previous color settings.
4. To limit the seam to one part, add a mask with **Pick region**. The stroke image stays independently paintable. For an existing fabric fill, **Reveal with strokes** provides the same control.

## Wear down only the raised parts

1. Pick Height above the stack and select the seam layer. Click the mask icon beside Height. Switch **View** to **Stroke coverage** to see its separate footprint.
2. Brush black across the sections to flatten. The seam color and roughness remain. Switch **View** back to **Material** to inspect the result. For corrections, click **Height strokes** and brush white.
3. If the folder contains **Baked lighting**, switch it off briefly. Highlights already present in Base Color may otherwise obscure the change in relief.

## Add a name or number

1. Click **Decals → Text** and type a name or number. For two lines, type `SKY\n07`. Choose a color and a resolution.
2. Leave **Start placing now** on. Position the lettering over the chest or sleeve and confirm. The result is a separate decal layer.
3. To make another number in the same style, right-click the text image on the shelf. The old version stays available. To brush the letters through a mask, create the lettering as a **Stencil**.

For fur, eye makeup, freckles and other fine details, search **Brushes** for `avatar`. Try a stroke on the test pad first. Open the [brush guide](brushes.md) for pressure settings and imported presets.

## Put a badge on a sleeve

1. On the **Decals** shelf, choose **Import** for a transparent PNG or use a built-in patch. Drag the card onto the sleeve. Check the texture set name in the preview. Scroll to set size and Shift-scroll to rotate, then release to project. For a flat placement, press F1 and drop the card over the sleeve’s UV island instead.
2. Use **First surface** to keep the badge on the visible side. If it reaches a nearby surface outside the sleeve, reduce **Depth / width** before projecting. Check the back of the sleeve and any overlapping UV islands.
3. For a quick adjustment, choose **Reposition as copy** below the layer list. To edit a 3D box, choose **Edit placement** in the classic controls. Move the box with G, rotate with R and scale with S. Use **Apply as copy** to preserve the previous image on a hidden layer. Check the original and revised layers before deleting either.
4. To paint your own color into the badge shape instead, project an **Alpha** stencil. Click **Paint** and then **Clip strokes to selected mask**. This limits actual brush writes to a snapshot of the mask. Click the clip control again after editing the mask.

## Brush through a movable stencil

In the [Painter workspace](workspace.md#brush-stencil-or-decal), drag a stencil to the model. The following steps use Blender’s standard keymap in the sidebar.

Start **Paint strokes** or **Paint mask** and select a Draw brush. In **Brush Tips**, load an image. Under **Stencil fixed to the screen**, choose **Alpha** for transparency or **Brightness** for a black and white design. Use Alt and the right mouse button to drag it over the model. Add Shift to resize or Ctrl to turn it. These are the default key bindings. If the stencil moves out of view, click **Center and fit**. Paint, then choose **Restore prior brush**.

## Add a fabric texture

To try a built-in weave, choose **Assets → Materials → Fill** and click **Denim**. Set the color and adjust Tiles U and V for the size of your UV islands. Add a black mask and reveal just the pocket using **Polygon** or **UV island**. To change the fabric, choose **Replace** and click **Canvas**. The mask stays on the pocket. Choose **Brush** to paint fabric on a separate layer.

To use your own fabric, load the image in **Decals & Stencils** and choose **Image fill layer**. Select Base Color for a print or select Roughness for surface variation. Increase Tiles U and V to repeat a fine weave. Try Triplanar on complex folds with visible UV seams. This uses the mesh before modifiers and bakes to the existing UVs. **Edit mapping as copy** lets you revise the scale and orientation. Your original brush edits stay in the hidden layer.

## Rework imported details

1. Reimport using the current add-on and keep original layer images enabled. In **Original Painter Stack**, click **Rebuild Original Layers**. The new folder starts below your own edits.
2. Hide and show the rebuilt folder to check what differs. For a closer starting point, use **Match saved channels** immediately after rebuilding. Lower the **Saved detail** slider for any channel where the old markings remain visible after editing.
3. Select a masked child layer or folder. In **Mask Layers & Filters**, choose **Unpack Original Mask** for a compact list or separate the recorded paint actions when needed. The list applies from top to bottom. The tighter split can be slow and can exceed viewport shader limits.
4. Toggle a step to find what it contributes. Use **Edit settings as copy** on a pattern or filter. Use **Add live Levels** to change contrast without flattening earlier inputs. Turn on **Before unpacking** to compare the previous base.
5. To reuse a recorded brush, start Texture Paint with a Draw brush. Select a recorded source row under **Original Painter Stack**, then choose an available tip under **Brush Tips**. Your new brush is stored locally in the scene. Select it again from **Brushes in this file**.

## Recolor a recorded marking

Select the rebuilt paint row and choose **Separate Recorded Paint** in Object Mode. Start at 256 px. Open the new Actions folder and toggle individual paint rows to find the marking. Click the layer color to change it or use **Paint strokes** to adjust the edges. Eraser folders mask the earlier rows inside them. Untick the eraser’s mask to bring those marks back. The previous paint layer remains hidden just below the new folder.

## Save and export

Use **File → Save As** for the editable project. Reopen it with the add-on enabled for layer controls. Use **Export Texture Maps → Avatar textures** for base color with opacity, metallic with smoothness, normal, ambient occlusion and emission. Select **All Painter materials on object** for multiple slots. Try 8 px of padding to reduce color bleed at UV seams. Check normal orientation in the destination shader.

The editor works on a single UV tile. An import without cached maps may start as a solid color. In that case, inspect the original stack and try rebuilding. Some effects, geometry and brush marks may not be recoverable. Keep the original `.spp` as the source of record.

## Hand off an avatar

Keep the rigged master in a `.blend`. To share the paint work on an imported project, choose **Export ▾ → Painter project (.spp)** and save a new copy. This keeps the original project mesh. Blender rig and geometry edits stay in Blender. The project writer is experimental. Verify in the receiving application before relying on the file. See [Save a new Painter project](project-copy.md).
