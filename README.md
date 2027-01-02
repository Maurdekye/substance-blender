# Substance Blender

Open a Substance 3D Painter `.spp` project directly in Blender, paint on an avatar, add masked material layers and project decals. Save the result as an editable `.blend`. Everything runs locally in Blender. Painter, a separate Python installation and a network connection are unnecessary.

**Experimental v0.37.0 · tested on Blender 5.1.2 and 5.3.1 for Windows.** The starting material uses Painter’s saved channel images. You can rebuild the original stack as editable Blender layers or paint directly above the saved maps. Rebuilding is approximate.

**New in 0.37** · Press **L** to [mirror a brush, fill or particle stroke](docs/symmetry.md). Right-click the mirror icon for local X, Y and Z, the plane, the mesh intersection and mirrored brush cursors.

[Paint a material](docs/material-brush.md) from **right-click → Material**. Combine color, roughness, metal, height and four other channels in a stroke. Pin up to six combinations in the .blend.

[Pick a material](docs/material-picker.md) with **P**, then click the model or UV view. Use **Shift P** to paint all eight channels together. On a mask, sample a shade of gray.

[Save eligible vector color fills as paths](docs/vector-art.md#save-an-editable-vector-fill) in an experimental .spp. Enable **Vector fills** when saving layers. If you paint on the fill, it travels as an image to preserve your changes.

[Pick colors directly on the model or UV map](docs/color-selection.md). Ctrl-click the mask button, then click a region. **Shift** adds colors and **Ctrl** removes them. Adjust tolerance and hardness later.

[Update a model and retain its source layers](docs/model-edits.md). Restore the recorded placement, adjust the shape, edit UVs or vertex colors and save a linked project copy.

[Create a new .spp from a UV mesh](docs/new-project.md) with Blender materials, folders and masks. **Ctrl-click Save** on a new Painter material to try it. You can also choose your own .spt template.

[Smart materials](docs/smart-materials.md) add a whole folder with editable fills and masks in one click. Start with 18 original presets or import local `.spsm` files. Use **Brush** to paint the material onto part of an avatar.

**Project export** · [Save an experimental .spp copy](docs/project-copy.md) from an imported project. Keep your original file and save an editable `.blend`. The new project files have passed local round-trip checks. Opening them in the Painter application remains unverified.

[Download the add-on ZIP](https://github.com/Maurdekye/substance-blender/releases/download/v0.37.0/substance-blender-0.37.0.zip) · [Workspace and shortcuts](docs/workspace.md) · [Avatar walkthrough](docs/avatars.md) · [Format and test notes](docs/format.md)

**Upgrading from 0.18 or earlier?** Save any current edits before updating. If Blender reported a registration error, restart it after replacing the ZIP. Reimport the original project into a new scene to pick up the corrected opacity and folder data. Previously saved scenes retain their packed images.

## Start with an avatar

1. In Blender, open **Edit → Preferences → Add-ons**. Use the menu at the top right to select **Install from Disk** and choose the release ZIP intact. Enable **Painter Project • Avatar Layers**. The GitHub source archive has a different folder layout.
2. Choose **File → Import → Substance Painter Project (.spp)**. Select a trusted copy of your project and a maximum map size. The importer reads the file without changing it.
3. Keep **Open Painter workspace**, **Saved maps** and **Start painting** enabled. A separate workspace opens with the model framed and a transparent paint layer above the saved result. Select a texture set on the right and start painting on the model.
4. To recolor a detail, Ctrl-drag a material from the shelf onto the model. This adds a new fill with a black mask. Brush with **Reveal** or **Hide**. To inspect the coverage, Alt-click the mask thumbnail.
5. Use the save icon above the layer stack to save a new `.blend`. The add-on packs edited images before saving. Keep it enabled for layer controls when you reopen the scene.
6. To make a separate project, choose **Export ▾ → Painter project (.spp)**. Keep **Editable layers** for supported edits or use **Combined appearance** to bake the result.

**Test a brush.** Choose **Brushes → Stitch**. Right-click the model and sketch in the test pad. Adjust spacing and size, then click **Save brush**. Choose **Stencils → Paw**. Click the paw name on the canvas, open **Position** and drag the center. Click **Done** and paint through it. Hold **N** to bypass the stencil for a stroke. [Brush and stencil controls](docs/workspace.md#brush-stencil-or-decal)

**Fill a sleeve.** Select a mask, press **4** and choose **Island**. Click the sleeve in 3D or 2D. Press **X** to hide instead of reveal. Try **Loop** for a stripe around a cuff and **Patch** for a shorter section. Each fill has its own undo step. **1** returns to the brush.

**Refine the mask.** Click its thumbnail to reveal the [effect stack](docs/workspace.md#edit-mask-effects). Add a transparent paint step, drag a Levels handle or reorder the rows. Drop a brush on a step to paint it. The original base stays separate.

**Paint fur or weathering.** Select a paint layer or mask, click **Particle brushes** on the left and choose **Fur strands** or **Drips**. Hold the mouse down to see a preview and release to apply. Right-click to adjust the effect. Press **Esc** to close it.

**Curve lettering across a jacket.** Choose the third tool on the left, **Paint along path**, and choose **Text** on the shelf. Click three points on the model. Right-click to change the word. Drag a point to adjust the curve, then press **Enter**. Select the new layer and use **Edit path** to revise it.

**Recolor the trim.** [Link fill colors](docs/shared-colors.md) across details using the **Shared** swatches. Each layer keeps its own mask and material settings.

**Stitch a seam.** Add a fill with the bucket beside **Layers**, choose a thread color, then click **Masks → Topstitch**. Drag another preset onto a layer to merge its steps. Hold Ctrl to replace the mask. Right-click a mask thumbnail to [save it for other avatars](docs/workspace.md#reuse-a-smart-mask).

**Place a print.** Add a fill and choose **Masks → Halftone**. Drag the repeat and width values or click to type. Choose [UV → Transform](docs/workspace.md#place-a-pattern) to move, stretch or rotate the print while watching the model. Press Escape during a drag to cancel.

**Add a badge.** Drag a card from **Decals** onto a sleeve. Scroll to resize and Shift-scroll to rotate before releasing. For a flat graphic, drag it to the UV view. Escape cancels. Click **Import** on the shelf to use your own image.

**Paint with both views open.** Press **F1** for a split view. **Stack** shows the combined, unlit layer channel while you edit a mask or paint layer. **Target** shows exactly which image the brush changes. Drag a layer name to rearrange it. Drag the mask thumbnail onto another unmasked layer to copy the mask.

**Want to edit an original layer?** Click **Saved maps** in the stack or **Source** below it. Pick a working resolution and choose **Rebuild Original Layers**. Hide the rebuilt folder to compare with the project’s saved result. A 512 px rebuild is a good first check.

**Already have a Blender mesh?** Select a mesh, click **Painter** in the top bar, then **Paint selected mesh**. If UVs are missing, choose **Prepare paint UVs** first. This assigns a fresh material to the active slot. The old shader stays on the previous material. Save a copy of the scene first.

The [workspace guide](docs/workspace.md) covers the shelf, 3D and UV views, layer controls, shortcuts and masks. Use **Painter → Classic controls** to open the earlier native panel layout. The **3D Viewport → N → Painter** sidebar is available in ordinary Blender workspaces.

## What can I edit?

| Goal | What to use |
| --- | --- |
| Keep the saved appearance | **Saved maps** loads available channel images. Missing caches may leave some sets blank. |
| Paint, mask or add materials | Create Blender layers above the imported maps. Use a shared stroke to paint several material channels together. |
| Change original Painter layers | **Rebuild Original Layers** reconstructs supported layers, masks and marks with editable Blender controls. Generators, effects, brush strokes, filters and blend modes can differ. |
| Keep an existing avatar rig | Choose **Active mesh • matching slots** and check the UVs. The embedded project mesh has no rig or animation. |
| Share the result | Save an editable `.blend`, [save a project copy](docs/project-copy.md), [create a new .spp](docs/new-project.md), [export texture maps](docs/output-templates.md) or bake a lighter material. |

Only a subset of project encodings has been tested. Try a copy of your project first. The [format notes and measurements](docs/format.md) explain what has been verified and where reconstruction is approximate.

## Guides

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
