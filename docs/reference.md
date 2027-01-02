# Tools and project reference

Start with the [workspace guide](workspace.md) for the studio controls and the [avatar walkthrough](avatars.md) for examples. Many of the advanced settings below use **Painter → Classic controls** or the **Painter** sidebar in a 3D view. Use the in-workspace popovers for the most common options.

When upgrading, keep your old scenes. Reimport an `.spp` in a new scene for all new source records. Existing 0.2 scenes can load mesh maps for imported sets through the Mesh Maps panel. Newly placed stamps and supported projected color images rebuilt from the embedded mesh have a stored projector. Reimport and rebuild to unpack original mask actions.

## Paint along path

Choose the third tool in the Painter workspace or use **Paint along path** in the Painter sidebar. The [path guide](paths.md) covers surface points, stroke settings, ribbons, mask steps and the distinction between editable Blender curves and exported pixels.

## Import destinations

| Choice | Result |
| --- | --- |
| New mesh | A single triangulated mesh in Painter space, with UV sets, normals and material slots. This mesh has no avatar rig, shape keys or animation. |
| Separate objects | One object per distinct embedded mesh name. Parts sharing the same material use one texture set. |
| Active mesh • matching slots | Keep an existing Blender mesh and armature. Exact material names with saved maps receive new object-level materials. Unmatched and uncached slots stay as they were. Check the UV layout beforehand. This option changes material assignments on the active object. |

**Separate UV tiles** adds a paint canvas for each saved tile on **New mesh**. Click a number in the texture set panel to switch. See [UV tiles](uv-tiles.md) for what can be saved.

**Restore model placement** sets the recorded center and scale on imported objects. The mesh can also carry point color attributes. Use [Model in the project copy dialog](model-edits.md) to include pose edits, original UV maps or vertex color changes.

**Restore polygons** is optional for New mesh and Separate objects. It joins recorded triangles where the importer can trace one valid polygon boundary. Blender may triangulate a face differently for display or baking. Leave the option off for the original triangle layout. Either choice retains polygon and mesh-part IDs for region filling.

If names differ, first import the project as a **New mesh**. Select the existing avatar and the desired material slot. In Object Mode, choose **Assign Painter Set to Slot**. Select the source object and set in the dialog. This uses the current UV map without moving geometry, copying the rig or renaming anything. Confirm that both UV layouts match.

The default makes an independent copy of the working images and layers. Saved caches, source images, mesh maps and imported instructions remain shared as reference data. A live projector handle stays on the original object. Turn on **Share edits with the source** only if both objects should use the same material and canvases. Changes then affect all its users, including during painting. Use **Show previous material** or **Show assigned set** to switch versions. Keep the slot order stable when using these comparisons.

Separate objects and matching slots can keep a copy of the original UV geometry per material as a data block outside the scene. **Replay on recorded mesh** uses it to reconstruct marks made with Painter’s original camera, even on a shifted or posed avatar. Turn it off to use the active mesh. This requires matching UVs. The toggle affects the next reconstruction or recovery.

The default cap is **2048 px per side**. Pick 256 or 512 for a quick inspection, or increase the cap to retain larger maps. Choose the import size before painting. New layer size controls subsequent paint images and masks. Large projects can block the UI while decoding and packing. If automatic normal orientation looks inverted, import again with the other normal setting.

## Layers, masks and objects

- [Color selection](color-selection.md) picks one or more IDs on the model or UV map. Ctrl-click the mask icon beside Layers or open the mask menu. Use the color picker in the effect to revise the selection.
- [Geometry masks](geometry-masks.md) restrict a whole layer or folder to chosen mesh names. Use the cube in the layer row. You can change the names without erasing the paint mask.

