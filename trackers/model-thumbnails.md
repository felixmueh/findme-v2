# Plan: index-time thumbnails for 3D models (STL / OBJ / .blend)

Status: researched and prototyped, not shipped. Nothing in the findme-v2 repo was
changed. Prototype code, samples and renders live next to this file in
`/tmp/claude-1000/s/986267530978/scratchpad/model-thumbs/`.

## Recommendation

Render model thumbnails with a **small numpy + Pillow software rasterizer**
(`raster.py` in this directory, about 250 lines). It runs in-process inside the
existing thumbnail worker threads and needs **no new Python or apt
dependencies**: numpy and Pillow are already in `pyproject.toml`. It needs no
Docker change, no GL/EGL driver and no device selection.

- Look: matches `frontend/src/lib/model-viewer.ts`. It uses flat per-face
  shading (STLLoader and OBJLoader give flat normals too) and the grey resin
  colour 0xb8b2a7. Lighting uses three.js physical units: a hemisphere light
  (sky white, ground 0x4a4540, intensity 1.6) plus a 2.2 directional light,
  with output in sRGB. The camera looks from (0.45, 0.35, 1) with a 35° field
  of view and is framed on the bounding sphere of the bounding box. STL is
  treated as Z-up (rotated -90° about X) and OBJ as Y-up.
- Faces are double-sided: each normal is flipped toward the camera, so meshes
  with inverted or inconsistent winding still render solid.
- Render at **1024²**. Crop to a **square around the silhouette** with a 6%
  margin, and composite onto the viewer background **0x2b2d31**. The tiles
  are opaque.
- Downscale to the **256** baseline and a **512** variant, both supersampled,
  as WebP (q82, method 2), the same as for images. Models get no 1024 variant
  (see "Sizes").
- `.blend`: no rendering. It reuses the render of the **same-stem STL, else
  OBJ, in the same folder**, following the same rule as `assets.model_preview`.
  It does this by keying the cache path on the mesh's asset id and
  fingerprint, so the two assets share one set of files. A `.blend` without
  such a sibling gets no thumbnail and keeps the cube icon.
- Variant `kind` is **`'thumbnail'`**, so the `asset_thumbnail_variants` CHECK
  needs no schema change.

## Measurements

The server is an i5-6500 with 4 cores, no usable GPU and about 4–6 GB of free
RAM during the tests. Host load average was 2–4 from other services, so expect
±30% noise. All renderers produced a 1024² image, a crop and WebP 512/256 files
(Chromium produced a PNG). Each file ran in a fresh process, and peak RSS is per
process. Python is 3.13, numpy 2.5, Pillow 13.

### Per file, all candidates (seconds / peak RSS)

