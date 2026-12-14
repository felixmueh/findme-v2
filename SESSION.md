# Session notes

- Toolbar: the grid-width control's label is clipped to "12 / r" at a 1500 px
  wide window; its fixed 98 px column is too narrow for the label plus both
  buttons.
- Model cards in the result grid show only a generic cube icon; there are no
  rendered thumbnails for STL/OBJ yet, so 3D results are hard to scan.
- `frontend/e2e/app.spec.ts` is stale: its `beforeEach` mocks
  `/api/search?*` and `/api/search-with-directory-counts?*`, which the app no
  longer calls (it uses `POST /api/search/query`), so ~40 of its 45 tests fail
  and unmocked calls hit the Vite proxy to port 8002.
- Model thumbnail failure messages repeat the file path ("could not render
  model thumbnail for <path>: <path>: not a readable STL"): `model_render`
  errors already name the path and `generate_model_thumbnail` adds it again.
- A `.blend` indexed before its same-stem STL appears gets a thumbnail only on
  a `--retry-failed-thumbnails` run; a changed sibling STL leaves the `.blend`
  on the old render until `--rebuild-thumbnails`.