- **Paint layer** creates a transparent base-color image. **Fill layer** starts with constant values. Enable any of the eight channels. Click the brush beside a channel to paint it. A constant becomes an image filled with that value. The **X** beside a channel returns it to its constant. On a paint layer the base-color image’s alpha controls coverage for every channel, even if its color contribution is off.
- Choose a color blend mode, adjust hue, saturation and value, or use **Channel strengths** to change individual contributions. **Multiply AO in preview** darkens base color using ambient occlusion. The exported base color stays independent.
- Rename, show, hide and reorder layers. The top layer draws last. Create a folder above the layers you want to group. Select the row below it and use the right arrow to move inside. Left moves a row outside. Click the triangle beside a folder to collapse or expand its children. The usual **X** on a folder ungroups its children. **Discard Folder and Contents** on an imported stack removes every layer still inside it, including hand edits. Duplicate a layer or folder for a separate editable copy.
- Start with a white or black mask. Paint on it, invert it or disable it. For part-specific coverage, add a layer without a mask, enter Edit Mode, select faces on the active material and use **Mask From Selected Faces**. Return to Object Mode to paint.
- In the dedicated workspace use [Polygon Fill](workspace.md#fill-faces-islands-or-loops) to fill a paint layer, material stroke, mask or quick mask. **4** starts the tool. Click or drag on the model or UV canvas. Right-click for settings and the one-shot picker.
- In Object Mode, set **Pick region** to Face, Polygon, UV island, Connected part, Mesh part or Object. Polygon uses the recorded source boundary when available. Mesh part selects geometry from one embedded part of the active texture set. Choose **Add mask**, **Subtract** or **Replace** and click a face on the active material. Shift-click subtracts and Esc cancels. Object includes every face of the active material on this mesh. Connected part follows shared edges by position, even across UV seams. A pick creates an editable mask image. It adds a fill if the stack is empty.
- In the dedicated workspace, select a mask to [edit its effects inline](workspace.md#edit-mask-effects). The top step applies last. The descriptions below follow the Classic panel’s list order.
- **Smart masks** saves an independent mask stack in the current scene. Open the [Masks shelf](workspace.md#reuse-a-smart-mask) or **Mask Layers & Filters → Smart masks**. Use **Create smart mask** to save, **Import .sbmask** to load a preset and click a saved name for actions. The file retains hidden mask steps. A live link becomes an image when saved.
- [Pattern controls](workspace.md#place-a-pattern) adjust generated bases and steps inline. The dedicated UV handles move, rotate and stretch supported patterns. A snapshot filter can be recalculated from its previous inputs by adjusting its settings. Clean generated images stay in one row. Painted or unverified versions get a hidden backup.
- **Mask Layers & Filters** adds paintable images to the base mask, including UV borders, position, noise, wear, stitches and geometric patterns. Choose how each image combines with the result above it. Extra masks apply from top to bottom. A black base needs Add, Screen or Replace to reveal a new pattern. **Paint selected mask** targets one image. **Merge into base mask** flattens the visible masks before the whole-mask invert switch.
- **Link another mask** lets two layers share coverage. Select the destination layer in **Mask Layers & Filters**, then choose a masked source on this material. A link initially multiplies the destination mask by the combined source mask, including inversion. Hiding the source layer keeps the link active. Choose **Go to source** to paint the original or **Make independent** to freeze a copy. Removing the source freezes dependent links. Cycles are rejected.
- **Add live Levels** acts on the combined result of the steps above it in the mask list. Change the input black and white points, gamma and output range. Edits to earlier inputs feed through to the result. **Make Levels paintable** turns that adjustment into an image at the current settings.
- **Add filter** creates a snapshot of the preceding mask steps, including for the separate Levels snapshot option. Use **Edit settings as copy** to change a pattern or recalculate a filter after editing its inputs. The previous step is hidden and a new image takes its place. To revert, turn off the copy and reveal the previous step. Generated base masks have **Edit base pattern as copy**, which keeps the earlier base as a hidden Replace step.
- **Unpack Original Mask** is available on supported masks in newly rebuilt layers and folders. See [editing the original stack](#what-survives-from-painter) below.
- Painting targets one material at a time. On a multi-material mesh the panel selects the active slot’s faces. Use **Exit painting** to restore the prior face selection. Linked mesh instances need single-user mesh data for this selection. Always check the canvas name above the brush controls before painting. Use the Mirror switches for symmetrical painting.
- Masks and paint live in UV space. Overlapping UVs share paint. The current editor expects one 0–1 UV tile. Use the same UV map for display and painting.

## Share a fill color

The chain in **Fill** links a solid fill to another one below it. A single swatch in **Shared** can drive several layers without changing their masks, visibility, roughness or geometry selection. Choose **Detach** in the color popup to make one fill independent. [Read about color anchors and project export](shared-colors.md).

## Pick a color on the model

In Object Mode, set **Pick region → Image color**. Use the saved Base Color, the selected layer’s paint image or a loaded Color ID mesh map. The picker samples the underlying image at the clicked UV, before scene lighting or layer adjustments. It cannot sample a solid swatch. To work from the current mixture of layers, bake a snapshot first.

- **Pick to recolor** creates a new masked fill. Change its base color. The Color blend mode keeps the underlying brightness. Choose Normal for a solid replacement, especially on black or white areas. Color ID picks already use Normal.
- **Add mask**, **Subtract** and **Replace** apply the range to the active layer. Increase **Tolerance** to include more shades. Increase **Feather** for a gentler transition at the edge of the range. Set **Limit** to one face, a UV island or a connected part to protect similar colors elsewhere.
- The result is a paintable mask image. Pick again after changing the settings. Overlapping UVs still share pixels. A source set to Layer image needs a selected layer with actual color pixels.

## Paint several channels in one stroke

1. Click **New material brush layer** in Object Mode. Pick a Draw brush. The new layer starts with Base Color and Roughness enabled. Choose the color and roughness on the layer, then add metallic, height or other channels as needed.
2. Paint white to reveal the material or black to hide it. Gray sets partial coverage. Use **Paint strokes** to return to this canvas. Change the layer’s swatch or surface values at any time. The same strokes update across all enabled channels.
3. On an existing fill, image or decal, **Reveal with strokes** starts empty and **Hide with strokes** starts fully visible. The stroke image multiplies the paint alpha and the layer mask. It leaves both intact. Turn off **Use strokes** to bypass the image. **Exit painting** restores the previous unified brush colors after using the black and white controls.
4. Open **Channel strengths** to adjust each channel’s opacity and blend mode. Try Add on Height for raised or engraved details. For tangent normals choose Whiteout, Reoriented detail or Reverse detail. A new material brush layer defaults to Add for height and Reoriented detail for normals.

Use **View** to inspect a channel or the selected layer’s stroke coverage through an unlit shader. Mask preview takes priority. Height displays zero as mid-gray before display color management. Choose **Material** again before rendering or sharing the scene. The channel view changes the material’s output across its users. Texture export always reads the original channels.

## Paint one channel’s coverage

For example, paint a glossy stripe over a matte sleeve without changing its color.

1. Add a fill. Disable Base Color, enable Roughness and set it low. Give the layer a black mask and paint white where you want the stripe. Every enabled channel on this layer uses the layer mask.
2. To vary one channel independently, click the mask icon beside that channel’s brush. A new grayscale image starts from the color image’s alpha, or white on a solid fill. Paint black to hide part of that channel, white to bring it back. The layer mask and shared material brush coverage still apply.
3. The **Roughness strokes** button returns to that coverage. The ordinary brush beside Roughness edits the value itself. **Stroke coverage** in View shows the selected channel’s separate coverage when present, otherwise the shared material strokes or paint alpha. It excludes the layer mask.
4. Click the unlink icon to drop the separate coverage. The channel will again cover the entire layer footprint. This can reveal a value across the whole texture set on a solid fill.

## Use vector artwork

Choose **Import** from the decals or stencils shelf for an SVG or a PDF-compatible Illustrator file. Choose a page, crop and scope, then reuse the result as a fill, mask, decal, stencil or brush. **Edit vector artwork** on a supported fill creates a copy and hides the earlier paint. Right-click a shelf card to make another version. See [Vector artwork](vector-art.md) for format limits.

## Place a decal or paint through a stencil

For a quick decal, drag a card from **Decals** onto the model or UV tile. Dropping on a 3D surface selects its texture set. Dropping on the UV tile uses a flat image on the active set. You can also click a card and place it with a second click. In Split, clicking a card starts on the model. Use **Import** to add an image to the shelf. Scroll to resize the preview, Shift-scroll to rotate and Ctrl-scroll to set its depth. Click to place it or press Esc. **Reposition as copy** starts a new projection with the original artwork. A committed copy hides the previous layer. The preview is a guide. Check the UV seams and the other side of the mesh after placement.

For a movable brush stencil, click **Stencils** and choose a shape. Hold **S** and drag with the middle mouse button to move it, the left to rotate or the right to resize. Click the stencil name to open its settings, then choose **Position** to work with handles instead. Leave **Tile X** and **Tile Y** off for one copy.

The following instructions use the native panels for additional projection controls.

1. In Object Mode, open **Decals & Stencils**. Select a loaded image or use the folder button to load and pack a PNG or other supported image.
2. Choose **Place color decal**, **Brightness** or **Alpha**. Brightness multiplies intensity by transparency. Alpha uses transparency alone. Use a transparent PNG for a cutout.
3. Hover over the active material. The outline shows the projected area. Scroll for size, Shift-scroll for rotation, click to place, or press Esc to cancel. Adjust **Depth / width** to reduce projection through thin surfaces.
4. A decal becomes a new editable image layer. A stencil creates a new transparent layer with a projected mask. Click **Paint** to brush through it. The mask hides out-of-shape pixels non-destructively, so disabling it can reveal paint outside the stencil.

**Use a movable screen stencil** when you want to brush through an image over the view. Enter Texture Paint, select a Draw brush and choose an image under **Brush Tips**. Under **Stencil fixed to the screen**, click **Brightness** or **Alpha**. A new local brush uses the image as a screen-space [Blender texture mask](https://docs.blender.org/manual/en/5.0/sculpt_paint/brush/texture.html). With Blender’s default keymap, hold Alt and drag with the right mouse button to move it. Add Shift to scale or Ctrl to rotate. The panel also has numeric controls, overlay opacity and **Center and fit**. Paint normally. A stencil stays fixed to the view when the mesh moves. Choose **Restore prior brush** or another brush to stop. The local stencil brush can be reused.

**Reposition a stamp** by selecting its layer in Object Mode and choosing **Edit placement**. Move, rotate and scale the projector box with G, R and S. The box’s local Z axis controls depth. **Apply as copy** projects the original image again and keeps the previous layer hidden as a backup. Hand edits to the reprojected image or stencil mask stay in that backup. **Reset box** returns to the last applied position. **Back to mesh** hides the helper without applying it.

**Limit actual brush strokes** by entering Texture Paint on a layer or channel, then choosing **Clip strokes to selected mask**. This freezes the selected mask, including its extra masks and inversion, in Blender’s native stencil. With a stamp selected you can instead clip to brightness or alpha across the UV square. Black blocks paint, white passes it and gray reduces strength. To refresh the stencil after a change, click the clipping button again. Choose **Restore prior stencil** or **Exit painting** in the sidebar when finished. Leaving Texture Paint through another menu can leave the temporary stencil active.

**Project onto** controls which surfaces receive the stamp. **First surface** checks for blockers between each eligible point and the front of the projector box, including faces assigned to other material slots on this mesh. **Front-facing** lets the stamp through to all faces pointing toward the projector. **Both sides** also includes back faces. A separate object cannot block a decal. Avoid overlapping UVs, which share pixels even if only one surface is painted.

Projection rasterizes onto UVs at placement time using the evaluated mesh. First-surface checks can take longer on large stamps. Apply the decal in the intended pose. Quad-view and nonuniform object scale can affect placement.

## Choose a surface material

The [smart materials](smart-materials.md) shelf adds an entire editable folder. In **Materials → Smart**, choose **Fill** or **Brush**. Click **Smart** again to return to all materials.

Choose **Materials** on the bottom shelf, or **Assets → Materials** in Classic controls. In the sidebar, open **Surface Materials**. Search by name or filter the previews. Choose **Fill** for a complete material, **Brush** to paint one footprint across channels, or **Replace** to change the selected fill while keeping its mask and painted images. Click the name under a preview.

Choose a color, accent, tile count, offset and angle. Adjust relief and roughness variation on the layer. A painted channel overrides its generated detail. The brush beside a generated channel bakes that channel into a packed canvas before you paint. Removing the override discards those edits and shows the procedural pattern again. Duplicate the layer to keep both.

The eighteen built-in surface materials use original patterns created locally with NumPy. The importer can use nine of them to approximate selected UV-mapped materials with exposed parameters in an `.spp`. A preview sphere illustrates the preset under fixed lighting. Your model's UVs, lights and channel choices determine the actual appearance.

## Tile a texture or import a channel

1. In **Decals & Stencils**, choose a loaded image or load one from disk. In Object Mode, choose **Image fill layer**. Pick a destination channel, or choose **Mask on a new fill**.
2. **UV** follows the mesh UVs. Use the U and V tile counts, offsets and rotation to position the texture around the center of the UV tile. Turn off Repeat on either axis for a single placement on that axis. **Triplanar** blends three object-space projections based on triangle normals. It uses the active material’s base geometry and writes an image in the UV layout. Use UV mapping for tangent-space normals.
3. To reuse a packed texture, choose the source component. For example, read the green channel of an occlusion/roughness/metallic map into Roughness, then use red for Ambient Occlusion and blue for Metallic on separate layers. Invert smoothness to obtain roughness. For height, mid-gray represents zero.
4. Use **Edit mapping as copy** to project again from the source. The previous layer is hidden with its hand edits intact. The new image uses **New layer size**. Changes to a fill’s source image or the shape of the object are applied on the next projection.

A regular image fill can carry one mapped destination channel. Paint other channels as usual. Generated pixels outside the image area are empty. Inspect opacity separately when working with images that use their alpha for packed data.

## Paint with a custom brush tip

Use [Particle brushes](particles.md) for live surface effects. For individual `.sppr` files, use **File → Import → Painter Brushes & Materials** or drop them on a 3D or UV view. See [the brush guide](brushes.md) for the differences between imported bitmaps, approximate procedural tips and text.

In the studio, [open the brush inspector](workspace.md#brush-stencil-or-decal) for a test pad, stroke controls and a separate stencil. Use **Save brush** to keep a tip and its settings in the active file. The workflow below covers the sidebar, including images and brush tips read from a project.

1. Switch to **Texture Paint** using a layer, mask or channel button in the Painter sidebar. Pick a Draw brush such as Paint Hard. The **Brush Tips** panel appears in this mode.
2. For your own image, choose a stamp there. **Brightness** uses brightness multiplied by transparency. **Alpha** only uses the transparency channel. A fully opaque grayscale image needs Brightness.
3. To reuse a project brush, select a paint or mask row in **Original Painter Stack**. Look in **Brush Tips** for the recorded shapes, hardness and spacing available for that row. Select one to create and activate a local brush. Reimport the project in 0.5 or later to collect the presets. Embedded pictures need **Pack original layer images** enabled.
4. Adjust spacing, angle, stroke direction and pen pressure on the local brush. **Restore prior brush** returns to the previous brush. The new asset lives in this `.blend` and appears in **Brushes in this file**. Each creation makes a separate copy. To reuse one, choose its name in that list.

The new brush inherits the active Draw brush’s falloff and paint settings. Recorded tips provide an approximate shape, spacing, rotation and pressure switches. The radius and color remain under Blender control. A brush tip follows the cursor, while the stencil controls above restrict where it can paint. You can use both together.

## Work with mesh maps

1. **Mesh maps** defaults to **Color ID only** during project import. Choose a pixel cap to load all supported maps, **Skip mesh maps** to omit them, or **Mesh Maps → Read Mesh Maps From .spp** later for the active texture set. The loader recognizes project-embedded color ID, ambient occlusion, curvature, object normals, position, thickness and tangent normals. It leaves previously loaded entries in place.
2. To make new maps on an existing avatar, choose **Bake Mesh Maps**. Select the maps and resolution. **Color ID** can use vertex colors, the material's viewport color, connected pieces, named parts or UV islands. Object normals and position use Painter’s Y-up axes, relative to the object. Curvature is an estimate from neighboring vertices. Occlusion uses hemisphere rays. Thickness measures distance to the next surface along the inward normal. The last two use faces on the evaluated object across its material slots, up to 1024 px. Large meshes can take time. Use separate UV islands with no overlap for unambiguous results.
3. Select an entry and choose **As mask**. Try Green for vertical position, Convex edges or Concave edges for curvature, or Match color ID for a color region. Adjust threshold, contrast or blur. Existing masks receive another paintable image. With no layer selected, the operator creates a new fill.
4. **New layer** makes an independent copy. Tangent normals and ambient occlusion go to their respective material channels. Other inputs become color images for inspection and editing. Enable **Multiply AO in preview** to see the AO contribution.

## What survives from Painter

A **Saved vector pixels**, **Saved particle pixels** or **Saved material pixels** note means that one layer owned the entire saved channel and Blender copied the resolved pixels to an independent image. You can paint on that copy. It includes the original background. The source effect’s procedural controls remain in the original file. Keep a separate paint layer above it to preserve the source during export.

**Original Painter Stack** lists the source rows. To edit the stack, switch to Object Mode, choose the rebuild size, then click **Rebuild Original Layers** for the active material. The result appears in a folder below any edits. Hide the folder to compare with the saved maps. The reference list and source images stay separate from the editable copies.

On a mesh with multiple imported materials, **Rebuild missing sets** uses the active set’s requested resolution for each missing stack, skips existing rebuilds and returns to the current material slot. **Hide rebuilds** and **Show rebuilds** switch all the rebuilt folders on that object. The controls affect other objects sharing those materials as well.

**Edit recorded paint** by selecting a rebuilt paint layer in Object Mode and clicking **Separate Recorded Paint**. A new folder contains individual stroke images and supported brush values. Reimport older projects to include recorded roughness, height and other material marks. A single value stays editable as a constant. Several values can form an image, and a channel with different marks gets separate coverage. A channel-only eraser can remain in the rebuilt image and prevent separation of that layer. It keeps a copy of the layer mask. The original layer is hidden immediately below. Select a child to change its color, paint more coverage, add other channels or add another mask.

An eraser becomes a folder with an inverted mask that clips earlier marks. To turn the eraser off, disable that folder’s mask. Hiding the folder hides all the earlier marks inside it as well. To restore the previous result, hide the Actions folder and reveal the original layer. This replays the recorded instructions, so hand edits made to the original paint pixels stay on the hidden backup. Reimport in v0.7 or later to retain action boundaries. The operation can skip empty marks and split a multicolor action into several rows. Soft edges may blend differently.

Use **Masks → Import** for [local smart masks](smart-masks.md). For saved projects, the add-on can also estimate a generator directly from the original layer’s recorded controls and embedded mesh maps.

**Edit an original mask** by selecting its rebuilt mask thumbnail. Click **Unpack mask** or open **Effects** to separate individual recorded actions. In Classic, open **Mask Layers & Filters** in Object Mode. Choose **Unpack Original Mask** for consecutive paint operations grouped together. When available, **Separate … paint actions** creates independent paint, eraser and polygon-fill steps instead. A single action can contain many pen strokes. Choose one unpacking mode per mask. The finer option can produce hundreds of images and take considerable time. Try a 256 px rebuild first.

The mask starts with its recorded initial value after unpacking. Use the eye controls to check each step. Separated eraser steps restore the mask’s recorded initial value where they apply. Some original filters become live Levels or inversion. Other effects may be approximated, flattened or skipped. Enable **Before unpacking** to restore the previous base, including any brush edits, with your added masks still applied above that base. Keep a copy of the scene before merging or removing masks.

- Rebuilding reconstructs nested folders, visibility, many scalar and color fills, mask images, UV bitmap fills, selected projected images, polygon fills, brush marks and some 3D paths. It also approximates a subset of material values, mask generators and filters. The info icon flags approximations and omitted inputs. Unsupported layers may be hidden placeholders.
- **Match saved channels** captures the difference between the live rebuilt folder and each available saved map. Run it immediately after rebuilding, before editing. For one channel, select it above the stack and use **Match … only**. The capture adds packed floating-point images to the scene. Large batches over 512 MiB must be split or rebuilt at a smaller size.
- **Saved detail** toggles those corrections together. Use the individual sliders to reduce unwanted traces after editing or hiding a layer. The × removes all corrections. The difference is frozen and cannot recover missing source actions.
- Use **Add baked lighting** on a folder to apply an adjustable diffuse light and reflection to Base Color. You can rotate the light, change its tilt, adjust exposure or fade the effect. Refresh after changing normal or ambient occlusion mesh maps. Without an object-space normal map it uses the mesh. The effect goes into exported Base Color. Turn it off for an unlit texture. The optional folder color adjustment also affects export.
- **Pack original layer images** during import keeps supported bitmap inputs, including some masks, brush images and stencils. Select a source row and use **New layer** for an independent copy or **Use as stamp** for projection. The source image size is capped at 4096 px or the import limit, whichever is smaller.
- Supported UV image fills have **Edit mapping as copy**. For embedded planar color or mask inputs, try **Place at recorded position** to create a new movable box on the active mesh. The original position is approximate and can miss when the mesh is in another coordinate system. On a separately posed avatar, use **Use as stamp** and place it again by hand.
- **Copy solid values to new fill** reuses exposed constants. **Recover marks as new layer** replays supported strokes and clicks without their effects. Both can be used directly above the saved composite.
- Use **Try marks on another set** on a recorded paint row to replay it on a different Painter material on the same object. A successful copy switches to that slot. No hits leaves the source active. Check the result closely. An intersection alone cannot tell whether a mark belongs there.
- Import with **Read unassigned sets** to list stacks with no corresponding material in the embedded scene. Open **Unassigned Texture Sets** and use **Copy Set as Hidden Folder** to try a stack on the active material without replacing any slots. Check that the UVs make sense before enabling it. The original geometry or cached maps may be unavailable.
- Saved anchors contribute snapshots to some rebuilt masks. You can create a live link in Blender. Supported grayscale Levels filters become adjustable when unpacked.
- Recovered marks use pressure and flow where recorded, with approximate spacing, soft round, cone, rectangular and embedded image tips. Symmetry in the UV view uses the 3D reflection matrix to look for a matching surface. Unmatched points are skipped.
- Stroke colors are available as swatches when present. Click **+** beside a swatch to create a fill in that color with a black mask and paint the mask white. This lets you redraw a feature if the recorded stroke missed the embedded geometry.
- Blender’s Text Editor contains a report named **SPP •** followed by the project name. A texture set with no saved maps starts with a fallback color. Rebuild it to see what recorded actions are available.

The importer doesn’t execute compiled Substance graphs. Smart materials, multi-tile masks, projection warping, brush-tip shapes, pressure, anchors, lighting effects and Painter’s channel blend rules can differ or be omitted. Large stacks, multi-tile projects and other file variants may fail or be incomplete. The original rig, animation and shape keys are absent from a new mesh.

## Start a new .spp

Choose **Export ▾ → New project from model (.spp)** or **Ctrl-click Save** on a fresh Painter material. Pick **Editable layers** for individual fills and masks or **Combined appearance** to bake a rebuilt project on the current geometry. This experimental option captures a static snapshot. See [Create a project](new-project.md) for supported inputs and template settings.

## Save a project copy

For supported imported projects **Ctrl-click Save** or choose **Export ▾ → Painter project (.spp)**. Start with **Editable layers**. **Bake edited layers** can capture an advanced blend or replace selected unsupported source edits with fills. **Combined appearance** captures the visible material as one fill. Keep the original project and the editable Blender scene. Read [Save a new Painter project](project-copy.md) before sharing a result. Live verification in Painter is pending.

## Export texture maps

Use **Export** or **Ctrl Shift E** from the Painter workspace. Choose an existing directory and a size. Each set gets a fresh subfolder. Use **All on object** or **Whole project** for a batch. The preview shows the active set first. Use its arrows to inspect other sets. You can also choose just the selected mask. See [Export textures](output-templates.md) for local `.spexp` imports and channel packing.

Choose **Avatar textures** to write five PNGs together. These are base color with straight opacity in alpha, metallic with smoothness in alpha, normal, ambient occlusion and emission. The opacity channel comes from the material. Paint coverage alone does not make a material transparent.

**Padding (px)** extends edge colors into unused pixels to help with seams at lower mip levels. For example, try 8 or 16 px. Zero keeps the full texture unchanged. The border uses the active UV map on every mesh in the scene sharing the material, including hidden objects. It uses the base geometry before modifiers. Overlapping islands still share pixels.

Blender’s Cycles CPU baker evaluates the layer mixer on a temporary UV plane. Base color and emission are sRGB PNGs. Scalar outputs and normals use raw values. Height is a 16-bit PNG with zero at mid-gray. Normal maps are OpenGL by default, with an option to flip green for DirectX. Normal and height export separately. The viewport’s height bump is not included in the normal PNG. All channels clip to the PNG range. Export covers a single UV tile without scene lighting.

## Bake a lighter material for further edits

In Object Mode with a layered material, choose **Bake Editable Snapshot**. Pick a size and optional UV padding. Cycles bakes the eight material channels into packed images on a new material in this slot. Add fresh layers above those images. This can reduce the number of image textures the viewport must display at once. Switch back with **Show previous material** to edit the original stack. Later changes to either version stay on that version. Both materials remain in the scene, so saving can take more space.

Height and normal use floating-point images. The other channels use 8-bit images and clip to their displayable range. A snapshot does not include scene lighting, bump in the normal map, or the preview shader. Source reconstruction controls and the imported mesh maps stay with the original material.
