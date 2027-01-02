# Painter workspace

Choose **Painter** in Blender’s top bar or import a trusted project with **File → Import → Substance Painter Project (.spp)**. With **Open Painter workspace** enabled, Blender keeps your previous workspace and creates a separate layout. The top of the right dock has a **Painter** menu, a folder button, a save button and **Export**.

## First edit

1. Start with **Saved maps** for the appearance recorded in the project. **Show only the imported model** isolates new objects in this viewport. **Start painting** adds a transparent paint layer on a usable UV mesh. Leave both on for a quick start.
2. Click a texture set in the upper right. While painting, switching to another blank, editable set prepares a transparent layer there too. The eye beside a set hides its faces in the viewport. Alt-click the eye to isolate the set. **Show all** restores the sets. These visibility controls leave the render geometry intact.
3. Click **Materials**, choose **Fill**, then drag a sphere onto the mesh. For a simple color, use the paint bucket beside **Layers** instead and set **Base color** below the stack.
4. Click the mask icon beside **Layers** to add a black mask. The fill disappears. **Reveal** paints it back and **Hide** conceals it. Press **X** to switch. Use the **Stencils** shelf for shapes.
5. Save as a new `.blend` with the save icon. The add-on packs edited images. The check mark on the canvas leaves Texture Paint. Keep a separate copy of your source project. Use **Export** for texture maps.

**To edit an original layer**, [expand **Original**](original-layers.md) and click the layer, mask or eye. **Match** starts on when saved images are present. **Shift-click Match** for a quicker GPU snapshot or Shift-click again to return to precise matching. The first selection rebuilds that set. **Auto** on the new folder keeps saved detail on unchanged pixels. Click it for the raw reconstruction or Shift-click it for a fixed **Match**. You can also click **Saved maps** or **Source**, choose a resolution and select **Rebuild Original Layers**. This creates an approximate editable folder beneath your edits. Hide it to compare with the saved maps. During import, **Rebuild active set** and **Rebuild this object** can do this automatically for one or more texture sets.

