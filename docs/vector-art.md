# Vector artwork

Use a badge on a jacket, change its crop and reuse the same silhouette as a brush. The .blend keeps the original paths inside a packed source image. You can return to the artwork after moving or removing the source file.

## Place a decal

1. Open a textured mesh in the Painter workspace. In the **Decals** shelf, choose **Import** and pick an SVG or PDF-compatible Illustrator file. You can also drag a file onto the model or UV view and choose **Painter Vector Artwork** if Blender offers several importers.
2. Choose **Decal**. Check the preview, choose an artboard for a multi-page AI and leave **Start placing now** enabled.
3. Click **Apply**. Position the decal over the model, use the wheel to change size and Shift + wheel to rotate. Click to place. To reuse it, drag the card from the shelf.
4. Right-click the card to make another version. For example, open **Scope**, hide the background and switch to **Brush**. Choose **Alpha** for the silhouette or **Brightness** to include light and dark detail. A new brush appears on the shelf.

## Create a fill or stencil

| Choice | Result |
| --- | --- |
| Fill | A color layer using the UV layout. Keep the packed input and an independent paint canvas. |
| Mask | A new fill with the vector shape as its mask. Change the layer color to tint it. |
| Decal | A colored stamp for placement on the model or in UV space. |
| Stencil | A brush stencil. Hold **S** to position it over the model. |
| Brush | A saved stamp that uses the current brush color. |

For a fill, choose **Edit vector artwork** in the layer properties. Apply the edit to create a copy. The old layer stays hidden so hand-painted details are still available. To change scale, rotation or projection separately, use **Edit mapping as copy** in the Painter sidebar. A previously stamped decal or painted stroke keeps its existing pixels.

## Choose what to render

- **Artboard** selects an Illustrator page in document order. The number refers to its position in the file. A project can provide a name for each page.
- **Auto** uses the current texture set size for fills, masks and decals and 512 px for brush tips and stencils. **Asset** reads the original page dimensions. **Custom** takes a width and height. The maximum dimension is 4096 px, or 2048 for brushes and stencils.
- **Asset bounds** uses the document rectangle. **Square aspect ratio** expands the short dimension equally on both sides. It preserves proportions on a square canvas and can reveal art outside the page. Turn it off when the page should fill the whole image.
- **Custom area** takes top left and bottom right in page coordinates. The origin is at the top left. You can crop inside the page or use negative values to include a margin.
- **Scope** lists the paths in drawing order. Uncheck elements to exclude them. Search larger drawings by name. **Include hidden** reveals hidden SVG shapes for selection.

## What travels

- A supported embedded vector input in a .spp can be used from the shelf. **Rebuild** gives a compatible UV color fill a paint canvas and editing controls. The saved composite stays available for comparison.
- The .blend keeps source data, path visibility, crop, selected page, paint, and any hidden earlier versions. Editing is local to the packed copy. Import a changed disk file again to create another asset.
- An untouched project copy preserves existing vector data. New vector layers use bitmap fills and masks by default in an [experimental .spp copy](project-copy.md). Keep the .blend to retain all settings. Opening and rendering a saved copy in Painter itself still need verification.

## Save an editable vector fill

1. Apply artwork as **Fill** with **Auto** resolution. Choose the paths to include and adjust the crop if needed.
2. Make brush edits on a separate paint layer. A stroke directly on the vector fill turns that copy into an image at export.
3. Save the .blend. **Ctrl-click Save**, choose **Editable layers** and enable **Vector fills**. You can also use it on a [new project from a Blender model](new-project.md).
4. Save under a new name. The status message counts new eligible fills saved as paths and as pixels. Open the copy in a clean scene and choose **Rebuild**. On a vector color fill you can edit the crop and select paths again.

The option targets project revisions 82 and 91. It checks layer pixels against the source raster before choosing paths. Plain UV color fills with default mapping and no paint, material generator or color adjustment are eligible. Masks, transformed mappings, individual stamps and other revisions use rendered images. Combined appearance always bakes an image.

When a project contains the same Illustrator resource with named pages, a new layer can point to a different page of that resource. Otherwise the writer builds a self-contained SVG from the selected paths, colors, simple clips and gradients. The generated file stores fine line segments for curves. It omits names, external references, unselected shapes and document metadata. Geometry outside the crop can remain in included paths. A project copy also retains the original resources and any hidden earlier layers.

The vector record layout was observed in revision 82 and adapted to the wider channel flags of revision 91. Vector export is experimental and off by default. Use bitmap output if exact results matter more than editing the paths.

## Format limits

SVG support includes common paths, straight segments, curves, arcs, polygons, circles, rectangles, affine transforms, local symbols, simple class styles, solid colors, linear and radial gradients, and basic clips. Illustrator support reads PDF-compatible page paths, color, stroke and simple clipping instructions. Expand text, live effects and linked graphics to outlines first. Private Illustrator objects, complex blending, embedded bitmaps and some gradients, clips and styles can be omitted or approximated. Review the preview before applying.

Use local UTF-8 SVG or PDF-compatible .ai files up to 12 MiB. Large or complex drawings are limited to keep Blender responsive. The reader never follows external references or loads fonts and scripts.

The controls follow Adobe’s [Vector graphic workflow](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/vector-graphic-svg). The add-on uses an independent renderer. Edge coverage and color management can differ.
