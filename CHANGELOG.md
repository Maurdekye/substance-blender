# Release notes

## 0.48.0

- Search materials, brushes, masks, stencils and decals together. Press **Ctrl F** in the dedicated workspace. Use **Tab** to narrow results and **Enter** to apply a card.
- Save a search in the .blend. Reopen it from the folder next to the field or right-click the main magnifier. Search all favorites together, even when ordinary tabs have separate filters.
- Match names, usage, library and logical shelf paths. See the [search examples and differences from Painter](docs/asset-search.md).

### Favorites and recent tools

- Pin brushes, materials, masks, stencils and decals in a .blend. Click a card's star or right-click it and choose **Add to favorites**. Pinned cards stay first in matching searches.
- Use the star at the left of the shelf to show only favorites. Click the clock for recently used cards. Each tab remembers its own view.
- Right-click a material for **Paint material** or **Add material**. Shift-right-click keeps the direct paint action. A newly saved brush opens on the shelf even when a filtered view had hidden it.

### Paint an original mask

- Export an edited original mask in **Editable layers** and keep the previous inputs underneath it. The last **Blender mask** fill holds the edited image. [Hide it to recover the earlier mask](docs/original-layers.md#recover-an-earlier-mask).
- Keep the original mask stack identifier, initial value and color inputs across edits. Each new edit after reimport adds one bitmap. New brush strokes and effects still live separately in the .blend.

## 0.45.0

- Apply mask paint group opacity once to the complete group. Keep neighboring groups separate. Erasing within a paint effect now reveals the layer below.
- **Unpack mask** retains group blending. **Separate paint actions** captures the surface revealed by an eraser so it stays visible after separation.
- Reimport an original .spp to read its recorded paint groups. Numeric blend codes are inferred. See [what was measured](docs/original-layers.md#paint-groups).

## 0.44.0

- With **Match** on, opening an original layer or mask now uses [Auto](docs/original-layers.md#follow-edits). Saved details fade where an edit changes a channel. Unchanged pixels keep their original appearance.
- Click **Auto** to compare with the raw reconstruction. Shift-click to switch to a fixed match. Older .blend files keep their prior behavior.
- Check all eight channels, changes to a mask, partial edits, signed height, the 2D canvas, undo and reopening the .blend. Automatic detail stays in the preview when saving editable source layers.

## 0.43.0

- Draw a recorded polygon fill in batches across a selection. Reuse coverage when multiple layers paint the same UV islands, mesh parts or faces.
- The test compares 852,082 pixel indices against the individual triangle calculation. It includes degenerate triangles, UVs outside the tile, thin edges, overlaps and different resolutions.

## 0.42.0

- Open layers with long brush strokes faster. The portable version reuses pixel coordinates, maps camera hits in batches and skips projection for plain UV strokes. It keeps pressure changes, spacing, symmetry and gaps in stroke order.
- The optional [Windows x64 build](docs/fast-import.md) also draws stored dabs in small CPU batches. A new test compares recovered pixels before matching to the saved maps.
- Brush recovery still interprets the recorded settings. A match between the two builds checks for regressions within Blender. The original Painter engine can render differently.

## 0.41.0

- Avoid building a second temporary set of nodes when opening original layers with saved detail. **Shift-click Match** to opt into a [faster GPU snapshot](docs/original-layers.md#open-faster). Standard matching still uses Cycles.
- Release the active shader after taking a snapshot or picking a material. Check repeated snapshots, an unavailable GPU, undo and mask targeting in a Blender window.
- [Compare all project copies](docs/testing.md#compare-every-generated-case-in-painter) in a dedicated Painter session with the optional reference script. The Blender comparison reports each case separately and can write JSON with full floating-point differences and changed 8-bit components. The Painter script has been exercised with simulated events only.

## 0.40.0

- [Click straight into an original layer or mask](docs/original-layers.md). Browse source folders before rebuilding. The first click opens the selected texture set and targets the correct canvas or properties.
- Keep the saved appearance as a starting point with **Match**. Toggle the correction directly on the folder. Untouched automatic corrections preserve editable project export.
- Check opening, saving, changing layer visibility and reloading a painted mask from a .blend and .spp.

## 0.39.0

- [Import large saved textures faster on Windows x64](docs/fast-import.md). Choose the optional package with a small native decoder or keep the portable Python reader. Both use the same file format and workspace.
- Compare both import paths on your projects with the paired test. It checks image buffers, counts geometry and times each import.

## 0.38.0

- Account for [partial coverage in saved Base Color and normal maps](docs/format.md#saved-color-and-normal-coverage). A gap between white particle marks now shows the neutral background. Partly covered normals fade toward the flat normal.
- Downsample saved sRGB color and emission in linear light. Use the same background for rebuilt folders in Cycles, the 2D preview and the material picker.
- Only fresh imports get the new defaults. Open an original .spp again in a separate scene to compare. Keep the .blend containing your edits.

## 0.37.0

- [Mirror across one or more local axes](docs/symmetry.md) in the Painter workspace. **L** turns the selected axes off and back on. The last combination stays with the mesh.
- Right-click the mirror icon or press **Shift L** to show or hide the plane, intersection and reflected 3D brush centers.
- Polygon Fill and particles follow the active mesh’s axes. A missing intermediate panel no longer prevents a diagonal counterpart from receiving Polygon Fill.

## 0.36.0

- [Choose the brush material](docs/material-brush.md) on the canvas. Toggle or isolate channels, drag a value, type it or pick a color. Reuse up to six pinned combinations across texture sets in the same scene.
- Adjust the next stroke without recoloring the last one. Use the channel settings on a layer when you want to change all of its strokes together.
- Preview the brush tip and a shaded material side by side. Show color brush swatches in the same sRGB space as the color canvas.

## 0.35.0

- [Pick a material](docs/material-picker.md) from a 3D surface or a point in the UV view. Press **P** for the selected channels or **Shift P** for all eight. Preview values and switch channels before confirming.
- Sample the unlit surface, including masks and layer blending. On a color canvas the sample changes the brush color. On a mask the sample changes the mask ink.
- Paint several properties with one dab. Trying another sample before painting can reuse a blank canvas. After a stroke, changing the material preserves the previous marks on a separate layer.

## 0.34.0

- Optionally write [vector color fills](docs/vector-art.md#save-an-editable-vector-fill) as editable paths in an .spp project. Use **Vector fills** for supported layer exports. Keep the default bitmap setting for a pixel copy.
- Reuse a named page of an existing Illustrator input, or write a self-contained SVG of the selected paths. Reopen to edit the artwork again.
- Check paint pixels against the source render. Preserve hand-painted changes and unsupported cases as bitmap fills. Report how many fills used paths and pixels.

## 0.33.0

- Use [SVG and PDF-compatible Illustrator artwork](docs/vector-art.md) as a fill, mask, decal, brush or stencil. Preview an artboard, crop or choose individual paths. Reopen the packed artwork without needing the source file.
- Recover supported embedded vector fills on import. Render from the original paths when rebuilding an editable stack. Keep the saved composite available for comparison.
- Right-click a vector asset to create another version. **Edit vector artwork** on a fill makes a separate layer and keeps earlier paint hidden. A new or changed fill exports as a bitmap in its own layer.

## 0.32.0

- Choose [Separate UV tiles](docs/uv-tiles.md) when importing as a new mesh. Select a tile from the numbered strip in the texture set list and paint in local UV coordinates.
- Keep new fills and masks on their own tiles when saving a project copy. Restore tile offsets for linked mesh edits. Include the actual tile number in template filenames.
- Test a four-tile source and generated layouts with gaps. The cache naming convention is inferred. Cross-tile strokes, sets with incomplete caches and edits to shared originals still have limits.

## 0.31.0

- Ctrl-click the mask icon to [pick colors in the 3D and UV views](docs/color-selection.md). Shift adds swatches and Ctrl removes them. Adjust the selection, background, tolerance, hardness and output inside the effect stack.
- Load embedded color IDs by default, or bake them from vertex colors, materials, parts, connected components or UV islands.
- Save editable selections in the .blend. Export the combined mask to .spp as pixels. Test the same edit across every texture set in each distinct project.

## 0.30.0

- Fix **L** and the X mirror button for 3D Texture Paint in Blender 5.1 and 5.3. The mirror controls now switch the mesh axes used by the native brush.
- Restore the recorded center and scale on import. Read embedded vertex color sets as Blender point color attributes.
- [Update a linked mesh](docs/model-edits.md) inside a new project copy. Choose the current shape or include edited UVs and colors. The original mesh remains the default.
- Retain source layer records, part names and material identities when updating geometry. Reject changed topology, duplicate parts and UV seams that need new vertices. Use a fresh project for a different topology.

## 0.29.0

- [Create an experimental .spp](docs/new-project.md) from selected Blender meshes. A local .spt template is optional. Export the current pose, viewport modifiers, UV maps, colors, normals, material slots and layer stacks.
- Use **Ctrl-click Save** on a new material or choose **New project from model**. The original project copy command remains available on imported materials.
- Choose independent layers, one combined fill or a model with plain base colors. Direct Principled image connections and separate scalar channels can become a base layer.
- Verify the new model’s material links before writing the final filename. Keep the editable .blend. Native Painter application testing is still pending.

## 0.28.0

- Add [smart materials](docs/smart-materials.md) as editable folders. Apply an entire material to a texture set or paint it through a new black mask. Drag it onto a layer to insert the folder above that layer.
- Use 18 original layered presets immediately or import local .spsm files. Search by material or child layer. Generated effects are approximations and some filters and channels are skipped.
- Add five original surface patterns, including two prints with four editable dyes. The 2D preview follows dye changes.
- Bring the selected material's layers into view and show the combined pattern on inactive mask thumbnails. Hover over a layer name for translation notes.

## 0.27.0

- [Import smart masks](docs/smart-masks.md) from local .spmsk files. Search by name or effect, drag onto a layer, then adjust the translated steps or paint over them. Batch import keeps the first copy of a repeated preset.
- Add 16 original masks for 32 built-in choices. Use surface direction, curvature, occlusion, thickness, scuffs and fibers. Reuse assigned maps or estimate missing inputs on the mesh.
- Switch supported texture steps between UV and triplanar mapping. Control rotation, repeat and sharpness in the dock. This can carry one continuous pattern across a UV seam.
- Reconstruct more generator masks in .spp projects. Unpack supported stacks into editable steps with a hidden backup. Blended generators may remain snapshots.
- Remove a seam that could run through a noise texture when the pattern crossed its origin. Existing painted images stay unchanged.

## 0.26.0

- [Share a color](docs/shared-colors.md) between fill layers within a texture set. Click a swatch to recolor the group. Right-click a swatch to link a new fill. Right-click the linked source name to detach.
- Recover supported solid color anchors and direct references. Preserve their relationship through experimental project copies, including edits to supported perceptive HSL filters. Duplicating a recovered layer makes a fresh fill or paint copy for export.
- Account for cylindrical mask placement, bevels, partial opacity in Color Burn, position maps, curvature and ambient occlusion inputs. Adjust the diameter of recorded screen-space strokes on the model. Rebuilding remains approximate.
- Recover editable image copies for certain isolated vector graphics, particle strokes and material graphs. The layer note identifies the saved pixels. The measurement tool keeps these separate by default.

## 0.25.0

- [Choose mesh parts](docs/geometry-masks.md) on a layer or folder in the 3D view, UV canvas or a name list. Copy and paste the selection separately from painted masks. Bypass it with Shift-click, or temporarily hide excluded parts to brush on a surface underneath.
- Rebuild recorded mesh-name selections and write them back in experimental single-tile project copies. Keep the original document's tile rules for untouched layers.
- Recover more projected shape, image and gradient fills in masks, including levels on mask references. Approximate source noise and concrete height from their recorded controls. These generators and projected textures can differ from Painter.
- Add independent paint-through, folder, mask projection and save/reopen tests plus an occupied UV [measurement script](tests/measure_rebuild.py) for saved channel images.

## 0.24.0

- Preview texture filenames, choose sets and edit channel packing from Texture Paint. Keep the same canvas when you export or cancel. Import local `.spexp` output templates, make copies, change individual slots and save a new experimental template.
- Assign missing inputs to a packed image in the active set. Use additional cached channels and imported height, bent normal and opacity bakes. Export 8-bit, dithered 8-bit and 16-bit PNG maps.
- Sample aligned saved maps and frozen detail references directly in the private bake material to avoid a second filtering pass at sharp edges.
- Ctrl-click **Save** to open the project exporter. Check the layer summary and choose a fresh filename. Press **Esc** to keep painting.
- **Editable layers** saves procedural surfaces and adjusted colors on new layers as individual image inputs. Keep the layer masks and intensity controls. Partial additive height and detail normal strength travel in image alpha.
- **Bake edited layers** keeps unaffected layers editable. Unsupported edits to individual single-tile source layers get new fills with the originals hidden below the stack. For advanced blends and new folder adjustments, the affected channels capture their interaction with the layers below.
- Keep disabled masks separate from brush coverage. Layered copies ignore temporary solo previews. Combined appearance includes the current preview.
- Project copies remain experimental. The tests reimport the copies in Blender. Opening the results in Painter remains unverified.

## 0.23.0

- Paint with 19 original particle effects. Watch trajectories grow on a model and in the UV view. Adjust gravity, wind, travel, width, flow and density. Mirror a stroke across X and use the same seed for repeatable marks.
- Use particle ink on paint layers, masks and paint steps. Work across UV seams on a connected surface. Cancel a live preview or undo a completed stroke. A GPU renderer and CPU fallback produce coverage at the target size.
- Import a mix of local .sppr files. Recognized particle tools get a live effect and a static Blender stamp. Supported fill presets join the Materials shelf with editable constants and approximate surface detail, including polished metal. No external programs or source assets ship with the add-on.
- Test saved assets, shelf actions, pressure, fast drags, cancellation, undo, 4K coverage, CPU and GPU agreement and particle edits on copies of real projects.

## 0.22.0

- Paint along an editable path on a model or in its UV view. Choose a line, stitching, zipper, braid, scallop, text, decal or drawing tip. Work across UV seams, mirror the stroke, adjust handles, vary pressure and change styles on the canvas.
- Save a path as a layer or mask step. Reopen it from a .blend. A revision keeps any hand-painted changes as a separate version. Project copies export supported image data. Native Painter curves are outside this format writer.
- Use tiled GPU rendering for larger strokes when available and a CPU renderer for background tests and small features. Keep thin lines visible with additional sampling. Preserve the aspect ratio of shelf graphics.
- Add interactive 3D and UV tests, CPU and GPU comparisons and a project test that draws a path on each texture set before exporting and reimporting.

## 0.21.0

- Filter the Brushes shelf by name or origin. Choose from 44 original tips including fur, lashes, freckles, braids, stitching and hardware.
- Import .sppr files in a batch, or drop them onto a view. Supported draw and smudge presets become local, packed Blender assets. Procedural shapes, surface brushes and ribbon stamps are approximations. Particle simulation and material presets are skipped.
- Create lettering on the Brushes, Decals or Stencils shelf. Right-click a text asset for a new version. Blender 5.3 shows a live preview in the dialog.
- Read embedded grayscale brush bitmaps in two additional layouts. Test actual 3D and UV strokes, text entry, shelf search, preset selection, duplicate imports and saved assets.

## 0.20.0

- Add experimental **Export ▾ → Painter project (.spp)** for imported projects. Existing files are never replaced. Keep your original and a working Blender scene. Painter application compatibility remains unverified.
- Keep source layers and supported edits, or bake the current channels into a fill above a folder containing the originals. Save paint, masks and decals as embedded bitmaps. Restore per-channel images and coverage on reimport.
- Read an additional revision 81 class-table layout, honor origin-tile mask exceptions and match the roughness background used by the saved maps when rebuilding.
- Open studio menus on button release so opening one near the window edge cannot accidentally trigger its first command.
- Add [paired project tests](docs/testing.md#project-round-trips) for a fixed edit, independent HDF5 checking and an optional comparison on a trusted Painter installation.

## 0.19.4

- Fix an error enabling the add-on in Preferences. Recover from classes that 0.18.0 left registered after an interrupted activation.
- Open stacks with folders that omit the actions field. Preserve opaque regions without opacity strokes and the deliberately transparent parts of the same texture. Account for partial channel coverage when reading opacity, roughness and ambient occlusion.
- Use Blender 5.3’s per-brush switches for shared paint settings. Continue using the older settings on Blender 5.1. Keep the same pan and zoom when committing the result of a pattern edit on the UV canvas.

- Right-click the model or UVs to test a stroke and adjust brush, pressure, jitter and smoothing settings. Save a local brush on the shelf.
- Keep a brush tip and a screen stencil together. Switch tips, bypass with N, erase with the same shapes and return to the brush. Manage the stencil from either half of Split.
- Position a single stencil using handles or hold S to move, rotate and zoom it. Turn on Tile X or Tile Y for a repeating pattern. The guide stays behind the controls.
- Read additional project schemas with 128-bit masks, indexed cache channels, single brush sources, 16-bit integer and 32-bit float texture data. For multi-tile sets, check the origin tile before editing.

## 0.18.0

- Adjust mask patterns and filters in the dock. Drag, hold Shift for precision, or click to enter a number. Preview the change on the model and UV canvas before committing at full size.
- Choose **UV → Transform** to place a print using move, rotate and scale handles. Hold Ctrl to snap. The standard 3D layout opens the UVs alongside it.
- Keep the current zoom and paint target during previews. Preserve painted masks as hidden backups when tuning a pattern. Untouched generated steps stay in a single row.
- Dim unused texture space in the combined Islands view. Wire and UVs off continue to show the full image.

## 0.17.0

- Use **Masks** on the shelf to add seams, fades, wear and prints. Click or drag to merge, hold Ctrl to replace, and use Undo to step back.
- Save your own mask and effects in the .blend, or export a portable .sbmask to reuse in another file. Unchanged patterns can adapt to new UVs. Hand-painted inputs and links travel as snapshots.
- Show the applied mask on an empty paint layer. Click its paint thumbnail to return to color.
- Keep mirrored UV borders, adjust thread width and fit height-based masks to the visible UV range. Batch position calculations on dense meshes.

## 0.16.0

- Edit a mask’s steps directly below its parent layer. Drag rows to reorder, drag percentages for opacity, and adjust live Levels with input and output handles.
- Add transparent mask paint, live grayscale fills, generators and linked masks. Paint or erase a single step without overwriting the base. Copy a step to another mask or make a live adjustment paintable.
- Open supported original mask histories from the stack, including the option to separate recorded actions. Keep the previous base as a hidden backup. Recovered uniform steps can stay editable as values.
- Ctrl-drag a material to add a masked fill. Shift-click the mask button to start with white. Drop brushes and stencils on mask effects.
- Preview the selected composite mask in its thumbnail and show short effect chains together. Rebuilding a mask blend leaves the other layers in place.

## 0.15.0

- Stay in Polygon Fill for repeated edits. Select faces, triangles, islands or connected geometry in 3D or 2D, with linked highlights in Split. Drag a box, quad loop, band or patch. Undo each fill separately.
- Fill paint images, masks, material strokes, channel coverage and quick masks. The first fill on a uniform layer creates a mask. Adjust opacity, blending, edge smoothing, symmetry and hit testing.
- Use a working UV map for newly imported sets whose first map has no area and whose alternate has usable coordinates. Keep the original maps. Offer **Fix UVs** for a separate Blender unwrap where needed.
- Use a private mesh depth pass for live fills and decals in material preview, including when Blender’s viewport depth attachment is empty.

## 0.14.0

- Drag from the shelf to the model, UV canvas, texture sets and layer rows. Drop a material onto an existing fill to preserve its mask. Drop a brush onto a mask thumbnail to paint it.
- Drag a decal to a visible mesh or place it flat in the UV view. Use the wheel to resize, Shift-wheel to rotate and Esc to cancel. In Split, preview the same set in both views. Moving a UV decal creates a new layer with a hidden backup.
- Fix picking through isolated objects, decal scaling on mirrored or stretched meshes, transparent fringes, washed-out previews and clicks intercepted by the UV editor’s Sample tool. See [validation and limitations](docs/format.md#validation-for-v0140).

## 0.13.0

- Paint with a combined channel preview in 2D and Split. Toggle **Stack** and **Target** without changing the image receiving the brush. The active thumbnail updates while painting.
- Cycle between UV islands, all edges and no edges. Solid fills can be framed before a paint image exists.
- Drag layers, marked siblings and folders to reorder or group them. Drag a mask thumbnail to copy it to an unmasked layer. Hold near the list edge to scroll and press Esc to cancel.
- Restore the layer dock and shelf when re-enabling the add-on in an unchanged Painter layout. See [validation and limitations](docs/format.md#validation-for-v0130).

## 0.12.0

- Open a dedicated Painter workspace. A model view, layer dock and visual asset shelf share the space. The original workspace remains available. Classic controls are still accessible from the Painter menu.
- Start a new paint layer on saved maps, or use a UV mesh already in the scene. Switch between 3D and 2D while retaining the model framing and local view. Inspect and rebuild recorded layers from the Saved maps row.
- Choose from twelve brush tips, twelve stencils, twelve color decals and twelve materials. Place a decal with a live surface preview. Reposition as a copy and retain the old image on a hidden layer.
- Choose the mask or content thumbnail, scrub opacity and brush settings, and paint with Reveal or Hide. Painter shortcuts are enabled in the new workspace and can be toggled in its menu.
- Speed up recorded point loading, mask conversion, block decoding and map previews. See the [validation notes](docs/format.md#validation-for-v0120) for the test process and limitations.

## 0.11.0

- Browse twelve original materials with previews. Fill, paint or replace a material and edit its colors, UV mapping and surface detail.
- Rebuild seven supported UV-mapped source materials using local procedural approximations. Paint a generated channel independently.
- Fill a recorded polygon or mesh part on imported triangles. Optionally restore quads and larger faces on a new mesh.
- Replay recorded polygon fills using the recovered boundaries. Retain source triangles for recorded marks on restored meshes.

## 0.10.0

- Rebuild supported roughness, metallic, signed height and other recorded brush values. Paint their coverage separately and inspect it in the viewport.
- Blend signed height additively where supported. Add nine channel blend modes and twelve mask choices. Improve estimates for numeric blend IDs in imported layers.
- Adjust a folder’s color, light direction, reflection, exposure and ambient occlusion. Approximate supported environment lighting filters using mesh maps.
- Match one or all saved channels on a rebuilt folder. Keep the layers editable and control how much of the captured difference remains. Concealed layers can leave traces while correction is active.
- See [the per-channel comparison](docs/format.md#validation-for-v0100) for measured limitations. The original saved maps remain the safest reference.

## 0.9.0

- Open a project into a dedicated Painter workspace with a dock for texture sets, layers, tools and properties. Switch between the model and the active 2D image, or use both side by side. Keep the 3D viewing angle and studio lighting between layouts.
- Start from saved maps or rebuild the active set or active object during import. Check for texture sets without usable UV area. Rebuilt material appearance is approximate.
- Select layer and mask thumbnails to change the active paint image. Solo a layer or set, preview or mute a mask, select multiple layers, group siblings and copy branches, masks or content across sets.
- Paint a temporary quick mask with a red protection preview. Use optional workspace shortcuts for tools, channels, mesh maps, straight lines, brush gestures, stencil placement and camera controls.
- Added Blender tests for workspace commands, gestures, mask clipping, layer copies, active targets, import options and material comparisons. See the [workspace guide](docs/workspace.md) and [validation notes](docs/format.md#validation-for-v090).

## 0.8.0

- Paint through a movable screen stencil. Use brightness or transparency, move, rotate or resize the overlay and save the brush with the scene.
- Assign a set from another object to an avatar slot with a different name. Copy editable images by default or share the source material. Switch between the previous and assigned versions.
- Click a source color on the model to create a recolor layer or an editable mask. Use a saved base color, layer image or color ID map. Restrict the selection to a face, island or mesh part.
- Bake eight packed channels into a new material and paint fresh layers above it. The original editable stack remains available on the same slot.

## 0.7.0

- Recolor recorded paint in separate child layers. Erasers clip the earlier marks with editable folder masks. A hidden original preserves the previous paint pixels.
- Paint one shared stroke image across enabled channels while keeping independent layer masks, including on an existing image or decal.
- Preview individual channels and raw strokes. Set per-channel blending, including whiteout and reoriented detail for normal maps. Fix negative values on constant height layers.
- Select triangles touched by recorded rectangle fills in UV and camera views. Keep small drags, mirrored selections and clipped geometry.
- Reimport to collect original paint action boundaries. The file reader and effects remain experimental. See the format notes for the measured differences.

## 0.6.0

- Unpack supported original mask actions as editable steps. Choose grouped or individual paint actions. An optional hidden step preserves the previous base image.
- Add live Levels with input and output ranges and gamma. Turn the result into a paint canvas as needed. Reopen mask generator and filter settings to create revised copies while keeping earlier images.
- Rebuild missing stacks on a multi-material mesh and compare all rebuilt folders with the saved maps. Existing stacks and their edits stay intact.
- Create image fills for color, PBR channels and masks using UV mapping or triplanar projection. Revise mapping as a copy. Reuse supported embedded image mapping and movable projectors.
- Optionally block decals and stencils at the first surface of the active mesh, including blockers in other slots.
- Update the edited mask branch independently for common mask operations. Reimport to use source action boundaries on new rebuilds.

## 0.5.0

- Create reusable local Blender Draw brushes from stamp brightness, transparency or recorded project tips. Restore the prior brush or select a saved tip in the file.
- Use pressure curves, spacing, hardness, a subset of tip shapes and embedded bitmap tips when replaying brushwork. Transfer UV-view symmetry through the mesh in 3D.
- Interpret procedural fabric, leather, rubber and plastic color parameters as sRGB. This is inferred from the tested files.
- Add optional UV edge padding and straight RGBA export. Write five common avatar textures in one operation.

## 0.4.0

- Click the model to add, subtract or replace masks by face, UV island, connected part or the whole material on that object.
- Link masks across layers, navigate to the source, or keep an independent copy. Collapse folders to navigate larger stacks.
- Browse unassigned texture sets and try them as hidden folders. Replay marks on a different material by explicit choice. Discard a rebuilt stack with its contents after confirmation.
- Interpret selected mask anchor references and grayscale Levels filters during reconstruction. Imported references use snapshots.

## 0.3.0

- Read project mesh maps at import or on demand for an individual texture set. Bake new position, object normals, curvature, ambient occlusion and thickness maps. Use maps for channel layers and ID, edge, position or intensity masks.
- Transform placed decals and stencils using a projector box. Apply as a new copy and keep the previous layer hidden.
- Limit actual strokes with a snapshot of a mask or UV image, then restore the previous stencil. Add mirror controls to the sidebar.
- Replay marks in the original coordinate system when matching an existing avatar or splitting the mesh into separate objects. Reuse recorded paint colors as masked fills.

## 0.2.0

- Rebuild editable layers, paint targets, masks and folders from supported source records. Compare the result with the saved composite or capture a base-color correction before editing.
- Load embedded bitmap resources from supported LZ4 and tiled JPEG 2000 inputs. Reuse them as independent layers or stamps.
- Paint and adjust eight channels. Duplicate layers and folders with independent images. Stack several masks per layer and create patterns and filter snapshots.
- Recover more mask strokes, cubic 3D paths, UV borders, some projected bitmaps and exposed material properties. The reconstruction remains approximate.
- Start a blank material on a UV mesh or export maps from the current layer stack using Cycles.
- Reimport the original project in a new scene for the additional source records. Keep old scenes and source files.

## 0.1.0

- Direct project import, saved channel maps, mesh and material matching, painting, masks, decals and stencil projection.