| File (size, triangles) | **numpy raster** | moderngl + EGL llvmpipe (4×MSAA) | trimesh + pyrender (EGL) | VTK 9.7 offscreen EGL | Open3D 0.20 (Filament/Vulkan llvmpipe) | headless Chromium + Three.js (SwiftShader) |
|---|---|---|---|---|---|---|
| median STL `Aldani` (1.8 MB, 37k) | **0.43–0.52 s / 188 MB** | 0.30–0.42 s / 196 MB | 0.68–0.87 s / 300 MB | 0.64 s / 292 MB | 0.68 s / 504 MB | 0.28 s / 557 MB¹ |
| OBJ `HalflingPaladin` (2.6 MB, 70k) | **0.69–0.76 s / 190 MB** | 0.50–0.54 s / 205 MB | 0.71 s / 308 MB | – | – | 0.37 s / 633 MB¹ |
| p90 STL `dragon neck` (9.6 MB, 193k, supports) | **1.24–1.54 s / 240 MB** | 0.44–0.81 s / 260 MB | 1.18 s / 399 MB | – | – | 0.52 s / 744 MB¹ |
| p99 STL `Goraku` (35 MB, 700k) | **0.98–1.24 s / 354 MB** | 0.82–2.2 s / 433 MB | 3.7 s / 663 MB | 1.45 s / 479 MB | 5.05 s / 1.7 GB | 1.78 s / 822 MB¹ |
| largest STL `Ghoul` (179 MB, 3.58M) | **2.6–3.6 s / 744 MB** | 3.6–7.8 s / 1.2 GB | 15.5 s / 2.7 GB | 10.8 s / 754 MB | 23.6 s / 6.2 GB | 5.7 s / 1.6 GB¹ |
| largest ASCII STL `WitchCatV2` (75 MB, 272k) | 2.7 s / 335 MB | | | | | |
| largest OBJ `OrkKing/_01` (56 MB, 1.6M) | 8.4 s / 955 MB² | | | | | |
| STL with 216 KB trailing junk (15 MB) | 0.92 s / 323 MB, renders fine | | | | | |
| 84-byte STL with 0 triangles | clear error "no triangles" | | | | | |
| One-time startup per process | ~0.15 s (imports) | +~0.15 s per GL context | ~1.5 s imports | – | 0.55 s import + 0.12 s init | 0.2 s browser launch, ~550 MB resident |
| Added image weight | **0** | ~1 MB wheels + Mesa EGL/llvmpipe apt (~170–200 MB, libllvm) | trimesh + pyrender + scipy (81 MB) + pyglet + PyOpenGL 3.1.0, plus the same Mesa apt | 564 MB `vtkmodules` + Mesa EGL | 903 MB wheel + 58 packages (dash, flask …) | playwright 166 MB + headless shell 291 MB + Chromium system libs, plus Node and three at runtime |

¹ Memory for the whole Chromium process tree. ² The OBJ parser is a per-line
Python loop; it could be vectorised, but there are only 38 OBJ files.

Render size for the numpy raster (median / p99 / largest STL): at 512²,
0.13 / 0.5 / 2.6–3.2 s; at **1024²**, 0.43–0.51 / 1.2 / 3.2–3.6 s; at 2048²,
1.6–1.9 / 2.3–2.5 / 4.9–5.4 s. The 256 output from a 1024 render is visibly
smoother than from a 512 render. 2048 is not worth it.

Threads: `ThreadPoolExecutor(2)` over 8 renders ran **1.9–2.0× faster** than
sequential. numpy holds the GIL for little of the work, so the indexer's
existing thread pool scales.

Determinism: two runs gave byte-identical pixels, also with
`OPENBLAS_NUM_THREADS=1` against default BLAS threading (sha1 `a5a3c188a254`
for Goraku).

### Whole library, numpy raster

I ran every STL and OBJ under `Models/` (4,032 STL + 38 OBJ = 4,070 files)
straight from the read-only NAS mount, writing into the scratchpad. The run used
`full_run_threads.py`, which works like the indexer: one process with
`ThreadPoolExecutor(2)`, at `nice 19`, on a host with load 2–4.

| Metric | Value |
|---|---|
| Files | 4,070 |
| Rendered OK | **4,067** |
| Failed | **3**, all genuinely empty 84-byte STLs ("Exported from Blender-2.78", 0 triangles). The error is clear: "not a readable STL (no triangles)". |
| Wall clock, 2 threads | **802 s (13.4 min)** |
| CPU time | 1,756 s |
| Per file (thread-measured) | median 0.31 s, p90 0.67 s, p99 1.9 s, max 8.0 s (`OrkKing/_01.OBJ`) |
| Max RSS of the whole process | 1.15 GB |
| Output, 256 + 512 WebP | 65 MB, about 16 KB per model |

An earlier run did one process per file on a 491-file subset, to get peak
RSS per file. Peak RSS was median 179 MB, p90 293 MB, p99 507 MB, max
793 MB (`BeholderFullSOLID.stl`, 132 MB). There were 0 failures. In that
run, time per file was median 0.59 s, inflated by contention with the
then-running process pool.