For larger projects, try a 512 px rebuild first. The import dialog offers 256, 512 and 1024 px for reconstruction. The map cap is separate. If the combined stack is too large, the importer keeps saved maps and you can rebuild one set at a time. A set marked **Fix UVs** needs usable UVs for painting. See [Prepare missing UVs](#prepare-missing-uvs).

## Save or export

Click **Save** for the working scene and its packed paint images in a `.blend`. **Ctrl-click Save** for a new .spp. On an imported material this saves a [project copy](project-copy.md). On a new stack this [captures your Blender model](new-project.md). Review the summary in the file browser. Press **Esc** to return to the same canvas. **Export** or **Ctrl Shift E** opens [texture export](output-templates.md). Preview filenames, choose an output template and check for missing inputs. You can do this without leaving Texture Paint. For shape changes, choose **Model → Current shape** in the [project copy dialog](model-edits.md). For a different topology choose **Export ▾ → New project from model (.spp)** to start a fresh document. Painter application compatibility remains unverified.

## Find the right control

| Area | What it changes |
| --- | --- |
| Top of the canvas | Brush color, size, flow and spacing when painting. Switch shading, frame the model and choose 3D, Split or 2D. Compact views show fewer settings. |
| Tool strip on the left | Paint, eraser, projection, polygon fill, smudge, clone, blur, bucket fill, color picker, quick mask and stencil shelf |
| Above the stack | Add a layer or mask, duplicate, delete or open the layer menu. Choose the editing channel, blend mode and opacity. |
| Below the stack | Controls follow the current layer or mask. Click **More** for detailed settings. Use the arrows to move a layer. |
| Bottom of the dock | **Source** for the recorded project, **Maps** for texture sets and baking, **View** for display and shortcuts |
| Shelf under the canvas | Materials, brushes, masks, stencils and decals. Scroll the wheel over a list or shelf to browse. |

Hover over an icon to see what it does. Drag a value bar to adjust it. Right-click a layer or mask for its menu. Double-click a layer name to rename it. Open **Painter → Classic controls** for the earlier layout with Blender panels.

## Paint in 3D and 2D

Use **F1** or **Split** to see the model and the flat UV layout together. Paint in either view. The active image stays the same as you switch between views.

- **Stack** shows one unlit channel with the visible layers and masks combined. With **Material** selected, the model stays lit and the 2D view follows the editing channel above Layers. Click the channel at the bottom left of the split canvas or press **C** to inspect other channels. Height is centered on gray. Alt-clicking a mask shows its combined coverage.
- **Target** shows Blender’s current paint image. This is useful for repairing a mask, checking transparent strokes or inspecting a paint step. The latest brush marks also appear in the selected layer or mask thumbnail. A uniform fill may have no image of its own. Choose **Stack** to see it.
- **Islands** outlines the active texture set and dims unused UV space in **Stack**. This affects only the preview. Click it to show **Wire**, click again to hide edges, then click **UVs off** to bring back the outlines. Use **F** to fit the model and canvas. The Painter menu offers overlay and wire opacity settings.

A pinned image and quick mask editing use the native target view. Pinning stops automatic image changes. Large stacks, unsupported images or an unavailable graphics shader may also fall back to the native image. The combined preview covers the main UV tile. Its resolution follows the visible area up to 2048 px per axis and may drop for deep stacks. It does not resample the stored images or change the export size. Use **New Painter workspace** if you customized the editors and want the original layout back.

## Paint a material

Right-click while painting and choose **Material**. Click a channel switch, drag its value and paint. **Shift-click** the switch for a single channel. **Pin** keeps a combination available when switching texture sets. [Material brush guide](material-brush.md)

## Pick a material

Press **P** and point at the mesh or UV view. Check the swatches, click any channels you want to include, then click the surface. Use **Shift P** for all channels. A mask picks gray. [See which canvas receives the stroke](material-picker.md).

## Recolor matching fills

Select a fill above another solid color. Click the chain next to **Base color** and choose the source. Click a swatch in **Shared** to change all linked fills, or right-click a swatch to link the selected fill. Shift-click selects the source. To give just one fill a new color, right-click the linked name under **Fill** to detach it. [See the shared color guide](shared-colors.md).

## Switch UV tiles

For a multi-tile project, choose **New mesh** on import and enable [Separate UV tiles](uv-tiles.md). The numbered buttons in Texture sets switch between canvases for that material. Click the arrow beside Texture sets to collapse the list and keep its tile buttons. On a larger grid, click a number near the end of the row to reveal adjacent tiles. Ctrl+Alt+right-click the model to select a tile by its faces.

## Mask a trim color

Ctrl-click the **mask** button beside Layers. Click the trim on the model or in the UV view. To include several colors, Shift-click each and press Enter. The previous channel returns with the new [Color selection](color-selection.md) effect selected. Scrub **Tolerance** to include near matches or click a swatch to drop it.

## Restrict a layer to mesh parts

Click the cube at the right of a layer or folder. Click a part on the model, on its UVs or in the list. Shift-click selects one part. Ctrl-click excludes one. Choose **Done** to return to the brush. During Texture Paint use **Hide excluded parts** in the view header to reach surfaces underneath. The [geometry mask guide](geometry-masks.md) covers copy, paste, bypass and folder inheritance.

## Fill faces, islands or loops

Select the thumbnail you want to change and press **4** or click the fourth tool on the left. Move over the model or the 2D tile. Mint marks the region to fill, orange marks a hide or erase. In **Split**, both views highlight the same faces. Click for one fill, or drag and release. You can keep filling. **Ctrl+Z** undoes one gesture. **Esc** cancels an unfinished drag or leaves the tool when idle. **1** goes back to the brush.

**Try a stripe.** Choose a fabric in **Materials → Fill**. With that new uniform layer selected, use **4 → Loop**. Point near a quad edge until the preview wraps around a sleeve. Drag across adjacent rows to widen the band. The first fill creates a black mask and reveals the fabric on the selected band. Click **Hide** or press **X** to remove a row. Click the edges button to see the fabric without the grid.

| Selection | Gesture |
| --- | --- |
| Box | Click or drag. Choose **Triangle**, **Polygon**, **Mesh** or **Island**. Use **More** for a recorded part, the whole active set on this object, or an individual Blender face. |
| Loop | The nearest edge controls direction. Click a quad for a complete row. Drag across several rows for a band. Hold Alt during the drag to extend both ways. |
| Patch | Drag between two quads. Hold Shift to stay in the first row. Hold Alt during the drag to expand around the starting quad. |

- **Touch** includes any face under the box. Click it for **Center**, which requires a face center inside the box. **Visible** tests the front surface in 3D. Click it for **Through**. A single 3D click always starts at the surface. Mesh, island and part picks expand from the hit faces and can wrap behind the model.
- **Mesh** follows shared spatial edges. **Island** also requires matching UVs. **Polygon** uses the stored source boundary if available. Loops and patches need quads and stop at unsupported junctions. **L** includes matching face centers across the mesh's local X axis in this texture set. Asymmetrical topology and differently split triangles may have no counterpart.
- Press **A** during a drag to keep the highlighted area and start another selection at the pointer. Contiguous or overlapping selections made in one drag receive one application of opacity. **Shift+A** temporarily switches to Loop. In Box, hold Shift to reverse just this gesture.
- On a mask or coverage image, use **Reveal**, **Hide** or the grayscale slider. **X** reverses the value. For an instant cutout, begin with **Hide** on a uniform layer without a mask. This creates a white mask and hides the selected region.
- On a color paint layer, choose a swatch at the top. **X** switches between paint and erase. On an opaque channel map, X selects the secondary color. For several channels at once, select the shared strokes of a material layer. Frozen paint limits and quick masks also constrain fills.
- Right-click the canvas or choose **More** for blend, opacity, edge smoothing, symmetry and the one-shot mask picker. A fill changes the selected image in the first UV tile, up to 4096 pixels per side. Overlapping UVs share paint. Test the result on a copy if the material uses adjusted, linked or inverted masks.

## Prepare missing UVs

On new imported meshes, the add-on checks sets with no UV area for usable coordinates on another stored UV map. If found, it creates **Painter UV** for painting and rendering. This copies the first map everywhere except those sets. The original maps stay available. Check the import report and compare the layout to the artwork. A usable alternate can still be a layout the artist intended for another purpose.

If a set still shows **Fix UVs**, click it. You can also choose **Prepare paint UVs** on a mesh without a UV map. The dialog offers a saved layout if available. Otherwise, **Generate UVs** runs Blender's Smart UV Project on a temporary copy of that set. This produces a fresh layout for new paint. It cannot restore missing original coordinates or align existing artwork automatically. The other sets keep their active coordinates. Shared mesh data gets a separate copy for the active object. **Ctrl+Z** reverses the operation.

## Search all shelf cards

Press **Ctrl F** or click the magnifier at the far left of the shelf. Type a word, click a tab to narrow the results and drag a card as usual. **Tab** changes the asset type. **Up** and **Down** move the selection. **Enter** uses it, **Shift Enter** keeps the list open without applying, and **Esc** cancels typing. Click the × at the right to return to your ordinary shelf. The bookmark saves this search in the .blend. The [search guide](asset-search.md) covers favorites, filters and keyboard examples.

## Pin a favorite

Hover over the card and click its star, or right-click and choose **Add to favorites**. Click the gold star again to unpin. For example, pin a twin stitch brush, a thread material and a sleeve patch. Each stays at the front of its own tab and in matching search results.

| Shelf control | What it shows |
| --- | --- |
| Star at far left | Only favorite cards matching your current tab and filters |
| Clock beside the star | Your 24 most recent distinct shelf picks and drops for that tab, most recent first |
| Highlighted star or clock | Click again to return to the ordinary list |

On narrow shelves, right-click the top left star for recent cards. If a favorite is missing, clear the search and check the source filter. Image stencils and decals have separate stars even when they use the same image. Saved materials, images and brushes keep their stars if renamed. Save the .blend to keep your favorites. Recent picks reset on reopening.

Right-click a material to paint it or add it as a fill. **Shift-right-click** still paints it directly. Right-click a text or vector card for its editing options, or **Shift-right-click** to open the editor directly. The mask menu keeps its existing import, export and layer commands where applicable.

The star and search order follow Adobe's [favorite resource controls](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/release-notes/old-versions/version-8-2). Favorites here belong to your Blender file. There is no link to a Painter installation or external library.

## Drag an asset from the shelf

**Ctrl-drag a material** to create a new masked fill and start painting its black mask. This works even in Replace mode or over another layer. The existing layer stays intact. Ctrl-click does the same on the active set.

A short click uses the active texture set. Dragging shows a thumbnail, destination and action. Check the highlighted row before releasing. Escape or right-click cancels. Use Ctrl + Z to undo a completed drop.

| Destination | What happens |
| --- | --- |
| Model | The visible mesh determines the texture set. A material follows **Fill**, **Brush** or **Replace**. A decal projects onto the surface. A stencil centers at the pointer. |
| UV tile | The active set receives the asset. Decals are flat and can cross island borders. |
| Texture set row | A material, mask, brush or stencil switches to that set. Decals need a point on the model or UVs. |
| Fill or material brush layer | A dropped material changes that row’s surface and retains its mask and coverage. A layer with a paint image cannot be replaced this way. |
| Paint or mask thumbnail | A [smart mask](#reuse-a-smart-mask) merges with the layer mask. A brush or stencil starts painting that target. A uniform fill gets a separate paint layer. |

The 3D picker uses viewport-visible meshes. Isolating a garment keeps hidden meshes out of the way. A visible ordinary mesh in front can block the drop. Hide it, use **Isolate**, or choose the texture set row.

## Try a material

Choose **Materials → Smart**. Click **Faded indigo** for denim with separate thread, seam wear and dye. Drag it onto a layer to insert the folder above that layer. Hold **Ctrl** to start with a black mask and brush the material onto part of the garment. Click **Smart** again for all materials. The [smart materials guide](smart-materials.md) explains `.spsm` import and limitations.

On the bottom shelf, click **Materials** and choose **Fill** to cover the set, **Brush** to paint the material, or **Replace** to keep the selected fill’s mask. Click the material card. Adjust the layer below the stack or click **More**. Experiment with the tile count and angle before painting individual channels. A channel that you bake for painting keeps its own image. Later changes to the pattern affect the other generated channels.

## Use a vector badge

Choose **Import** on the decal or stencil shelf and open an SVG or PDF-compatible AI. Apply as a fill to keep an editable layer, or choose **Decal** to place it on the model. Right-click a card for [artboard, crop and scope](vector-art.md). Apply a revised fill as a copy to preserve existing paint.

## Brush, stencil or decal

Click **All brushes** or right-click the **Brushes** tab to search by name or source. Click the × beside the filter to return to the full shelf. **Import** accepts one or more local `.sppr` files. **Text** creates lettering without leaving Blender. See [brushes and lettering](brushes.md) for the full workflow and compatibility details.

Select **Particle brushes** on the left or choose **Particles** in the brush filter. Hold on the model or UV view to preview a mark. Release to apply, press **Esc** during a stroke to cancel or right-click to open motion and ink settings. See the [particle guide](particles.md). Supported `.sppr` fill tools appear under **Materials → Imported**.

Choose a paint layer or a mask, then pick a tip on **Brushes**. Right-click the canvas or choose **Settings** on the shelf to open the inspector. Drag its title to move it. Right-click again, click the close button or press Esc to put it away. In Split you can open it over either view.

- **Try a stroke.** Draw in the test area above the tabs. The test stays off your model. Right-click the pad to restore the sample curve. The sketch approximates spacing, angle, hardness and pressure at a reduced size. Check the actual result on the model.
- **Brush** sets size, flow, spacing, hardness and tip angle. Drag a value, hold Shift for precision, or click to type. Esc cancels a drag. Pen icons control pressure. With **Follow path** active the tip turns as you draw.
- **Stroke** sets position and angle jitter, buildup and the stabilizer. Increase the radius and smoothing to steady a long line. Reduce them for tight corners.
- **Save brush** stores a copy of the tip and stroke settings in this file. It appears on **Brushes**. Save your `.blend` to keep it. Color and the screen stencil remain separate.
- **Stencil** sets the size, rotation and guide opacity of a shape that stays put as the model moves. Drag a stencil onto the canvas. **Fit** centers it in that view.
- **Position** opens handles on the canvas. Drag the center to move, a corner to resize or the circle to rotate. Use the wheel to zoom, the arrows to nudge, Shift with arrows to move ten pixels and Home to reset. Enter or **Done** keeps the placement. Esc restores the previous one, including repeat settings.
- **Hold S** to adjust while painting. Drag with the left mouse button to rotate, middle to move or right to zoom. Shift snaps a turn to 90° steps. Ctrl slows a drag. Release S to keep the change.
- **Tile X** and **Tile Y** start off, so the stencil appears once. Select one for a strip or both for a repeating pattern. The outline frames the center copy. The repeats turn with that copy. These are guides until you paint.
- **Keep stencil** lets you switch brush tips while the stencil stays in place. Press **2** to erase through it, then **1** to draw. Hold **N** to bypass it temporarily. The eye by the stencil name mutes or restores the mask. The eye by **Overlay** hides only the guide. Click **×** beside the name to return to freehand paint.

The inspector works with Draw brushes and their paired local erasers. Other tools and very small views use Blender’s brush controls. A brush tip controls each dab. The stencil limits the full stroke. A decal gets its own layer.

For a separate image layer, drag from **Decals** to the model or UVs. While holding the card, scroll to resize, Shift-scroll to turn or Ctrl-scroll to adjust 3D depth. Release to place. With a trackpad or tablet you can also click a card, adjust it and click again to place. A card click uses the model in Split and the tile in 2D. Right-click or press Esc to cancel.

In Split, a flat decal on the UVs appears on the model during placement. Dragging in 3D can also show the projected shape in **Stack** for the active set. These are unlit guides. The final 3D projection can hide pixels behind other faces on that mesh. For the 3D click tool an outline shows the projection area if the GPU preview is unavailable.

**Reposition as copy** uses the original artwork. Move a projected decal on the model or a flat decal inside the UV view. Committing the copy hides the old layer. Paint applied directly to the old decal stays on that backup. Check its mask against the new position.

To use your own artwork, click **Import** on the Stencils or Decals shelf, then choose its card. Supported imported project images appear alongside the built-in artwork.

## Work with the stack

- Click a layer or mask thumbnail to target it. An editable image enters Texture Paint. A fill with uniform values opens its properties. Changing targets also changes which image receives the brush.
- **Alt-click a mask** to isolate its coverage. Repeat to return. **Shift-click a mask** to disable it temporarily. **Alt-click an eye** to solo that layer or folder.
- **Drag a layer name or its content thumbnail**. The line shows where the layer will land. Hover over the center of a folder to drop inside. A folder carries its children. Pause near the top or bottom of the list to scroll. Esc cancels. The original reconstruction folder stays at the base.
- **Drag a mask thumbnail** onto a layer or folder with no mask to copy the mask and its effects. The destination becomes active. External mask references become snapshots, and the add-on clipboard stays unchanged. To replace an existing mask use **Paste into mask**.
- **Ctrl-click layer thumbnails** to mark siblings. **Shift-click** to include a range. Group or duplicate the marked layers together. New layers go above the selection, or inside a selected open folder. The Classic layout also offers a name filter.
- Open the layer or mask menu to copy. **Paste layers** inserts independent copies. **Paste layer content** replaces paint and channel values while keeping the destination mask. **Paste into mask** replaces its base and effects. Check UV alignment when pasting between texture sets.
- Copies include image pixels and internal mask links. Links to masks outside the copied branch use a snapshot. The add-on keeps its own clipboard, limited to 512 MiB per copy and cleared on file load.
- Choose **Material strokes** to paint several enabled channels with a shared stroke image. Use the mask thumbnail to further limit those strokes. See [painting a raised seam](avatars.md#paint-a-raised-seam).

## Reuse a smart mask

**Find a mask.** Click the magnifying glass in **Masks**. Filter by **Built-in**, **Saved** or **Painter**. Drag in local .spmsk files to add translated presets. See [smart masks](smart-masks.md) for batch import, mesh inputs and limits.

**Add stitching to a jacket.** Select the jacket texture set. Click the bucket beside **Layers**, choose a thread color, then click **Masks → Topstitch**. The new layer now shows along UV island edges. Select **Stitches** and drag **Inset**, **Dashes** or **Thread** in the dock. Try **Twin seam** for parallel rows. UV borders can also run through seams you don’t want. Add a paint step and choose **Hide** to brush those sections away.

**Choose a target.** Click a card for the selected layer. Drag to a different layer, folder, mask thumbnail or effect row to use that parent’s mask. Drop on the model, UVs or a texture set to use the selected layer there. If the stack is empty, the add-on creates a fill. An untouched transparent paint layer has no color to reveal, so the mask appears in **Solo**. Click the paint thumbnail to return to color.

**Combine or replace.** Dragging normally appends the steps to an existing mask. Hold **Ctrl** before releasing to replace the entire mask. Ctrl-click does the same on the current layer. A label shows the operation and destination while you drag. Escape cancels. **Ctrl+Z** undoes the completed drop.

The built-in presets start on a black base. The first generated pattern normally uses Add on black and Multiply on an existing nonempty mask. Later steps act on everything underneath them. Merging can change the previous result. Use Ctrl to reproduce a saved stack independently.

| For this look | Try |
| --- | --- |
| Seams and trim | Topstitch, Twin seam, Frayed edge, Piping |
| Fading and wear | Hem fade, Sun wash, Creases, Speckles, Clouds |
| Prints and texture | Plaid, Argyle, Racing, Stars, Halftone, Knit |
| Local highlight | Soft spot |
| Garment wear | Stonewash, Lint, Velvet nap, Bleach, Worn piping, Fold tips |
| Weather and exposure | Rain trails, Paint spatter, Salt spray, Mud splashes, Dusty folds, Sun fade |
| Hardware and lighting | Scraped, Patina, Under light, Polished |

**Keep your own mask.** Right-click a mask thumbnail and choose **Create smart mask**. Or open the Masks shelf and click **Save mask**. Name it and confirm. The new card appears first in this scene. The mask, its steps and hidden copies go into the preset. Save the .blend to keep the shelf. Right-click a saved card to rename or remove it. Previously applied copies stay on their layers.

**Move it to another file.** Right-click the card and choose **Export .sbmask**. In another scene choose **Masks → Import**. The file can contain pixels from your artwork, including hidden steps. Share only what you intend to include. This is the add-on’s own preset format.

Leave **Adapt patterns to the destination** on for reusable seams and fades. Unchanged, supported patterns regenerate for the new mesh and resolution when you apply the mask. Edited images, spatial filters and links travel as grayscale snapshots. Turn adaptation off to keep the existing pixels throughout. Levels and grayscale fills remain editable either way. If two parts share the same UVs they also share every mask pixel. Height-based presets use the range present in the first UV tile. They follow V on flat surfaces.

## Place a pattern

**Print fabric on a sleeve.** Add a fill, set its color and click **Masks → Halftone**. In the selected **Dots** effect, drag **Repeat** for a denser or looser print. Drag **Width** to change the size of each dot. Choose **UV → Transform**. The UVs open beside the model if you’re in the standard 3D-only layout.

| On the UV canvas | Gesture |
| --- | --- |
| Move | Drag the center or an empty spot on the canvas. Hold Ctrl to snap offsets to sixteenths of a UV tile. |
| Resize | Drag a corner. Pull outward to enlarge each motif, which reduces the number of repeats. |
| Stretch | Drag a side handle for one axis. Ctrl snaps to whole repeats, or quarter steps below four. |
| Rotate | Drag the round handle. Ctrl snaps to 15° increments. |
| Fine adjustment | Hold Shift while dragging. Use the mouse wheel to zoom between drags. |
| Finish | Release to apply a change. **Center** resets the two offsets. **Done** or Esc leaves Transform. |

The box is a control for the repeating pattern across the texture set. Its edges don’t crop the artwork. If the pattern’s origin is far outside your view, the handles move into reach and rotation or scaling keeps the pattern under the new pivot in place. A pattern such as Stripes only changes along its U axis. Switch to **Target** to see the grayscale image by itself.

**Tune a generated effect.** **Shape** follows the pattern. For **Topstitch**, change **Inset** for distance from the UV edge, **Dashes** for spacing and **Thread** for width. Patterns tied to mesh position or seams have no movable UV box. **Tone** adjusts balance and contrast where available. Click a number to type an exact value. Right-click a number or open **Edit pattern** for the full dialog. Very narrow or short panels use a single dialog button.

**Preview and undo.** The dock previews a drag at up to 512 px, or 320 px for noise, wear and folds. Fine stitches can look softer during the drag. Release to regenerate the full square image up to 4096 px. Esc or right-click during a drag cancels just that drag. Each committed drag is one undo step. Saving while the preview is open discards that preview.

**Keep paint separate.** The dock updates a clean generated image in its current row. If you paint on it or the add-on can’t verify its origin, the earlier image stays in a hidden step. Turn off the new effect and show the earlier step to recover it. An earlier base uses Replace above the current base. The full **Edit pattern** dialog always retains the earlier image. For touch-ups you want to keep visible through future pattern edits, use **Add paint** above the pattern.

**Filters.** Adjusting a snapshot filter in the dock recalculates it from the preceding steps. It stays fixed until edited again. For an adjustment that follows earlier edits automatically, add live **Levels**.

## Edit mask effects

**Try a cuff.** Ctrl-drag a material from the shelf onto the sleeve. This creates a fill with a black mask and starts painting that mask. Press **4**, choose **Island**, and click the cuff. The material appears on that island. Click the small brush beside **Effects** to add an independent paint step, then press **1** to brush details. **Hide** paints black. **2** erases the step’s strokes to reveal the mask below.

**Open a mask.** The mask button beside **Layers** adds a black mask. Shift-click it for white. A click on the mask thumbnail opens its effects and targets the original base. Shift-clicking the thumbnail disables the entire mask. Alt-click it for a grayscale view. The chevron near the layer name collapses the effects.

Effects run **from the bottom up**. The base sits under all of them. The top effect runs last. The selected mask thumbnail previews the combined mask. The individual rows below it show each input. Click an image row to paint on that step. The layer channel settings above the list continue to control the layer. The properties below the list follow the selected effect.

| Beside Effects | What it adds |
| --- | --- |
| Brush | Transparent grayscale paint. Use **Reveal** for white, **Hide** for black. Erasing alpha exposes the steps beneath. |
| Bucket | A live grayscale fill. Drag **Grayscale** to set its value. Adjust opacity and blend to let earlier steps through. |
| Levels | Live input, midtone and output controls. Drag the black, gray and white handles. Shift-drag for precision. Click the numbers or right-click a ramp for exact values. |
| Sparkles | A generated mask such as UV borders, stitches or noise. The first generator on a new black mask defaults to Add. [Adjust a pattern](#place-a-pattern) directly in the dock or use **Edit pattern** to keep a hidden copy. |
| More | Add a filter, link another layer’s mask, invert the base under the other steps, or open detailed mask settings. |

Drag an effect row to reorder it, double-click its name to rename it, or click its eye to compare. Drag the percentage on a row to adjust opacity without changing your selection. A right-click opens settings. **Solo** shows the combined mask. **Invert** in effect properties affects only that step. Choose **Base mask** or the parent’s mask thumbnail to return to the base.

**Use a live step as a starting point.** With Levels, a fill or a link selected, press **1** or drop a brush or stencil on the row. That creates a transparent step above it. To replace the live setting with pixels, open the effect settings and choose **Make paintable**. Generated patterns and blur, grow and similar filters are already images. Reapply a snapshot filter after changing its inputs.

**Recover a project mask.** After rebuilding the original layers, click an eligible mask thumbnail and choose **Unpack mask**. To split recorded actions more finely, open **Effects → Separate … paint actions** before unpacking. Start at 256 px. A large history can create hundreds of textures. The hidden **Before unpacking** row retains the previous base. Enabling it covers the recovered steps below. Recovered steps may differ from the saved result.

With the pointer over the dock, **Alt+↑ / ↓** moves a selected effect, **Ctrl+D** duplicates it and **Delete** removes it. **Ctrl+C / X / V** copy, cut and paste effect steps. Select the destination mask before pasting. The paste matches its resolution. Duplicating a link keeps the link. Copying and pasting a link takes a snapshot. To copy the entire mask, drag its thumbnail to an unmasked layer.

## Paint a channel, a mask or a stroke

A channel brush edits values. The mask icon beside a non-color channel creates separate coverage for that channel. Its strokes button edits where those values apply. Clicking the thumbnail of a channel with a uniform value and separate coverage targets its strokes directly. The layer’s own mask still limits the result.

Select a folder to adjust its hue or add a light to the Base Color output. After a manual rebuild, select the root of the rebuilt stack and use **Match saved channels** to capture the difference before editing. Reduce **Saved detail** on any channel where outlines of old markings survive your changes.

## Protect an area temporarily

Start painting and click **Quick mask**. Paint black on the areas to protect. Red marks protected regions. Paint white to reopen an area. Click **Use mask** to resume painting through the selection. **Invert** exchanges protected and available areas. **Clear** removes the restriction. The mask menu can transfer coverage between a layer and the quick mask. A quick mask applies to brush strokes. It does not cut away already painted color.

For a movable shape, use a [screen stencil](avatars.md#brush-through-a-movable-stencil). For an image that should remain on its own layer, [place a decal](avatars.md#put-a-badge-on-a-sleeve).

## Optional shortcuts

Use **Painter → Painter shortcuts** to toggle the bindings. They start enabled in the dedicated workspace and disabled in Classic. The setting is saved with the workspace. Move the pointer over the 3D view or 2D canvas first. Actions involving the model need a 3D view. A customized keymap may change which action runs.

| Keys or gesture | Action |
| --- | --- |
| Ctrl F | Search shelf assets in the dedicated workspace |
| 1 / 2 / 3 / 4 / 5 / 6 | Paint, erase, project a decal, polygon fill, smudge, clone |
| X | Swap brush colors or invert grayscale |
| P / Shift P | Pick the selected channels / pick all material channels |
| 1–8 / A in the picker | Toggle a channel / switch between all and the initial channels |
| [ or ] | Decrease or increase size |
| Right-click | Brush settings while painting, fill options in Polygon Fill |
| Ctrl + right drag | Horizontal size, vertical hardness |
| Ctrl + left drag | Horizontal flow using Blender strength, vertical tip angle where supported |
| Shift-click | Draw a line from the previous click with a brush. In Polygon Fill’s Box mode, reverse the fill. |
| Ctrl + Shift-click | Constrain the line to 45° increments |
| L | Toggle [mirror symmetry](symmetry.md) on the active mesh. The first press uses X on a new mesh. |
| Shift L | Choose local X, Y and Z, plus plane, intersection and cursor guides. You can also right-click the mirror icon. |
| D | Stabilize strokes |
| U / I / Y | Edit or use the quick mask / invert / clear |
| Hold S + left, middle or right drag | Rotate, move or scale the screen stencil. Shift snaps a turn in 90° steps. |
| Hold N | Ignore the screen stencil until release in the dedicated workspace |
| C / Shift+C / M | Next channel / previous channel / material |
| B / Shift+B | Next or previous available mesh map |
| F1 / F2 / F3 / F4 | Split / 3D / 2D / swap views |
| F5 / F6 / F | Perspective / orthographic / frame model and canvas |
| Alt + left, middle or right drag | Orbit, pan or zoom in 3D |
| Shift + right drag | Rotate material preview lighting |
| Ctrl + Alt + right-click / Alt+Q | Select the set under the pointer / solo active set |
| Ctrl+Shift+B / Ctrl+Shift+E | Mesh map baking / texture export |

With a layer selected and the pointer over the dock, **Ctrl+C / X / V** copy, cut and paste layers. An active [mask effect](#edit-mask-effects) has its own copy, cut, paste, duplicate, move and delete commands. **Ctrl+Shift+C / V** copy and paste content or a mask, depending on the current target. **Ctrl+D** duplicates, **Ctrl+G** groups and **Delete** removes the selection. Use the menus for the same operations without enabling the shortcuts.

The interaction model draws on Adobe’s [brush and stencil guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/paint-tools/paint-brush), [eraser guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/paint-tools/eraser), [shortcut reference](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/settings/shortcuts), [layer stack](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/layer-stack), [masking controls](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/masking-and-effects) and [effect stack](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/effects/effects). Brush behavior, projection and reconstruction use this add-on and Blender’s tools. See [test results and limitations](format.md).
