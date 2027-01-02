# Limit a layer to mesh parts

The geometry mask selects **where a layer can appear**. A painted mask still controls the detail within that selection. For a jacket, you can keep a badge on one panel, reuse the same selection for seams and paint the lining through the outside.

## Select a panel

1. In the Painter workspace, move over a layer or folder. Click its **cube** on the right.
2. Click a part on the model, on its UVs or in the list. Click again to reverse the choice. In **Split** you can pick in either view and see both update.
3. Use **Shift-click** to keep just one part. **Ctrl-click** includes everything except that part.
4. Choose **Done** or press **Esc** to leave selection mode. Each change applies immediately. Use **Ctrl Z** to undo.

The cube shows how many parts remain when some are excluded. A red zero means the layer is completely hidden. Use **All**, **None** or **Invert** to change the entire selection. The count at the top of the list temporarily bypasses the restriction. **Shift-click** the cube to do the same thing from the stack.

Right-click the cube for the mesh name list. The same list is available from the cube beside the layer in Blender's **Painter** sidebar. In the dialog, use the standard Blender list filter to search. Changes in that dialog apply with **OK**.

## Reuse a selection

Click **Copy**, open a different layer's cube, then click **Paste**. The names in the selection must exist on the receiving mesh. The clipboard belongs to this workspace window. Copying **layer content** or a **paint mask** leaves the target's geometry mask alone. Duplicating an entire layer copies all three independently.

Use the cube on a folder to keep several layers on the same parts. A child's selection can further limit the folder. A child cannot reveal a part its parent excluded.

## Reach the lining

1. On a paint layer or mask, exclude the outer panel, then choose **Done**.
2. Select the paint thumbnail. In Texture Paint the view header shows a small **Hide excluded parts** button with a ring and dot.
3. Turn it on and brush over the exposed lining. Turning it off restores the outer panel. Leaving the paint session restores the earlier face visibility and selection too.

This control works with Blender's Texture Paint brush on a single-user mesh. For a linked avatar, use a separate editable copy. The button controls what the native brush can hit. Background effects, paths, polygon selections and decals have their own projection logic. The geometry mask still clips the visible result of the layer.

## What survives a save

- An editable `.blend` stores the part names, chosen exceptions and the mask image. Importing a project for editing keeps the saved texture appearance until you rebuild original layers. Open **Source** to see the available reconstruction controls.
- [Project copies](project-copy.md) can retain or change mesh-name masks on single-tile sets. Use the original embedded mesh names. A mesh rule and a restriction to tile 1001 would compete for the same field. For multi-tile edits use **Combined appearance** and check the output carefully. Native Painter verification is pending.
- A Blender mesh with no recorded names uses connected regions as parts. The add-on cannot identify which disconnected regions were originally separate objects. Recheck after changing UVs or joining or splitting the mesh.
- The visible result uses a UV image. Stacked or mirrored islands sharing the same pixels cannot carry independent material values. Very small islands can disappear at a low working resolution. Select a higher resolution before making the mask or use separate UVs.

See [Adobe's geometry mask description](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/layer-stack/geometry-mask) for the original mesh and UV tile workflow.
