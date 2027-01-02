# Update a model and keep the source layers

An avatar sleeve needs to move a little to clear a glove. With the same vertices and faces, you can include that adjustment in a [project copy](project-copy.md) without rebuilding the whole material.

1. Import as **New mesh** or **Separate objects** in 0.30 or later. Choose **Restore model placement** to put the objects back at the recorded center and scale. Leave it off for the usual centered model. Both settings work with **Restore polygons**.
2. Edit the mesh, adjust a shape key, or pose it using a modifier that keeps the same topology. Save a .blend to keep the editable rig and modifier stack.
3. In the Painter workspace, **Ctrl-click Save**. Choose a **Model** option in the file browser. The separate **Contents** control sets how to write paint layers.
4. Save under a new name. Import that copy in a fresh scene and check silhouettes, seams, normals, projected marks and baked maps.

| Model | Data sent back to the project |
| --- | --- |
| Original mesh | Use the untouched embedded scene. This is the default. |
| Current shape | Include current point positions and object transforms. Retain the original UVs and vertex colors. |
| Shape, UVs and colors | Also update the UV maps and point color attributes that came with the original mesh. |
| Use active UV map | Also put the active Blender UVs in the first source map. Useful if a set was recovered to a separate working layout. |

Model updates include all parts from that import, even if you save layer edits only on the active texture set. The writer changes the original vertex buffers in place **inside the new copy**. Existing surface names, texture set IDs and triangle order remain intact. An import made with **Active mesh • matching slots** has no vertex correspondence.

The writer checks the original file, part assignments, vertex mapping, material slots and face order. New faces, subdivisions, negative-scale winding changes, duplicate parts and split UV values on one original vertex cannot fit those records. Keep the original project and use [New project from model](new-project.md) for a fresh document.

With [Separate UV tiles](uv-tiles.md), edits on the first UV map use the local square of each material. The linked writer puts the tile offset back before comparing or saving the model. Keep the tile slots in the same order.

Source placement means the numbers in the embedded mesh metadata, before normalization. The file may use centimeters, meters or other units. This option does not recover a rig or convert physical units. It changes object scale and location while keeping local coordinates available to the layer reconstruction tools.

> [!IMPORTANT]
> Shape changes can move projections. The add-on does not reproject old strokes or rebake source mesh maps automatically. A changed UV layout can move existing artwork. Keep a .blend and the original project. Native Painter reopening and recalculation still need verification.