Contact sheet of 24 random results: `out/sheet_random24.png`. All of them
read well at 256: minis, bases, split parts (arms, wings, weapons).

## Sizes

The rendered crop is square, and its side depends on the model (usually 450–1000
px from the 1024 render). The cache check must happen **before** rendering,
because rendering is the expensive step. So the sizes for models are fixed
up front rather than derived from the image as for still images:

```text
model sizes = {256} ∪ {s in additional_thumbnail_mipmaps if s <= MODEL_RENDER_SIZE // 2}
            = (256, 512) with the server config [512, 1024]
```

Each variant is exactly `size × size`. The frontend only falls back to the
original for `media_type == 'image'`, so a model card stops at 512. That is
enough: a selected model gets the live viewer.

## Background: opaque dark, not transparent

`.tile-thumb` has background `#e7e3dc`. A transparent grey-resin render on that
beige loses its silhouette: compare `out/sheet_tile_bg.png`, left half
transparent on the tile colour, right half dark. Baking in the viewer's
0x2b2d31 needs **no frontend change**. It also looks the same in grid, hover
preview and copied thumbnail, and it marks model cards at a glance. If Felix
wants transparent renders later, for example to paste as VTT tokens, pass
`background=None` and add a dark tile background for `media_type === 'model'`
in `App.svelte`.

## .blend files

- All 1,878 `.blend` files in the library are uncompressed Blender 2.71–2.79
  files, and each embeds a 128×128 preview (TEST block). I extracted nine of
  them (`out/sheet_blend.png`). Only two show the model; the rest are viewport
  screenshots of zoomed-in geometry or grey camera frames. **Rejected.**
- Blender is not installed, and rendering `.blend` stays out of scope
  (DESIGN.md).
- **Reuse the sibling mesh render.** In the worker, resolve the mesh the same
  way `assets.model_preview` does: same folder, same stem case-insensitively,
  `.stl` preferred over `.obj`. Do this with `os.scandir(parent)` instead of a
  DB query, because workers run before the DB rows are final. Then call the
  model thumbnail generator with the mesh's path, the mesh's asset id
  (`asset_id_for(source.id, mesh_relative_path)`) and the mesh's size and
  mtime. Because `thumbnail_cache_path` is keyed on asset id and fingerprint,
  both assets resolve to the same cache files:
  - Whichever of the two is processed first renders the files. The other hits
    the existing "all variant files exist → read them" path, so there is no
    duplicate render.
  - Each asset still gets its own `asset_thumbnail_variants` rows, recorded
    with its own size and mtime. Cleanup is reference-based
    (`cleanup.py` collects `cache_path` from all rows), so shared files are
    safe.
  - Writes must be atomic (temp file + `os.replace`). Otherwise a `.blend`
    and its STL that are in flight at the same time could read a
    half-written file.
- This covers the 1,065 `.blend` files with a same-stem STL, plus any with a
  same-stem OBJ. The remaining ~810 `.blend` files have no thumbnail, which
  is the status "none", not a failure.
- Known staleness: if the sibling STL changes but the `.blend` does not, the
  `.blend` keeps the old render until `--rebuild-thumbnails`. Default
  indexing does not re-verify unchanged files anyway. If a sibling is added
  after its `.blend` was indexed, the `.blend` gets a thumbnail only with
  `--retry-failed-thumbnails`.

## `asset_thumbnail_variants.kind`

Use `'thumbnail'`. `'poster'` means "a frame of a video". A model render is a
still derived image, like a downscaled image. Nothing branches on `kind`: the
frontend ignores it, and `search_corpus` and `assets` only carry it through
and sort by it. Adding `'render'` would need an SQLite table rebuild, because
a CHECK constraint cannot be altered, and nothing would consume the new
value. No `db.py` change.

## Rejected options

