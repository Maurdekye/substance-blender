# Paint separate UV tiles

A jacket can share a material across several UV squares, with the sleeves on tile 1002 and the body on 1001. Separate the tiles to keep each square on its own paint canvas.

1. Choose **File → Import → Substance Painter Project (.spp)**, select **New mesh** and enable **Separate UV tiles**. Start with **Saved maps** and a modest map size to check the layout.
2. Select a numbered button above the texture sets. The model keeps its geometry. Blender assigns the faces on each tile to a separate material slot and displays their UVs in the local 0–1 square.
3. Paint, add layers or work on a mask. Switch tiles using the numbered strip or Ctrl+Alt+right-click a face. Each tile remembers its own layer stack. The strip also works with the texture set list collapsed.
4. Save a .blend to keep the editable Blender setup. Use **Export → Textures** with a [template](output-templates.md) such as `$textureSet_BaseColor(.$udim)` for filenames like `Jacket_BaseColor.1002.png`. Each canvas gets its own output folder.

## Save changes to a project copy

Use **Export → Painter project (.spp)** for a new copy based on the original. Turn off **All imported texture sets** to save only the current tile's layer edits. Model edits, if enabled, apply across the linked mesh. The writer adds each tile's offset back to the first UV map.

- **Editable layers** restricts each new layer to its tile. You can change an original layer confined to that tile. A row that affects multiple tiles can require **Combined appearance**.
- **Combined appearance** keeps the original stack grouped underneath the new results. Unselected tiles continue to use the original stack.
- To revert to the original coordinates for use outside the add-on, keep the source mesh or use a linked project copy. **New project from model** creates ordinary sets from the current Blender slots.

## Limits

- The split requires a complete set of recognized saved map groups and faces that fit inside individual tiles. It is available for **New mesh**. Without separation, a multi-tile set uses its origin image and may show repeats on other tiles.
- The naming convention for tile groups is inferred. One reference project contained 1001, 1002, 1011 and 1012. Tests for further coordinates use synthetic files, including a grid with missing intermediate tiles. Inspect the colors on first import.
- Each brush stroke affects one canvas. Paths and stencils do not span multiple tiles in a single stroke. Use **Bake Mesh Maps** for additional tile-local maps. Reconstructed masks, source projections and shared generators can differ from Painter.
- Changing slot order, moving a face to another tile or introducing a new UV seam can break the linked mesh correspondence. Keep the .blend and the original project. The exported copies still need verification in native Painter.
