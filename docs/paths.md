# Paint along a path

A path is a series of points attached to the surface. You can turn the same curve into a seam, a row of studs, a printed word or a line that reveals a material through a mask.

## Stitch a sleeve

1. Pick the sleeve’s texture set, then click a layer thumbnail. Choose the **third tool** on the left rail, **Paint along path**. In a regular 3D view, use the Painter sidebar.
2. On the shelf, choose **Twin stitch**. Click the start and end of the seam on the model. Click between the two points to bend the line around the sleeve. Rotate the view as you work. For a cuff, add points around the other side, then press **C** to close the loop.
3. Drag **Width** in the top strip. Hold **Shift** while dragging a slider for finer control. Click the color or right-click the canvas to change the ink. Press **H** to check the seam without the guides.
4. Press **Enter** or click **Apply**. The seam is now a layer. Give it a name, set its opacity or add a little height using the layer controls.
5. Select it again and click **Edit path** to reshape the seam. **Esc** drops the current changes and brings back the previous stroke. If you painted on the generated image, applying a revision keeps your painted version and adds the revision separately.

To make a cutout or a stripe in a mask, first click the **mask** thumbnail. Draw the same path. **X** swaps reveal and hide. Applying adds a separate step in that mask. Select the step to edit its path later.

## Fit art to the curve

Right-click or press **Space** for settings. You can switch styles, pick another drawing tip, or choose a graphic from **Decals** while a path is open.

| Goal | Settings |
| --- | --- |
| Curve a name across a jacket | Choose **Text**, enter the word and use **Stretch**. **R** reverses the reading direction. Try **Flip across path** for upside-down art. |
| Run a zipper around a hem | Choose **Zipper** with **Auto**. Adjust **Length scale** to change the spacing while keeping full repeats. |
| Print five logos | Choose a graphic from **Decals**, select **Count** and enter 5. Turn on **Mirror tiles** to reverse alternate copies. |
| Keep a graphic’s proportions | Use **Once** for one copy or **Tile** to repeat. Pick the **Start**, **Center** or **End** anchor. The path trims any overhang. |
| Add dots or rivets | Pick a drawing tip under **Brushes**, use **Stamps** and set **Spacing**. **Ribbon** bends the whole image around the curve. |
| Taper a tail | Select its endpoint and lower **Pressure**. Enable **Affect width**, **Affect flow** or both. |
| Avoid picking up nearby folds | Lower **Projection depth**. Add points near folds and tight bends to keep the path on the intended surface. |

**Width** is a fraction of the longest dimension of this texture set on the evaluated mesh. **Projection depth** is measured in multiples of that width. A 3D path can bridge UV seams. Both sides of the seam receive paint in their own UV locations. The 2D view omits the connecting guide where the UVs split.

## Point controls

| Action | Gesture |
| --- | --- |
| Extend at the start or end | Select that endpoint and click the surface. |
| Insert a point | Click the guide between points. |
| Create a corner | Shift-click. Double-click a point or press **V** to change between smooth and corner. |
| Choose several points | Ctrl-click points, Ctrl-drag a box or press **Ctrl A**. Drag a selected point to move the group. |
| Adjust a tangent | Press **T** and drag a handle. Hold **Alt** while dragging to break the link. Hold **Ctrl** to scale both linked handles. Use **Restore automatic tangents** to reset. |
| Open or close | **C** with at least three points. On a new path, click the first point with the last point selected to close. |
| Mirror the stroke | **L** reflects across the object’s local X axis. A matching surface must be in the same texture set. |
| Narrow or widen | **[** or **]** |
| Delete selected points | **Delete** or **Backspace** |
| Undo or redo while editing | **Ctrl Z**, **Ctrl Shift Z** or **Ctrl Y**. Applying the path makes one Blender undo step. |

## What travels with the file

- Save a **.blend** with the add-on enabled to keep the points, source image and style. The material faces and UV layout must still match when you edit the path.
- The experimental **.spp copy** can carry the resulting image or mask through the [project copy workflow](project-copy.md). It does not write a native Painter path. Keep the .blend for revisions.
- Each path occupies one layer or mask step. Use one connected mesh part per path, 2–256 points, the first UV tile (1001) and images up to 4096 px per side. Overlapping UVs share their paint. Very large or dense strokes may require a smaller width, depth or viewport subdivision level.
- **Brush** uses the drawing tip. It does not simulate pressure from a tablet, wet paint or brush dynamics along the path. **Decal** uses image color and transparency, or just the shape on a mask. The overlay is an unlit placement guide. Material lighting, blending and the final pixel grid can change the appearance.
- This implementation follows the concepts in Adobe’s [Path tool overview](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/path-tools/path) and [Ribbon path guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/path-tools/ribbon-tool). It adds UV placement and uses Blender’s **Enter** to confirm and **Esc** to cancel. It does not yet include interior, erase or smudge paths.