- **moderngl + EGL (llvmpipe)**: about as fast, sometimes faster on mid-size
  meshes, and it gives MSAA. But it adds Mesa EGL/llvmpipe to the slim image
  (~170–200 MB, mostly libllvm) and needs per-environment EGL device
  selection: on the host, device 0 is the iGPU that the container cannot
  open, so llvmpipe is `device_index=1`. It also needs a GL context per
  worker thread, and on the largest mesh it was slower and used more memory
  than numpy. Keep it as the fallback plan if numpy quality or speed ever
  falls short; the shader is in `gl_moderngl.py`.
- **trimesh + pyrender**: heavy stack (scipy, pyglet, PyOpenGL pinned to
  3.1.0) plus the same Mesa apt packages. trimesh's STL load merges
  vertices, which takes 3.7 s and 2.7 GB on the largest file.
- **VTK**: a 564 MB wheel, and `vtkSTLReader` merges points, which takes 9 s
  on the largest file.
- **Open3D**: a 903 MB wheel plus a web-UI dependency tree, a 19 s load and
  6.2 GB peak RSS on the largest file.
- **Headless Chromium + Three.js**: matches the viewer exactly and is fast.
  But it means about 0.5 GB of browser plus system libraries in the image, a
  browser process to supervise from the indexer, Node/three assets at backend
  runtime and ~550 MB resident before the first model. It is the heaviest
  answer to "simplest maintainable".
- **Embedded `.blend` previews**: see above; mostly useless.

## Code changes

### `backend/findme/model_render.py` (new, ~200 lines; port of `raster.py`)

Public interface:

```python
class ModelRenderError(ValueError): ...

MODEL_RENDER_SIZE = 1024
MODEL_BACKGROUND = (0x2B, 0x2D, 0x31)

def render_model(path: Path, *, size: int = MODEL_RENDER_SIZE) -> Image.Image:
    """Square RGB render of an STL/OBJ, cropped around the silhouette."""
```

Private helpers:

- `_read_stl`: binary STL via `np.frombuffer` with a structured dtype. It
  accepts trailing bytes and rejects truncation; ASCII STL is read via a
  regex over `vertex` lines.
- `_read_obj`: reads `v` and `f` records. It handles `i/j/k` tokens and
  negative indices, fan-triangulates polygons, and drops out-of-range
  indices.
- `_rasterize`: vectorised z-buffer. It builds one plane equation per
  triangle (barycentrics and 1/z are affine in screen space). It expands
  bbox fragments with `np.repeat` in chunks of 2M fragments to bound memory,
  resolves depth with `np.maximum.at`, then writes face ids.
- Shading: only visible faces are shaded.

### `backend/findme/thumbnails.py`

- Add `MODEL_MAX_BYTES = 512 * 2**20`. The largest real file is 179 MB, and
  RSS is about 4.2× the file size.
- Add `generate_model_thumbnail(mesh_path, data_root, *, asset_id,
  source_id, relative_path, size_bytes, mtime_ns, additional_max_edges) ->
  ThumbnailResult`. The ids and fingerprint passed in are those of the
  **mesh**. It:
  1. computes `sizes = _model_thumbnail_sizes(additional_max_edges)` and
     their `thumbnail_cache_path`s;
  2. if all files exist, returns `_read_existing_variant(..., "thumbnail")`
     results with `generated=False`;
  3. otherwise raises `ThumbnailError` if the mesh exceeds `MODEL_MAX_BYTES`;
  4. calls `render_model`, mapping `ModelRenderError` and `OSError` to
     `ThumbnailError("could not render model thumbnail for …: …")`;
  5. resizes to each `size × size` with LANCZOS from the largest down, and
     saves WebP atomically.
- Add `_save_webp_atomic(image, path)`: writes a temp file in the same
  directory, then `os.replace`. Using it for image thumbnails too is optional.

### `backend/findme/indexer.py`

- `_needs_thumbnail`: return `True` for `media_type == "model"`. Every model
  extension qualifies; a `.blend` without a sibling just resolves to no
  thumbnail.
