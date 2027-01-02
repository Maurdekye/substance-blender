# Substance Blender

Open a Substance 3D Painter `.spp` in Blender and paint directly on your avatar. Edit masks, layer materials and place decals in a dedicated workspace. Save your work in a `.blend`. No Painter installation or network connection is required.

[**Portable ZIP**](https://github.com/Maurdekye/substance-blender/releases/download/v0.48.0/substance-blender-0.48.0.zip) · [**Windows x64 ZIP**](https://github.com/Maurdekye/substance-blender/releases/download/v0.48.0/substance-blender-0.48.0-windows-x64.zip) · [Avatar walkthrough](docs/avatars.md) · [Shortcuts](docs/workspace.md)

**Experimental v0.48.0 · tested on Blender 5.1.2 and 5.3.1 for Windows.**

Choose one ZIP. The portable build uses Python. The [faster Windows x64 build](docs/fast-import.md) includes an unsigned library compiled from the C source in this repository.

## Start with an avatar

1. In Blender, open **Edit → Preferences → Add-ons → menu → Install from Disk**. Choose the downloaded add-on ZIP intact and enable **Painter Project • Avatar Layers**. The GitHub source archive has a different layout.
2. Choose **File → Import → Substance Painter Project (.spp)**. Select a trusted copy. Keep **Open Painter workspace**, **Saved maps** and **Start painting** enabled.
3. Pick a texture set on the right. Paint on the transparent layer above the original maps. To recolor a detail, Ctrl-drag a material onto the model. Use **Reveal** or **Hide** on its black mask. Alt-click the mask to inspect it.
4. Use the save icon above the layers to save a new `.blend`. The add-on packs edited images before saving. Keep it enabled for layer controls when you reopen the scene.

> [!IMPORTANT]
> Keep your original project and editable `.blend`. Rebuilt layers can differ from saved maps. **Export ▾ → Painter project (.spp)** creates an [experimental copy](docs/project-copy.md). Local round trips have passed. Opening and rendering the copy in Painter still needs verification.

**New in 0.48** · Press **Ctrl F** to [find a brush or decal](docs/asset-search.md). Star your favorites, pin searches and reopen recent tools. Painting an original mask keeps its [earlier actions](docs/original-layers.md#recover-an-earlier-mask) underneath the edit.

**Upgrading from 0.18 or earlier?** Save your edits before updating. If Blender reported a registration error, restart it after replacing the ZIP. Reimport the original in a new scene to pick up corrected opacity and folder data. Existing scenes retain their packed images.

**Already have a Blender mesh?** Select a mesh, click **Painter** in the top bar, then **Paint selected mesh**. If UVs are missing, choose **Prepare paint UVs** first. This assigns a fresh material to the active slot. The old shader stays on the previous material. Save a copy of the scene first.

**Want to edit an original layer?** Expand **Original** in the Layers panel. Click the layer, eye or mask you need. The first selection reconstructs that texture set. Toggle **Match** on the folder if details linger after a change. Hide the folder to compare with the saved project.

## Try it on your model

**Paint both sides.** Press **L** to [mirror a stroke or fill](docs/symmetry.md). Right-click the mirror icon to change axes or guides.

**Match a material.** Press **P** and click the model or UV view to [sample a material](docs/material-picker.md). Use **Shift P** for all eight channels. Right-click and choose [Material](docs/material-brush.md) to select channels and save up to six combinations.

**Test a brush.** Choose **Brushes → Stitch**. Right-click the model and sketch in the test pad. Adjust spacing and size, then click **Save brush**. Choose **Stencils → Paw**. Click the paw name on the canvas, open **Position** and drag the center. Click **Done** and paint through it. Hold **N** to bypass the stencil for a stroke. [Brush and stencil controls](docs/workspace.md#brush-stencil-or-decal)

**Fill a sleeve.** Select a mask, press **4** and choose **Island**. Click the sleeve in 3D or 2D. Press **X** to hide instead of reveal. Try **Loop** for a stripe around a cuff and **Patch** for a shorter section. Each fill has its own undo step. **1** returns to the brush.

**[Find an asset](docs/asset-search.md).** Press **Ctrl F**, type `stitch` and pick a result. Arrow down, then press Enter to use a brush without leaving the model. Save frequent searches in the .blend.

**[Keep your tools handy](docs/workspace.md#pin-a-favorite).** Hover over a shelf card and click the star. Pinned cards move to the front. The shelf star shows favorites and the clock shows recent choices.

**Refine the mask.** Click its thumbnail to reveal the [effect stack](docs/workspace.md#edit-mask-effects). Add a transparent paint step, drag a Levels handle or reorder the rows. Drop a brush on a step to paint it. The original base stays separate.

**Paint fur or weathering.** Select a paint layer or mask, click **Particle brushes** on the left and choose **Fur strands** or **Drips**. Hold the mouse down to see a preview and release to apply. Right-click to adjust the effect. Press **Esc** to close it.

**Curve lettering across a jacket.** Choose the third tool on the left, **Paint along path**, and choose **Text** on the shelf. Click three points on the model. Right-click to change the word. Drag a point to adjust the curve, then press **Enter**. Select the new layer and use **Edit path** to revise it.

**Recolor the trim.** [Link fill colors](docs/shared-colors.md) across details using the **Shared** swatches. Each layer keeps its own mask and material settings.

**Stitch a seam.** Add a fill with the bucket beside **Layers**, choose a thread color, then click **Masks → Topstitch**. Drag another preset onto a layer to merge its steps. Hold Ctrl to replace the mask. Right-click a mask thumbnail to [save it for other avatars](docs/workspace.md#reuse-a-smart-mask).

**Place a print.** Add a fill and choose **Masks → Halftone**. Drag the repeat and width values or click to type. Choose [UV → Transform](docs/workspace.md#place-a-pattern) to move, stretch or rotate the print while watching the model. Press Escape during a drag to cancel.

**Add a badge.** Drag a card from **Decals** onto a sleeve. Scroll to resize and Shift-scroll to rotate before releasing. For a flat graphic, drag it to the UV view. Escape cancels. Click **Import** on the shelf to use your own image.

**Paint with both views open.** Press **F1** for a split view. **Stack** shows the combined, unlit layer channel while you edit a mask or paint layer. **Target** shows exactly which image the brush changes. Drag a layer name to rearrange it. Drag the mask thumbnail onto another unmasked layer to copy the mask.

The [workspace guide](docs/workspace.md) covers the shelf, 3D and UV views, layer controls, shortcuts and masks. Use **Painter → Classic controls** to open the earlier native panel layout. The **3D Viewport → N → Painter** sidebar is available in ordinary Blender workspaces.

## What can I edit?

| Goal | What to use |
| --- | --- |
| Keep the saved appearance | **Saved maps** loads available channel images. Missing caches may leave some sets blank. |
| Paint, mask or add materials | Create Blender layers above the imported maps. Use a shared stroke to paint several material channels together. |
| Change original Painter layers | Click a layer or mask in **Original** to reconstruct supported layers, masks and marks with editable Blender controls. Generators, effects, brush strokes, filters and blend modes can differ. |
| Keep an existing avatar rig | Choose **Active mesh • matching slots** and check the UVs. The embedded project mesh has no rig or animation. |
| Share the result | Save an editable `.blend`, [save a project copy](docs/project-copy.md), [create a new .spp](docs/new-project.md), [export texture maps](docs/output-templates.md) or bake a lighter material. |

Only a subset of project encodings has been tested. Try a copy of your project first. The [format notes and measurements](docs/format.md) explain what has been verified and where reconstruction is approximate.

## Guides

- [Save a project copy](docs/project-copy.md) covers editable layers, baking and limitations.
- [Save vector fills](docs/vector-art.md#save-an-editable-vector-fill) covers experimental path export.
- [Painter workspace](docs/workspace.md) covers the interface, shelf and shortcuts.
- [Shared colors](docs/shared-colors.md) covers live swatches, selecting a source and detaching a single fill.
- [Smart masks](docs/smart-masks.md) covers generator controls, triplanar mapping and local `.spmsk` files.
- [Vector artwork](docs/vector-art.md) shows how to turn a badge into a stencil and edit its crop later.
- [Separate UV tiles](docs/uv-tiles.md) covers tile-specific edits, saved maps and UDIM filenames.
- [Color selection](docs/color-selection.md) covers baked IDs, swatches and edge controls.
- [Geometry masks](docs/geometry-masks.md) covers part selection, paint-through and linked folder restrictions.
- [Texture export](docs/output-templates.md) covers **Ctrl Shift E**, local templates and custom channel packs.
- [Particle brushes](docs/particles.md) covers the 19 effects, surface simulation, controls and imported presets.
- [Paths and ribbons](docs/paths.md) covers surface points, handles, pressure, fit, brushes, decals and mask steps.
- [Brushes and lettering](docs/brushes.md) covers importing a shelf, finding a tip, text and preset limitations.
- [Avatar walkthrough](docs/avatars.md) covers recoloring, seams, stencils, badges and texture export.
- [Tools and project reference](docs/reference.md) covers import options, mask history, channel painting, brush tips, mesh maps, [original stack recovery](docs/reference.md#what-survives-from-painter) and export.
- [Release notes](CHANGELOG.md) list changes by version.

## Develop and test

Build the installable ZIP with `python -B package.py`. See the [build and test commands](docs/testing.md) and [Blender window tests](docs/format.md#blender-window-tests). The repository contains no Painter projects.

Independent project. See [credits and references](io_scene_spp/CREDITS.txt).
