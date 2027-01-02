# Pick a material

To paint a new seam with the same color and sheen as a cuff, press **P**, enable **Color** and **Rough**, then click the cuff. Paint the seam. Changing the light or looking at a highlight does not change the sampled color.

## Controls

| Action | Result |
| --- | --- |
| **P** or the eyedropper | Start with the selected layer’s enabled channels. If there is no material layer, use the saved maps or Base Color. |
| **Shift P** | Start with all eight channels. Missing maps use the layer stack’s defaults. |
| Hover the model | Preview the unlit values on the closest visible surface. A different texture set can supply a material without switching the destination. |
| Hover the UV view | Sample the active texture set inside its UV square. Unpin the image first. |
| Click a channel or press **1–8** | Toggle Base Color, Roughness, Metallic, Height, Emission, Opacity, Normal or Ambient Occlusion, in order. Keep at least one enabled. |
| **A** | Switch between all channels and the current layer’s selection. |
| Click the surface | Use the current sample for painting. The click itself leaves no mark. |
| **Esc** or right-click | Cancel. |

## Where the sample goes

- **Base Color only on a paint canvas** changes the brush ink. The next stroke goes onto the same canvas.
- **Several channels, a material fill or a single non-color channel** use a material stroke layer above the selection. Paint white to reveal the sampled material or black to erase. A different sample can reuse an empty canvas. Once you have painted, another material gets its own layer to keep the old strokes editable. Use **Channels** to change an entire layer later. To set up the next stroke instead, open the [Material tab](material-brush.md).
- **Masks and individual coverage targets** sample a shade of gray from the active texture set. A soloed base mask samples the combined mask result. Otherwise the picker reads the active paint image. This also works on a quick mask.

## What gets sampled

The picker evaluates the add-on’s live UV preview at the hit point. It includes visible layers, blend modes, material strokes and masks. A display transform, viewport lighting, an overlay or a brush cursor cannot tint the sample. A normal is the encoded tangent-space texture, so seams and changes of tangent frame can change the appearance of a stroke. Signed height is copied as an absolute value. Values are limited to the layer property ranges.

The picker reads the current Blender stack. Unsupported imported effects and approximation errors in a rebuilt stack also affect the sample. Keep the .blend for the editable strokes. On [project export](project-copy.md), shared coverage becomes a mask on the saved material layer.

Adobe documents the [temporary Material Picker](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/paint-tools/tool-list) and [P shortcut](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/settings/shortcuts). The channel strip and Shift P are local workspace controls.