- `_thumbnail_for`: add a `model` branch:

  ```python
  if media_type == "model":
      mesh = _model_mesh_for(file_path)      # itself for .stl/.obj, else same-stem sibling
      if mesh is None:
          return None
      if mesh != file_path:
          stat = mesh.stat()
          relative_path = _relative_posix(mesh, source.root)
          asset_id = asset_id_for(source.id, relative_path)
          size_bytes, mtime_ns = stat.st_size, stat.st_mtime_ns
      return generate_model_thumbnail(mesh, data_root, asset_id=asset_id, ...)
  ```

- `_model_mesh_for(path) -> Path | None` (new, small):
  - `.stl` and `.obj` return `path`;
  - otherwise scan `path.parent` for an entry whose stem casefolds equal and
    whose suffix is `.stl` (preferred) or `.obj`.

  Add a docstring saying that it mirrors `assets.model_preview`.
- `_should_process_asset`, `_prepare_index_asset` and
  `_update_asset_processing_result`: no change. They already key off
  `_needs_thumbnail` and the `ThumbnailResult`.
- Rollout on the existing production index: the model rows already exist
  with `thumbnail_path IS NULL`, and default indexing skips unchanged
  assets. Run once:

  ```bash
  findme index --config … --source models --retry-failed-thumbnails
  ```

  That touches only the `models` source.

### `backend/findme/db.py`, `search_corpus.py`, `assets.py`

No change. The variants flow through the existing corpus and API, and
`copy_thumbnail` becomes enabled for models automatically.

### Frontend

**No required change.** Cards, collection tiles and hover preview already render
`thumbnail_variants` / `thumbnail_url` when present and fall back to the `Box`
icon otherwise. An optional follow-up: show the 512 thumbnail in
`ModelViewer.svelte` as a placeholder until Three.js has mounted.

### Docs

- `docs/DESIGN.md` → Media Scope: replace "Models get no generated thumbnails"
  with the rule above: STL/OBJ rendered at index time in the viewer's look;
  `.blend` reuses the same-stem mesh render; `kind='thumbnail'`; sizes 256
  and 512.
- `THUMBNAIL_MIPMAP.md`: add a "Model renders" section.

### Docker / dependencies

None. `numpy>=2.3` and `Pillow>=12` are already runtime dependencies, and
the Dockerfile stays as it is.

## Test plan (TDD, public interfaces)

Add helpers in `backend/tests/helpers.py`:

- `write_stl(path, triangles, *, ascii=False, trailing=b"")`
- `write_obj(path, vertices, faces)`
- `box_triangles(sx, sy, sz)`: 12 triangles of an axis-aligned box

Write the tests in `backend/tests/test_thumbnails.py` and drive them through
`index_sources` (as the existing tests do), plus `render_model` for pure
rendering properties. Red-green, in this order:

1. **STL renders baseline and 512 variant**: a cube STL with mipmaps
   `(512, 1024)`. Expect `assets.thumbnail_*` = 256×256, variant rows
   `[(thumbnail, 256), (thumbnail, 512)]` (no 1024), and existing files.
   The corner pixel is the background 0x2b2d31 and the centre pixel is not.
2. **Up-axis per format**: a tall box along +Z in an STL and a tall box
   along +Y in an OBJ. In both renders the non-background bbox is taller
   than it is wide. A tall box along Y in an STL renders wide. This pins
   the Z-up/Y-up rule.
3. **ASCII STL and OBJ variants parse**: an ASCII STL; an OBJ with quads,
   `v/vt/vn` tokens and negative indices. Each yields a thumbnail.
4. **Robustness**:
   - a binary STL with trailing junk renders;
   - a 0-triangle STL, a garbage `.stl` and an OBJ without faces each give
     a `ThumbnailFailure` whose message names the file and the reason. The
     asset is still indexed, with `thumbnail_path` NULL;
   - NaN vertices and degenerate triangles are ignored.
