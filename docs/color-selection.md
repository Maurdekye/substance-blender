# Color Selection

Use a single mask to change matching details across the model. For example, select the trim on a jacket, add the matching cuffs in the UV view, then change both with one fill.

## Pick on the model

1. Choose the texture set and select a layer or folder. Add a fill above the original material to recolor it.
2. **Ctrl-click the mask icon** beside Layers. You can also choose **Add mask with color selection** from the mask menu. If the layer already has a mask, use the eyedropper in its effects row.
3. Click one ID to finish. To choose several, **Shift-click** to add and **Ctrl-click** to remove colors. The model and unpinned UV view share a selection. Press **Backspace** to remove the last swatch, **Enter** to apply or **Esc** to cancel.
4. Click **Pick colors** to extend the same selection. Click a swatch to remove it. Open the effect settings for the full list of up to 32 colors. **Solo mask** shows the result alongside any other mask effects.

The picker reads the ID image before lighting and display transforms. It can select a part behind another surface in the UV view if the two have distinct UVs. Repeated UVs share pixels. Only the first UV tile on the active set is used for new ID bakes.

## Control the edge

- **Tolerance** includes increasingly distant colors. At zero it selects the exact 8-bit swatch.
- **Hardness** controls how abruptly the match falls off near the tolerance limit.
- **Output** sets the value written to matching pixels. **Background** selects black, gray, white or transparent elsewhere. Transparent preserves the earlier mask in unmatched areas.
- **Opacity**, **Blend** and **Invert** work with the other steps. A new layer mask starts on black. On an existing mask, check the blend mode if you want to add a region instead of intersecting it.

Add a **Paint** effect above the selection for hand corrections. **Make paintable** converts the selection itself into a regular image step and removes its live color controls.

## Choose the ID source

On .spp import, **Mesh maps → Color ID only** loads supported embedded IDs at the import cap, up to 4096 pixels per side. **Skip mesh maps** leaves them out. In the Mesh Maps panel, select an ID map before starting a new selection. Otherwise the picker uses the last available ID map. An existing effect keeps its own source when you switch maps.

With no ID image the picker bakes one automatically on the selected object. It tries varying vertex colors, then separate parts, then UV islands. Canceling the picker discards its temporary bake.

For manual control, enter Object Mode and open **Mesh Maps → Bake Mesh Maps**. Enable **Color ID** and choose the source.

| Source | How it assigns colors |
| --- | --- |
| Vertex color | Interpolates the active point or corner attribute. Gradients can require higher tolerance. |
| Material color | Uses the material's viewport diffuse color across the active slot. |
| Mesh parts | Uses saved part labels, falling back to connected pieces. |
| Connected pieces | Uses connected surfaces even when a UV seam crosses them. |
| UV islands | Splits along seams in the active UV map. |

Generated regions can use hue shifts, reproducible random colors or grayscale. Grayscale supports up to 256 regions. With more than 1,530 regions, Hue uses the random palette for distinct colors. Try **Random** and zero tolerance for densely packed islands.

## Save and transfer

Keep the .blend for editable swatches, the packed source image and all adjustments. A layered .spp copy carries the combined mask as pixels. The add-on does not write a native Color Selection effect. Reopen the exported project in a new scene to check it before sharing.

The controls follow Adobe's [Color Selection parameters](https://experienceleague.adobe.com/en/docs/substance-3d-dev/painter-python/api/substancepainter-package/layerstack-module/layers-and-effects/colorselection), [mesh map settings](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/baking/mesh-map-settings) and [layer stack](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/layer-stack). The add-on compares encoded RGB distance to the nearest swatch, normalizes the full cube diagonal to 1 and uses a smooth falloff inside the threshold. This is an approximation. Generated colors and edge pixels can differ from Painter.
