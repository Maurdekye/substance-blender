# Create a Painter project from a Blender model

Choose **Export ▾ → New project from model (.spp)** to capture the current pose, viewport modifiers, UVs and paint. You can begin with a Blender avatar. No earlier .spp, project template or Painter installation is required.

> [!IMPORTANT]
> Save the .blend first. The new file is experimental. We checked it in Blender and with a separate HDF5 reader. Opening, editing and rendering it in Painter itself still need verification.

## Try it on a jacket

1. Select a UV-mapped mesh. In the top bar choose **Painter → Paint selected mesh** to assign a fresh layer stack. If you want to keep an existing Principled shader as the base, skip that step and export the model directly from **File → Export → Substance Painter from Model (.spp)**.
2. On a new stack, open **Smart**, choose **Faded indigo** and paint a detail on its mask. Save a .blend to keep the adjustable effect settings and original rig.
3. **Ctrl-click Save** in the Painter workspace. Leave **Editable layers** selected and save under a new name. Include other selected meshes for a matching jacket and pants, or turn that option off to capture just the active object.
4. Open the new file in a clean Blender scene. Check the visible maps. Use **Rebuild** to inspect the folder, fabric, seam wear and thread. You can change a layer again and [save another project copy](project-copy.md).

When the active material came from a supported .spp, **Ctrl-click Save** keeps the original model and source actions by default. You can [update the shape](model-edits.md) with the same topology. Use **Export ▾ → New project from model (.spp)** for a different topology. This starts a fresh project with new material IDs and no source history.

## Choose what travels

| Option | Result |
| --- | --- |
| Editable layers | A base fill, folders, fills, separate masks and supported blend settings. Generated patterns and paint travel as images. Unsupported blend calculations can include lower layers. |
| Combined appearance | One fill per set, including current visible edits. Use this for a stack rebuilt from an imported project. |
| Model only | A solid base per set using the viewport or Painter base color. Useful for complex shaders or starting over. |
| Resolution | Pick 256 through 4096 px for the saved maps and generated inputs. Layer size uses the set’s painting resolution or 1024 for ordinary Blender materials. |
| Template | Optional. Choose your own local revision 91 .spt for shader resources, environment, editor settings and channel definitions. It must have one untiled default stack and standard color management. Only use trusted templates you are allowed to embed. |

The model is a static snapshot. Material slots that share a material use the same texture set. The active UV map goes first, followed by up to seven other UV maps. The writer stores corner normals, tangents, polygon boundaries, the active color attribute and world placement relative to the model. On reimport, choose **Restore model placement** for the original world coordinates, or leave it off for normalized Painter space. The .blend retains the original scale, origin, shape keys, armature, animation and live modifiers.

For an ordinary Blender material the writer recognizes Principled base color, roughness, metalness, alpha, emission color at strength 1 and tangent-space normals at strength 1. Use direct Image Texture links with default UV coordinates. Separate Color and the image alpha output work for scalar inputs. Extra shader features such as transmission and coat are outside this conversion. A procedural link on a supported channel can require a baked texture or **Model only**.

The built-in setup writes a revision 91 metallic/roughness document with a single UV tile and no proprietary shader library. It cannot reproduce Painter’s shelf or its default lighting. If a set uses multiple UV tiles, use the source-preserving project copy path to keep the other tiles. An export never replaces an existing file.