5. **Size guard**: with `MODEL_MAX_BYTES` monkeypatched small, indexing
   reports "too large" and does not render.
6. **`.blend` reuses the sibling**:
   - `Ranger.stl` + `Ranger.blend` (dummy bytes) + `lonely.blend` +
     `Mixed.BLEND` with `mixed.STL`: the blends' variant `cache_path`s equal
     the mesh's;
   - `generated_thumbnails` counts the render once;
   - `lonely.blend` has no thumbnail and no failure.
7. **Cached renders are not redone**: index a second time with
   `--retry-failed-thumbnails` semantics (`retry_failed_thumbnails=True`)
   after deleting nothing. The summary reports 0 generated. Monkeypatching
   `render_model` to raise proves it is not called.
8. **Determinism**: `render_model` twice on the same file gives identical
   `tobytes()`.
9. **API**: in `test_api.py`, a model search result carries
   `thumbnail_variants` with URLs, for both the STL and its `.blend`.
   Update `_model_client` to write real STL bytes where the tests expect
   no failures. It currently writes `b"x" * size`, which would now be
   recorded as thumbnail failures; check whether any test asserts zero
   failures.

Before finishing, run the DND search eval (AGENTS.md), even though ranking
is untouched, and do one real `--source models --retry-failed-thumbnails`
run on a copy of the data root, or with Felix's confirmation on the shared
one.

## Expected full-library indexing time

- **STL/OBJ: about 13–15 min** with the default `thumbnail_workers = 2`
  (measured at 13.4 min for 4,070 files on a loaded host). With 4 workers,
  expect roughly 8 min; thread scaling measured 1.9–2.0× for 2 threads.
  Memory is bounded by two concurrent renders: at most about 1.5 GB if two
  of the largest files coincide, normally under 600 MB.
- **`.blend`** (1,878): the ~1,065 with a sibling are cache hits (a stat of
  two files each), and the ~810 without one cost a `scandir`. That is
  seconds in total.
- **Rollout** (`--source models --retry-failed-thumbnails`): about 15 min,
  one time. Afterwards, default indexing only renders newly added models,
  at about 0.3–0.6 s each.
- For comparison, the full image/video thumbnail rebuild took 2 h 20 min
  (THUMBNAIL_MIPMAP.md), so models add about 10% to a full
  `--rebuild-thumbnails`.
- Cache disk: about 65 MB.

## Side notes

- `model-viewer.ts`: the headlight is a camera child at position
  `(0.6, 1, 0.4)` in absolute units, and its target stays at the world
  origin. So the light's direction depends on model scale. For mm-scale
  miniatures it is almost a pure headlight, which makes the viewer look
  flat (see `out/sheet_three_vs_raster.png`). For metre-scale models it
  comes from above. The thumbnails use a fixed camera-space light
  direction instead. If the viewer should match exactly, scale the light
  position by `bounds.radius`.
- One real STL (`Dwarven_Emplacement (repaired).stl`) has 216 KB of trailing
  bytes after its declared triangles. Strict loaders reject it; the
  prototype accepts it.
- 36 STLs are ASCII, the largest 75 MB. ASCII parsing via a regex costs
  1.6 s for that one.

## Files here

- `raster.py`: the prototype renderer (loaders, rasterizer, crop, variants).
- `bench_raster.py`, `gl_moderngl.py`, `gl_pyrender.py`, `vtk_bench.py`,
  `o3d_bench.py`, `chromium_bench.py` + `www/`: candidate benchmarks.
- `full_run.py` (one process per file, gives per-file peak RSS) and
  `full_run_threads.py` (indexer-like thread pool): whole-library runs.
  Results are in `out/full*/results.jsonl`; summarise with `stats.py`.
- `scan_stl.py`, `scan_blend.py`, `blend_preview.py`: library surveys.
- `samples/`: copies of the measured real files.
- `out/`: renders and contact sheets.
