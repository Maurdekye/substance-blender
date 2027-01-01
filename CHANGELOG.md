# Release notes

## 0.2.0

- Rebuild editable layers, paint targets, masks and folders from supported source records. Compare the result with the saved composite or capture a base-color correction before editing.
- Load embedded bitmap resources from supported LZ4 and tiled JPEG 2000 inputs. Reuse them as independent layers or stamps.
- Paint and adjust eight channels. Duplicate layers and folders with independent images. Stack several masks per layer and create patterns and filter snapshots.
- Recover more mask strokes, cubic 3D paths, UV borders, some projected bitmaps and exposed material properties. The reconstruction remains approximate.
- Start a blank material on a UV mesh or export maps from the current layer stack using Cycles.
- Reimport the original project in a new scene for the additional source records. Keep old scenes and source files.

## 0.1.0

- Direct project import, saved channel maps, mesh and material matching, painting, masks, decals and stencil projection.
