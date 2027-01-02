# Particle brushes

Use **Particles** in the Painter workspace to paint fur, weathering or cracks across a surface. The brush follows the active texture set and can cross a UV seam. Each gesture produces a single undoable image edit.

## Paint a tuft of fur

1. Select a paint layer. Choose the fourth tool on the left, **Particle brushes**. You can also open **Brushes → All brushes → Particles** and click a card.
2. Pick **Fur strands**. Start with a warm color a little brighter than the base. Reduce **Size** until one tuft is the width you want.
3. Click and hold on the model. Watch the fibers grow. Drag along the direction you want the fur to follow. Release to commit. Press **Esc** during the stroke to cancel it.
4. To paint matching cuffs or ears, turn on **Mirror X** with **L**. Both sides need matching surfaces on the same texture set across the object’s local X axis.
5. **X** switches between painting and erasing on a transparent layer. On a mask it reverses the grayscale. **Esc** while idle closes the tool. Use Blender’s Undo and Redo to revisit strokes.

## Weather a material

Ctrl-click a material to add it behind a black mask. With the mask selected, try **Drips** or **Runoff** near the top of a surface. Use white to reveal the material and black to cut it back. Select a mask paint step to keep the marks separate from the base mask. A quick mask or frozen paint limit constrains the affected area.

**F1** opens the model and UV view together. Both views use the same surface simulation, so turning the camera does not change gravity. Try a negative value to make trails rise. Use **Wind X** and **Wind Y** to push them sideways. On a flat upward-facing area, try a little wind if gravity points straight into the surface.

| Try this | For |
| --- | --- |
| Drips, Heavy wash, Oil trails, Runoff | Liquid marks with different widths, branching and pooling |
| Rain, Windblown dust, Puddles | Broad speckling and accumulation |
| Fur strands, Ink splatter, Diffusion | Hair, scattered drops and a soft bloom |
| Cracks, Shattered glass, Veins, Lightning, Impact | Angular or branching detail |
| Scorch, Lichen, Fine vines, Filigree | Rough edges and growing or curling motifs |

## Adjust a stroke

Right-click on the canvas to open **Particle Brush**. Drag a value in the top strip or dock for quick changes. Hold Shift while adjusting a slider for finer changes.

- **Size** scales the entire effect. **Trail width** changes the deposit on its own. **Travel** controls how far particles can move. **Spread** distributes their starting positions.
- **Density** controls the number of particles per emission. **Flow**, **Softness** and **Taper** shape the mark. **Use pen pressure** changes trail thickness on a tablet.
- **Turbulence** bends trajectories. **Preview speed** controls how quickly the mark appears while you hold the button. Releasing early still applies the complete mark.
- Turn off **Vary each stroke** to reuse the seed. Click **New seed** to try a different arrangement. A repeated click on the same triangle with the same settings reproduces the same shape. Repeating a drag by hand can change its direction and spacing.

## Local files and limits

Import a supported [tool preset](brushes.md#bring-in-local-presets) from your own library. Known emitter and receiver combinations select a local simulation. Selected numeric values influence the mark. The preset stores these starting values and a static stamp in the .blend. Use the Painter workspace for live particles. Outside it, the Blender brush uses the stamp.

These are independent approximations. The add-on reads no external particle programs and cannot reproduce a proprietary simulation exactly. The 3D preview uses a reduced-resolution coverage image. The final stroke renders at the target resolution up to 4096 px per side. A live screen stencil is not sampled. Use a mask to limit the result.

The tool paints on the active canvas, including one [separated UV tile](uv-tiles.md) at a time. Disconnected parts do not share a trail. Overlapping UVs still share image pixels. For dense meshes or very large effects, use shorter strokes or reduce density. Keep an editable .blend. Image edits on supported layers and masks can travel through [experimental project copies](project-copy.md). The .spp does not acquire a replayable particle program.
