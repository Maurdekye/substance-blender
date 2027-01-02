# Export textures

Press **Ctrl Shift E** in the Painter workspace or click **Export**. You can keep your paint tool active. Pick a folder, review the file list and click **Export** or press **Enter**. Press **Esc** to return to the same canvas. Each texture set gets a new subfolder. If the name is in use the exporter adds a number.

## A first export for an avatar

1. Choose **Avatar textures**. Pick **All on object** for an avatar with multiple slots. **Whole project** also finds Painter materials on other objects from the same import. Use the arrows on the right to preview another set.
2. Choose **Per set** to use each material’s working size, or select one resolution from 256 to 4096 px. Set padding to 8 or 16 pixels to extend colors beyond the UV seams. Zero leaves the pixels outside each island unchanged.
3. Check the names, bit depths and source channels on the right. The avatar template writes base color with straight opacity, a normal map, emission, ambient occlusion and metallic with smoothness in alpha. Use **DirectX normals** if the target expects an inverted green channel.
4. Open the maps in the destination shader. Use sRGB for color and emission and data or non-color for the other maps. Check the normal direction and opacity. A translucent stroke blends with the layer below. The material's opacity input controls exported transparency.

For engines that expect three scalar channels in one map, choose **Occlusion / Roughness / Metallic**. To export only a mask, select a masked layer and choose **Selected mask**.

## Use a Painter output template

Click the arrow beside **Export** and choose **Import output templates (.spexp)**. Multi-select local files and open them. Inside the export window, the **Import** icon does the same job. Choose **My templates** to search the templates stored in the current scene. The original files can stay on your machine. The scene retains their output settings.

The add-on [reads output templates](format.md#texture-output-templates) as data. It handles naming, slot assignments and PNG settings. For the corresponding Painter concepts, see [Adobe’s output template guide](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/getting-started/export/export-window/output-templates).

## Change the packing

- Click **Duplicate** to turn an existing template into an editable copy. **+** starts a new template. Use the pencil to name it.
- Expand **Edit packing**. Select an output row to change its name, format, slot layout or sources. Clear its checkbox to omit it. Each map can be gray, RGB, RGB plus alpha, or three or four independent channels.
- For example, select **R + G + B + A**. Put metallic in red, mixed AO in green, white in blue and glossiness in alpha. For a single color component choose its letter. **Gray** uses luminance for an RGB source.
- Set the file type to **From template** to keep each map’s bit depth. A global 8-bit, dithered 8-bit or 16-bit PNG setting overrides the individual map settings for this render.
- Review any **Needs** messages. A missing input prevents the batch from starting. Choose another source, assign an image to the selected set, or enable **Skip incomplete**. That option skips the entire affected map. Nothing gets written if every map is incomplete.
- Save the scene to keep all templates, including maps that are turned off. To write the enabled maps to a new experimental `.spexp`, use the **Export** icon beside the template name. The local selected mask and constant white have no known equivalent in that file format. Choose another source for those slots before saving a template. The existing file is never overwritten.

## Names and source data

| Token | Value |
| --- | --- |
| `$textureSet` | Material or texture set name |
| `$mesh` | Active mesh object name in Blender |
| `$project` | Source project basename, then the saved Blender scene name if the project is unavailable |
| `$udim` | Tile number on a [separated set](uv-tiles.md), otherwise 1001 |
| `$colorSpace` | sRGB for complete ordered color triples, Raw otherwise |

For example, `Clothes/$textureSet_Color(_$colorSpace)(.$udim)` can produce `Clothes/Jacket_Color.png`. **Color suffix** includes the optional color space. An optional tile suffix is included for multi-tile sets. A separated set keeps its original name in `$textureSet`. For example, `Jacket_Color.1011.png` uses the saved tile above 1001. The file list shows the result. Absolute paths, parent traversal and ambiguous names stop export.

Converted outputs use Blender approximations. **Mix baked AO and normals** multiplies available mesh AO with the AO channel and reorients the painted tangent normal over a baked normal. Turn it off if your input already contains this detail. OpenGL and DirectX differ in green direction. Height remains separate from the normal map. Glossiness uses one minus roughness. Diffuse and specular use linear base color and metalness. Legacy conversions, dithering and color management can differ from Painter.

The importer can retain additional saved input channels, including anisotropy and scattering, as images for export. These are snapshots. The eight main channels use the editable layer stack. Mesh maps load when a mesh map size is selected on import or when you request them later. Extra inputs and mesh maps accept a local image in the packing editor. Images assigned there are packed into the material for texture export. They do not replace project resources when saving an `.spp`.

Exported PNGs and template files have been checked in Blender. Loading the new template files in Painter is unverified.
