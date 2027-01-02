# Recolor several layers at once

A **shared color** connects the base colors of solid fill layers within one texture set. Each layer still has its own mask, geometry selection, opacity and other channels. For example, the same trim color can control a jacket’s pockets, embroidery and badge.

## Link a fill

1. Add a fill for the source. Give it a useful name such as **Midnight** and choose a color. The source can be hidden in a folded palette folder.
2. Select a solid fill **above** that source. In the **Fill** controls, click the chain beside **Base color**. Search for the source by name and select it. You can also click the color and choose **Link to fill below**.
3. The first link adds a **Shared** strip above the layers. Click a swatch to see which fills use it. Edit it there to recolor them together. On a short or narrow dock, open the fill’s color picker instead.

| Gesture | Result |
| --- | --- |
| Click a shared swatch | Edit the source color |
| Shift-click a shared swatch | Unfold any parent folders and select the source |
| Right-click a shared swatch | Link the selected fill to it |
| Click the source name under **Fill** | Select the source layer |
| Right-click the source name | Detach this fill and keep its current color |
| Open the fill color and choose **Detach** | Make the same local copy |
| Delete a source | Its linked fills keep their last color |
| Duplicate a group containing both ends | The new group gets independent internal links |

For a one-off variation, detach the fill before changing its color. A linked picker edits the source. Press **Ctrl Z** to undo a link change.

## What travels through the link

The link reads the source’s constant color after the supported color adjustment. The source’s visibility, mask and layer blend have no effect on the link. A linked fill can still have its own adjustment. To keep the link unambiguous, use one independent source below its consumers. Paint images, procedural material detail and folders cannot act as solid swatches. Converting a source to a paint image breaks the live link.

The strip appears only when a link exists. It follows the active texture set. Scroll over the strip if there are more colors than fit. Identically named sources remain distinct.

## Imported colors and project copies

Use **Rebuild** on a freshly imported project to recover supported color links. Older scenes keep the data imported by their version. The reader recognizes a uniform base color, an optional supported perceptive HSL filter, a direct anchor and simple base color references with neutral levels. It leaves complex references, multichannel sources, custom remaps and generated inputs outside the live system.

Use **Save** to keep the links in a `.blend`. **Ctrl-click Save** to [export a new project copy](project-copy.md). **Editable layers** can write supported links using an anchor and references. A new solid source with an adjustment stores the evaluated color. Its sliders stay in Blender. **Bake edited layers** can save otherwise unsupported changes as independent inputs. **Combined appearance** flattens the current result.

Project writing is experimental. The tests reopen new files in Blender, verify references and compare saved images. We have yet to verify opening these files and rendering them in Painter. Keep the original project and the editable Blender file.
