# Smart materials

A smart material adds a folder of fills and masks to a texture set. You can recolor the fabric, change the thread and turn down the wear separately. The 18 included choices work on a UV mesh with no external library.

## Dress a jacket

1. Select the jacket in **Texture sets**. Choose **Materials → Smart → Fill** at the bottom.
2. Drag **Faded indigo** onto the existing base layer. The new folder sits above that layer and below the details that were already above it. Clicking a card instead uses the current selection.
3. Select **Denim** to set the color and texture scale. Under **Ochre thread**, click the mask and open its steps to adjust the seam. Select **Washed panels** and lower the opacity to keep more of the original blue.
4. Click a folder's eye to compare. One undo immediately after adding a material removes the entire addition. Repeated applications get independent masks and channel images.
5. Save the `.blend`. The material and its generated inputs travel with it.

## Paint only part of a garment

Choose **Brush**, right-click a card or hold **Ctrl** while dropping the material. Paint white to reveal and black to hide. When an imported folder already has a mask, a second stroke canvas gates the result. Click a child mask to work on just that detail.

Drop on the model to choose the texture set under the pointer. Drop on the UV view inside the first tile to apply to the active set. Drop on a layer name to insert above it. Press **Esc** during a drag to cancel. **Replace** works with individual surface fills. To change an entire folder, hide the old one and add another.

## Bring a local library

Choose **Import** beside the shelf tabs, **File → Import → Painter Brushes & Materials** or drop local `.spsm` files on a 3D view, UV view or Painter dock. Multiple files can be selected together. Use the material search for a name or a child layer, such as `thread`. The **Imported** category shows only local cards. The library is saved in the current `.blend` as material assets. Importing the same preset under another filename reuses its existing card.

The reader copies supported parameters, never runs a Substance graph and does not follow resource links. The lit sphere shows a small sample under fixed lighting. Your UV layout, assigned mesh maps and lighting can change the result. Check layer names for notes on estimated blends, local pattern substitutions and omitted filters. Some unsupported rows stay in place with visibility off. Channels beyond the eight supported material channels can be missing. A mask with no usable source may retain its initial black or white value.

## Tune the result

- **Materials → Smart** contains layered choices. Click **Smart** again for the original single-layer tiles and imported fills.
- Open a surface layer's settings to change repeat, direction, contrast and relief. **Pixel camo** and **Woodland** have four dye swatches. A painted image overrides its generated channel.
- The material filter offers **Full-size smart material maps**. Auto reduces generated map size for very large folders. The new paint mask uses the texture set's chosen paint size. If the full-size estimate is too high, the operator asks for a smaller size before it creates any rows.
- Keep a `.blend` for further edits. When exporting a [new .spp copy](project-copy.md), supported folders stay separate and generated channel inputs and masks become images. **Bake edited layers** can preserve more complex blends visually. Opening the resulting file in Painter still needs independent verification.
