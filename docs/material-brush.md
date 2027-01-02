# Paint a material

For a stitched jacket, paint a rough thread color and a low raised seam at the same time. Keep the thread material for use on both sleeves.

1. Add a paint layer or choose a paintable layer in the **Painter** workspace. Right-click over the model or the UV view and choose **Material**. You can also use **Material** below the layer stack when there’s room.
2. Choose the **Color** swatch. Enable **Rough** and **Height** with their switches. Try roughness **0.78** and height **+0.08**.
3. Choose **Pin**. Close the brush panel with **Esc**, choose a tip and paint. You can also paint next to the panel while it is open.
4. Switch texture sets. Open **Material** and click the same pinned sphere to use that combination again.

## Change the next stroke

| Control | Action |
| --- | --- |
| Material sphere in the top bar | Open or close the panel. The small dot shows the coverage value. Right-click the sphere to change that value. |
| Channel switch | Include or omit that channel. At least one stays enabled. |
| Shift-click a switch | Use only that channel. |
| Drag a number | Adjust the next stroke. Hold Shift for fine adjustments. Esc cancels a drag. |
| Right-click a number | Type the value. Height ranges from −1 to +1. Other values range from 0 to 1. |
| Color, Glow or Normal | Open the color picker or edit the three encoded normal components. |
| Pick | [Copy a material from the model or UV](material-picker.md). |
| All or Color only | Paint all eight channels or Base Color alone. |
| Pin or an empty slot | Add the current combination to this scene. |
| Click a pinned material | Use those values and channel switches. |
| Shift-click or right-click a pin | Replace it with the current material or remove it. |

A swatch records the active channel values. You can use a different brush, stencil or tip with it. Pins are saved in the .blend. There are six slots per scene.

## What happens to earlier paint

A color-only brush can draw directly on a Base Color canvas. For several channels, the add-on creates a material stroke layer and paints a shared grayscale footprint. White reveals the material. Black conceals it. A layer mask remains independent.

Changing brush values before painting usually reuses the blank canvas. After painting, a new material gets a separate layer so the previous marks keep their appearance. To change all marks on a layer together, select the layer and open **Channels** or **More**.

The shaded ball is a small preview. The stroke pad shows the tip and Base Color. Lighting, height, normals and opacity on your mesh can look different. The mask view stays grayscale until you choose **Return to material**. For project copies the stroke footprint travels as a mask. Keep the .blend for the original editable layer and its pins.
