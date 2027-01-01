# Painter workspace

Open a trusted project with **File → Import → Substance Painter Project (.spp)**. Leave **Open Painter workspace** enabled. From an existing Blender scene, use **3D Viewport → N → Painter → Open Painter workspace**. The add-on creates a separate workspace with a material preview and a dock on the right. The previous workspace stays available.

## First edit

1. Start with **Saved maps** to keep the appearance stored in the project. To edit original layers, choose **Rebuild active set** or **Rebuild this object**. Rebuilding creates an approximate folder for each chosen texture set on the active object. It can change the appearance substantially. Hide the folder to compare it with the saved maps underneath. You can also rebuild later from **Source**.
2. In **Texture Set List**, choose the material you want to paint. The eye hides its faces in the viewport. **Solo** isolates the active set. **Show all** restores all sets. Visibility uses a viewport-only modifier and leaves the render geometry intact.
3. Above the layers, choose **Fill layer**. Set a base color and any other channels in **Layer**. To recolor a patch without changing its surface detail, keep just Base Color enabled.
4. Open the mask menu and choose **Add black mask**. The material disappears until you paint. A white brush reveals it, a black brush hides it. A new white mask starts with black paint instead. Use **Polygon fill** to select a whole region.
5. Click **Done**, then use the file icon at the top of the dock to **Save as .blend**. Edited images are packed when saving. Keep a separate copy of your source project. The export button writes texture maps.

For larger projects, try a 512 px rebuild first. The import dialog offers 256, 512 and 1024 px for reconstruction. The map cap is separate. If the combined stack is too large, the importer keeps saved maps and you can rebuild one set at a time. A set marked **No surface area in UVs** needs usable UVs for painting. Verify the active UV map or correct the layout and use **Check UVs** in the file menu.

## Find the right control

| Area | What it changes |
| --- | --- |
| Top row | Project menu, 3D, 3D + 2D, 2D, swap views, optional shortcuts and export |
| Selector beside Layers | Shaded material, one channel, or a mesh map in the viewport |
| Selector above the stack | Channel to edit, including its thumbnail, blend mode and strength where supported |
| Tools beneath the stack | Paint, eraser, projection, polygon fill, smudge, clone, blur and bucket fill |
| Layer | Name, overall opacity, channels, colors, material strokes and image editing |
| Mask | Paint target, isolation, inversion, region selection, generators, filters and links |
| Assets | Surface materials, image sources, decals, projection, brush tips and screen stencils |
| Maps | Canvas size, slot assignments, mesh map loading and baking |
| Source | Imported rows, approximate reconstruction and unassigned texture sets |

The 2D view follows the current paint target. It can show a mask, strokes, a single channel image or a saved reference. The 3D view shows the combined material. Pinning the image in Blender stops automatic switching. The file menu offers overlay controls and UV wire opacity. Use **New Painter workspace** if you customized the editors and want the original layout back.

## Try a material

Open **Assets → Materials** and choose **Fill** to cover the set, **Brush** to paint the material, or **Replace** to keep the selected fill’s mask. Click a preset name below its sphere. Adjust the layer under **Layer**. Experiment with the tile count and angle before painting individual channels. A channel that you bake for painting keeps its own image. Later changes to the pattern affect the other generated channels.

## Work with the stack

