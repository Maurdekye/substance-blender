# Mirror symmetry

To paint matching seams on an avatar, choose the clothing texture set and select a paint layer or mask. Move the pointer over the model and press **L**. On a new mesh you'll see a red plane through local X. Paint one sleeve and check the other. Press **L** again to paint only one sleeve.

## Choose the axes

**Right-click the mirror icon** at the top of the model view, or press **Shift L**. Turn on X, Y or Z. Turning on both X and Y produces up to four marks. The last combination stays with the mesh when you switch symmetry off. Meshes that share Blender mesh data also share these settings.

The center is the mesh's local origin. The mesh can be rotated, translated or scaled. An imported Painter project's local X may point in a different direction from Blender's global X. Check the colored plane before the first stroke.

| Guide | What it tells you |
| --- | --- |
| Plane | Where the mirror splits the model. X is red, Y green and Z blue. |
| Intersection | Where the active mesh touches the plane. Flat faces entirely in the plane are omitted. |
| Mirrored cursor | Where reflected brush centers project onto the screen. The ring shows the intended position. Geometry, facing, material slots and paint masks can still prevent a mark. |
| Hide cursor during stroke | Hide reflected rings while the 3D brush draws. |

These are viewport guides. They do not add geometry or appear in exported maps. Close the settings with **Esc**.

## Where it works

- **3D Texture Paint** uses Blender's mesh mirror switches. Colors, mask painting and material strokes follow the same axes. A flat image brush in the UV view does not mirror the model.
- **Polygon Fill** looks for a corresponding face center on the active texture set in either pane. It skips missing counterparts. Connected pieces and UV islands can extend beyond a single face.
- **Particle brushes** reflect the simulated deposits, then check for matching surfaces. A missing surface can cancel the stroke. Choose fewer axes or turn off symmetry to paint asymmetric pieces.

The mirror switches also affect Blender Texture Paint outside the workspace. Press **L** to turn them off. The .blend retains the selected axes and guide choices. A project copy retains the painted result. It does not transfer the editor's symmetry preferences.

[Adobe's mirror symmetry controls](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/painting/symmetry/mirror-symmetry) describe the reference workflow. This version uses local planes through the origin. Offset planes and radial copies are still separate work. The path tool has its own reflection setting.
