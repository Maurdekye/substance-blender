# Faster imports and brush replay on Windows x64

If you work on large avatar projects on a 64-bit Intel or AMD Windows PC, use the release file ending in **-windows-x64.zip**. The smaller portable ZIP works without a native library. Choose one. Both install the same add-on and produce the same kind of Blender file.

1. Save your current work. When changing packages at the same version, disable the old copy and restart Blender.
2. Use **Edit → Preferences → Add-ons → Install from Disk** and select the intact ZIP.
3. Enable **Painter Project • Avatar Layers** and open a project as usual.

The Windows package contains an optional unsigned native library. Choose the portable ZIP if you prefer Python only, your organization restricts native libraries, or you use a different platform. Windows is the platform exercised by the release tests.

## Image loading

When Painter stores compressed image blocks, the Windows build decodes blocks of at least 64 KiB with a small, local [C reader](../native/spp_lz4.c). This affects texture loading. Time spent creating meshes, reconstructing layers, baking, packing images and drawing the viewport is separate. A project with few saved maps may show little difference.

The loader compares the library to a SHA-256 digest embedded at build time. It uses the library packaged beside the add-on. It falls back to Python if the library is missing, its digest differs or Windows cannot load it. No network service or separate installer is involved. Only run builds you trust. The digest catches accidental mismatches and does not authenticate an unknown distributor.

We imported 17 distinct projects twice in each Blender version on a busy Windows PC with 512 px previews, alternating which build went first. All 214 image buffers matched in both versions.

| Blender | Portable elapsed | Windows x64 elapsed | Portable main-thread CPU | Windows x64 main-thread CPU |
| --- | ---: | ---: | ---: | ---: |
| 5.1.2 | 249.5 s | 133.0 s | 97.7 s | 37.6 s |
| 5.3.1 | 242.3 s | 142.3 s | 96.2 s | 37.6 s |

These are totals for all 17 projects per run, with other tests running. Elapsed time includes waiting on other processes. Main-thread CPU time excludes work done by other threads. Your timing will depend on the CPU, disk cache, project contents and preview size.

## Opening original paint and masks

Both builds reuse brush coordinates and calculate camera hits in batches. Plain UV strokes can go straight onto the image. Position, spacing, pressure and direction are interpolated in the same order. Strokes break when the recorded point misses the model or jumps across UV islands.

For a recorded polygon fill, all triangles selected by one action have the same color. The [UV sampler](../io_scene_spp/fill_raster.py) handles them together in bounded batches and remembers the pixels of small selections. Later actions still draw over earlier ones in the original order. This applies in both packages.

The Windows ZIP also includes an [ordered brush sampler](../native/spp_strokes.c). It accepts up to 256 dabs at a time and writes directly into the temporary Blender-side float array. It handles round, cone, square, rectangular and bitmap tips. The add-on releases the DLL when the replay finishes. An unrecognized procedural tip can still fall back to a round dab. The active Blender brush and the live viewport are independent of this operation.

The [test](../tests/fast_strokes_test.py) checks pressure, breaks, a mirrored camera path and a brush path longer than one projection batch. The Windows check compares 19,945 dabs in 42 synthetic strokes. The optional project test compares every raw replay before the saved-detail correction. Equal results here mean both add-on builds recover the same pixels. They do not establish visual parity with Painter.

At 512 px across 17 projects, we compared raw replay to 0.41 before applying any saved correction. Each run covered 45 texture sets, 158 calls, 133 nonempty buffers and 139,460,608 floating-point components. Both new paths matched the original arrays exactly.

| Blender | 0.41 | Portable | Windows x64 |
| --- | ---: | ---: | ---: |
| 5.1.2 | 52.0 s | 25.8 s | 17.6 s |
| 5.3.1 | 50.3 s | 25.2 s | 17.0 s |

These are main-thread CPU times for stroke and fill replay alone, excluding loading, rebuilding shader nodes, baking and packing. Use the check below to measure the current builds on your own files.

## Build and check

Use a Visual Studio x64 Native Tools prompt with the C compiler available. The second command builds locally from this repository. The third checks the archive members without loading the DLL.

```powershell
python -B package.py
python -B native/package_windows.py dist/substance-blender-0.43.0.zip
python -B native/package_windows.py --verify dist/substance-blender-0.43.0.zip
```

The Windows archive must contain every portable member, one digest in the Python loader and one extra DLL. Compilers and linker versions may produce different binaries. The portable build has no compiler dependency.

To compare both import paths on your own files, put copies under the untracked `samples` folder. Run the following with a ZIP you built yourself. The test unpacks the Windows build in a temporary folder, loads the add-on, exercises overlapping and incomplete compressed blocks, simulates a digest mismatch, then alternates import order for successive projects. It checks mesh counts, compares all loaded image buffers, opens every source stack and compares the raw paint and mask arrays. Include only the ZIP argument for the decoder and brush checks without project files.

```powershell
.\test.ps1 -Script tests/windows_build_test.py -Inputs dist/substance-blender-0.43.0.zip,samples
```

The project tests also compare independent HDF5 reads of exported copies and image data on reimport. These checks run inside Blender and Python. [A separate comparison](project-copy.md) is required to establish the outcome in Painter.