- Click a layer or mask thumbnail to target it. An editable image enters Texture Paint. A fill with uniform values opens its properties. Changing targets also changes which image receives the brush.
- **Alt-click a mask** to isolate its coverage. Repeat to return. **Shift-click a mask** to disable it temporarily. **Alt-click an eye** to solo that layer or folder.
- **Ctrl-click layer thumbnails** to mark siblings. **Shift-click** to include a range. Group or duplicate the marked layers together. New layers go above the selection, or inside a selected open folder. Filter by name to find children in folded folders.
- Open the layer or mask menu to copy. **Paste layers** inserts independent copies. **Paste layer content** replaces paint and channel values while keeping the destination mask. **Paste into mask** replaces its base and effects. Check UV alignment when pasting between texture sets.
- Copies include image pixels and internal mask links. Links to masks outside the copied branch use a snapshot. The add-on keeps its own clipboard, limited to 512 MiB per copy and cleared on file load.
- Choose **Material strokes** to paint several enabled channels with a shared stroke image. Use the mask thumbnail to further limit those strokes. See [painting a raised seam](avatars.md#paint-a-raised-seam).

## Paint a channel, a mask or a stroke

A channel brush edits values. The mask icon beside a non-color channel creates separate coverage for that channel. Its strokes button edits where those values apply. Clicking the thumbnail of a channel with a uniform value and separate coverage targets its strokes directly. The layer’s own mask still limits the result.

Select a folder to adjust its hue or add a light to the Base Color output. Select the root of a rebuilt stack for **Match saved channels**. Capture the difference before making edits. Reduce **Saved detail** on any channel where outlines of old markings survive your changes.

## Protect an area temporarily

Start painting and click **Quick mask**. Paint black on the areas to protect. Red marks protected regions. Paint white to reopen an area. Click **Use mask** to resume painting through the selection. **Invert** exchanges protected and available areas. **Clear** removes the restriction. The mask menu can transfer coverage between a layer and the quick mask. A quick mask applies to brush strokes. It does not cut away already painted color.

For a movable shape, use a [screen stencil](avatars.md#brush-through-a-movable-stencil). For an image that should remain on its own layer, [place a decal](avatars.md#put-a-badge-on-a-sleeve).

## Optional shortcuts

Click the **K icon** at the top of the dock or enable **Painter shortcuts** in the file menu. The toggle is off by default and scoped to this workspace for the session. Move the pointer over the 3D view or 2D canvas first. Actions involving the model need a 3D view. A customized keymap may change which action runs.

| Keys or gesture | Action |
| --- | --- |
| 1 / 2 / 3 / 4 / 5 / 6 | Paint, erase, project a decal, polygon fill, smudge, clone |
| X / P | Swap brush colors or invert grayscale / sample visible color while painting |
| [ or ] | Decrease or increase size |
| Right-click | Brush settings while painting |
| Ctrl + right drag | Horizontal size, vertical hardness |
| Ctrl + left drag | Horizontal flow using Blender strength, vertical tip angle where supported |
| Shift-click | Draw a line from the previous click on this canvas |
| Ctrl + Shift-click | Constrain the line to 45° increments |
| L / D | Mirror along X / stabilize strokes |
| U / I / Y | Edit or use the quick mask / invert / clear |
| Hold S + left, middle or right drag | Rotate, move or scale the screen stencil |
| N | Mute or restore the local screen stencil |
| C / Shift+C / M | Next channel / previous channel / material |
| B / Shift+B | Next or previous available mesh map |
| F1 / F2 / F3 / F4 | Split / 3D / 2D / swap views |
| F5 / F6 / F | Perspective / orthographic / frame model and canvas |
| Alt + left, middle or right drag | Orbit, pan or zoom in 3D |
| Shift + right drag | Rotate material preview lighting |
| Ctrl + Alt + right-click / Alt+Q | Select the set under the pointer / solo active set |
| Ctrl+Shift+B / Ctrl+Shift+E | Mesh map baking / texture export |

With the pointer over the dock, **Ctrl+C / X / V** copy, cut and paste layers. **Ctrl+Shift+C / V** copy and paste content or a mask, depending on the current target. **Ctrl+D** duplicates, **Ctrl+G** groups and **Delete** removes the selection. Use the menus for the same operations without enabling the shortcuts.

The interaction model draws on Adobe’s [shortcut reference](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/settings/shortcuts), [layer stack](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/layer-stack) and [masking controls](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/masking-and-effects). Brush behavior, projection and reconstruction use this add-on and Blender’s tools. See [test results and limitations](format.md).
