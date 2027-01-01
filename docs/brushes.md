# Brushes and lettering

## Find a brush

Open the Painter workspace, select a paint layer or mask, and click **Brushes**. The shelf comes with 44 original tips and [19 particle effects](particles.md).

- Click **All brushes** and start typing. You can also right-click the **Brushes** tab. Try `avatar`, `hair`, `stitch`, `metal` or `grunge`.
- Choose **Built-in**, **Particles**, **Imported** or **Saved** to narrow the results. A search applies inside that group. Press Enter to finish typing, then move back onto the shelf. Click the × beside the search to return to all brushes.
- Click a card to paint. Drag a tip onto a specific layer or mask to switch targets. Right-click the canvas for the brush inspector and draw on its test pad. Save a variation with **Save brush**.
- If the shelf is narrow, some actions appear as icons. **File → Import** and the **Painter** sidebar remain available.

For clean seams, try **Puckered seam**, **Overlock** or **Zipper**. For face details, try **Eyelashes**, **Freckles** or **Glitter**. Use a wider brush or increase the layer resolution when a thin line disappears at high zoom. A stroke feature narrower than one texture pixel can miss the pixel centers.

## Bring in local presets

1. On **Brushes** or **Materials**, click **Import** and select one or more `.sppr` files. You can also drop the files onto a 3D or image view, or choose **File → Import → Painter Brushes**.
2. Choose a maximum tip size. **256 px** is useful for a large library. For close-up detail try **512 px** or **1024 px**. The batch limit is 512 files. At 512 px import up to 128 new tips at a time, or 32 at 1024 px.
3. A single brush activates immediately if you have a Painter material. Turn off **Select a single brush after import** to keep your current tool. A batch opens the **Imported** group and leaves the canvas untouched. Read the status message for skipped files.
4. Fill tools appear in **Materials → Imported**. Click a card to add a material or Ctrl-click for a masked material. If a batch only contains fills, the Materials shelf opens automatically.
5. Save the `.blend`. The brushes and their tip textures live inside that scene. Importing the same preset at the same resolution reuses its local asset. Save a named variation before experimenting.

The shelf uses your local filenames for labels. It never downloads a referenced library. Only open files you trust. Presets from installed commercial libraries are not included.

## Make lettering

Click **Text** on the Brushes, Decals or Stencils shelf. Type a name, number or short message. Type `\n` to start a new line. With several lines you can adjust spacing and alignment. Choose a use and click **Create**.

| Use | Result |
| --- | --- |
| Decal | A transparent image in the chosen color. Leave **Start placing now** on to place it on the model. Turn it off to keep it on the shelf for later. |
| Stencil | A mask you paint through. Hold **S** to reposition it. The current drawing color supplies the ink. |
| Brush | A reusable text stamp. Click once for one mark or adjust the brush spacing for a repeated inscription. |

Right-click a text card to make a new version. Existing strokes and decals keep the old lettering. Blender’s default font is used. The text dialog can show a live preview with Blender 5.3. The maximum length is 256 characters across eight lines. For a custom typeface, import your own transparent image.

## What transfers

| Preset data | Blender behavior |
| --- | --- |
| Embedded bitmap | Decoded locally into a grayscale tip. Blender stores the working mask at 8-bit precision. Resolution and sampling can change fine detail. |
| Procedural alpha | A supported identifier and selected parameters drive an original approximation. The add-on does not execute Substance graphs. |
| Draw, Smudge | Local Texture Paint brushes. Size starts from an estimated pixel radius. Spacing, rotation, path following, angle and position variation, and pressure switches become Blender controls. |
| Flow and opacity | Combined into brush strength for native painting. Pressure minima, separate per-stroke opacity, size and flow variation, culling and surface alignment can differ. |
| Surface or ribbon | A paintable stamp. Ribbon patches repeat along strokes. For editable control points, use [Paint along path](paths.md). Imported ribbon parameters and material outputs can differ. Text ribbons become upright text stamps. |
| Colors, effects and material channels | Select your own colors or a [material brush](reference.md#paint-several-channels-in-one-stroke). Preset-specific material graphs, source stencils and channel overrides are not reproduced. |
| Particle effects | Known families use an independent [surface simulation](particles.md) in the Painter workspace. A static brush tip is available outside it. |
| Fill actions | Uniform inputs and supported UV surface details become local materials. Referenced textures, arbitrary projections and external graphs are outside this reader. |
| Unknown tools | Skipped with a reason. A skipped file never substitutes a generic tip. |

For the original workflows, see Adobe’s [brush controls](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/paint-tools/paint-brush), [ribbon paths](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/path-tools/ribbon-tool) and [text resources](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/text-resource). See [test instructions](testing.md#test-a-brush-library) to check a local brush folder.
