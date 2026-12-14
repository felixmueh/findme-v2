"""Software rendering of STL and OBJ meshes for index-time thumbnails.

Pure numpy + Pillow: a vectorised z-buffer rasterizer with flat shading. The
look matches the browser viewer (frontend/src/lib/model-viewer.ts): grey
resin, STL Z-up and OBJ Y-up, camera from (0.45, 0.35, 1) with a 35 degree
field of view, framed on the bounding sphere. Faces are lit from both sides,
so meshes with flipped normals still read as solid.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PIL import Image


class ModelRenderError(ValueError):
    """The file holds no renderable mesh."""


MODEL_RENDER_SIZE = 1024
MODEL_BACKGROUND = (0x2B, 0x2D, 0x31)
_CROP_MARGIN = 0.06


def render_model(path: Path, *, size: int = MODEL_RENDER_SIZE) -> Image.Image:
    """Render an STL or OBJ as a square RGB image cropped around the model."""
    triangles, z_up = _read_model(path)
    image = _render(triangles, z_up, size)
    del triangles
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise ModelRenderError(f"{path}: model rendered no pixels")
    left, top, right, bottom = bbox
    side = min(int(max(right - left, bottom - top) * (1 + 2 * _CROP_MARGIN)), size)
    center_x, center_y = (left + right) // 2, (top + bottom) // 2
    x0 = min(max(center_x - side // 2, 0), size - side)
    y0 = min(max(center_y - side // 2, 0), size - side)
    image = image.crop((x0, y0, x0 + side, y0 + side))
    flat = Image.new("RGB", image.size, MODEL_BACKGROUND)
    flat.paste(image, mask=image.getchannel("A"))
    return flat


_STL_DTYPE = np.dtype([("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
_ASCII_VERTEX = re.compile(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)")


def _read_stl(path: Path) -> np.ndarray:
    data = path.read_bytes()
    count = int.from_bytes(data[80:84], "little") if len(data) >= 84 else 0
    expected = 84 + 50 * count
    ascii_like = data[:5].lower() == b"solid" and b"facet" in data[:1024]
    # Binary when the declared triangle count matches the size exactly, or
    # fits with trailing junk (seen in a real file) and the file is not ASCII.
    if count > 0 and (expected == len(data) or (expected < len(data) and not ascii_like)):
        tris = np.frombuffer(data, dtype=_STL_DTYPE, count=count, offset=84)["v"]
        return tris.astype(np.float32)
    if ascii_like:
        coords = _ASCII_VERTEX.findall(data)
        if len(coords) < 3:
            raise ModelRenderError(f"{path}: ASCII STL has no triangles")
        values = np.array(coords, dtype=np.bytes_).astype(np.float32)
        usable = len(values) - len(values) % 3
        return values[:usable].reshape(-1, 3, 3)
    raise ModelRenderError(f"{path}: not a readable STL (no triangles)")


def _read_obj(path: Path) -> np.ndarray:
    vertices: list[bytes] = []
    faces: list[list[int]] = []
    with path.open("rb") as handle:
        for line in handle:
            if line.startswith(b"v "):
                vertices.append(line)
            elif line.startswith(b"f "):
                faces.append([int(token.split(b"/", 1)[0]) for token in line.split()[1:]])
    if not vertices or not faces:
        raise ModelRenderError(f"{path}: OBJ has no faces")
    verts = np.array([line.split()[1:4] for line in vertices], dtype=np.bytes_).astype(np.float32)
    count = len(verts)
    tri_index: list[tuple[int, int, int]] = []
    for face in faces:
        idx = [i - 1 if i > 0 else count + i for i in face]
        for k in range(1, len(idx) - 1):
            tri_index.append((idx[0], idx[k], idx[k + 1]))
    tri = np.array(tri_index, dtype=np.int64)
    valid = (tri >= 0).all(axis=1) & (tri < count).all(axis=1)
    tri = tri[valid]
    if not len(tri):
        raise ModelRenderError(f"{path}: OBJ has no valid faces")
    return verts[tri]


def _read_model(path: Path) -> tuple[np.ndarray, bool]:
    """Return (triangles (T,3,3) float32, z_up)."""
    ext = path.suffix.lower()
    if ext == ".stl":
        return _read_stl(path), True
    if ext == ".obj":
        return _read_obj(path), False
    raise ModelRenderError(f"{path}: unsupported model format {ext}")


# ------------------------------------------------------------------- rendering

_VIEW_DIRECTION = np.array([0.45, 0.35, 1.0]) / np.linalg.norm([0.45, 0.35, 1.0])
_FIELD_OF_VIEW = 35.0
_ALBEDO = np.array([0xB8, 0xB2, 0xA7]) / 255.0
_SKY = np.array([1.0, 1.0, 1.0])
_GROUND = np.array([0x4A, 0x45, 0x40]) / 255.0
# Light in camera space: up and to the right of the view axis.
_LIGHT_CAMERA = np.array([0.35, 0.55, 1.0]) / np.linalg.norm([0.35, 0.55, 1.0])
_FRAGMENT_CHUNK = 2_000_000


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _render(tris: np.ndarray, z_up: bool, size: int) -> Image.Image:
    """Rasterize triangles into a size x size RGBA image with a transparent background."""
    verts = tris.reshape(-1, 3)
    if z_up:  # rotate -90 degrees about X: (x, y, z) -> (x, z, -y)
        verts = verts[:, [0, 2, 1]]
        verts[:, 2] *= -1
    else:
        verts = verts.astype(np.float32, copy=True)
    finite = np.isfinite(verts).all(axis=1)
    if not finite.all():
        bad = ~finite.reshape(-1, 3).all(axis=1)
        verts = verts.reshape(-1, 3, 3)[~bad].reshape(-1, 3)
    if not len(verts):
        raise ModelRenderError("model has no geometry")
    lo, hi = verts.min(axis=0).astype(np.float64), verts.max(axis=0).astype(np.float64)
    radius = float(np.linalg.norm(hi - lo)) / 2
    if not radius > 0:
        raise ModelRenderError("model has zero size")

    half_fov = math.radians(_FIELD_OF_VIEW / 2)
    distance = radius / math.sin(half_fov) * 1.08
    eye = (lo + hi) / 2 + _VIEW_DIRECTION * distance
    forward = -_VIEW_DIRECTION
    right = np.cross(forward, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    basis = np.stack([right, up, forward], axis=1)  # world -> camera columns
    # camera space: x right, y up, z = depth (> 0 in front of the camera)
    verts -= eye.astype(np.float32)
    cam = verts @ basis.astype(np.float32)
    del verts
    depth = np.maximum(cam[:, 2], np.float32(radius * 1e-3))
    scale = np.float32((size / 2) / math.tan(half_fov))
    sx = (cam[:, 0] / depth * scale + np.float32(size / 2)).reshape(-1, 3)
    sy = (np.float32(size / 2) - cam[:, 1] / depth * scale).reshape(-1, 3)
    inv_z = (1.0 / depth).reshape(-1, 3)

    face_buf, coverage = _rasterize(sx, sy, inv_z, size)
    del sx, sy, inv_z

    # Flat shading of the visible faces only (STLLoader/OBJLoader are flat too).
    visible, pixel_face = np.unique(face_buf[coverage], return_inverse=True)
    tri = cam.reshape(-1, 3, 3)[visible].astype(np.float64)
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    flip = np.einsum("ij,ij->i", normals, tri.mean(axis=1)) > 0  # double-sided
    normals[flip] *= -1
    light = _LIGHT_CAMERA * [1.0, 1.0, -1.0]
    world_up = basis[1]  # world +Y expressed in camera space
    albedo = _srgb_to_linear(_ALBEDO)
    n_dot_l = np.clip(normals @ light, 0.0, None)[:, None]
    hemi_w = (0.5 * (normals @ world_up) + 0.5)[:, None]
    hemi = _srgb_to_linear(_GROUND) * (1 - hemi_w) + _SKY * hemi_w
    # three.js physical lights: diffuse = albedo / pi * intensity * irradiance
    diffuse = albedo * (2.2 / math.pi * n_dot_l + 1.6 / math.pi * hemi)
    half_vec = light + [0.0, 0.0, -1.0]
    half_vec /= np.linalg.norm(half_vec)
    spec = 0.06 * np.clip(normals @ half_vec, 0.0, None)[:, None] ** 24 * (n_dot_l > 0)
    face_rgb = (_linear_to_srgb(diffuse + spec) * 255 + 0.5).astype(np.uint8)

    rgba = np.zeros((size * size, 4), np.uint8)
    rgba[coverage, :3] = face_rgb[pixel_face]
    rgba[coverage, 3] = 255
    return Image.fromarray(rgba.reshape(size, size, 4), "RGBA")


def _rasterize(sx: np.ndarray, sy: np.ndarray, inv_z: np.ndarray, size: int):
    """Z-buffered triangle rasterization; returns (face index per pixel, mask)."""
    count = len(sx)
    zbuf = np.zeros(size * size, np.float32)
    face_buf = np.full(size * size, count, np.int32)  # count = background
    # Pixel centres at integer + 0.5: covered columns ceil(min-.5)..floor(max-.5).
    x0 = np.clip(np.ceil(sx.min(axis=1) - 0.5), 0, size).astype(np.int32)
    x1 = np.clip(np.floor(sx.max(axis=1) - 0.5), -1, size - 1).astype(np.int32)
    y0 = np.clip(np.ceil(sy.min(axis=1) - 0.5), 0, size).astype(np.int32)
    y1 = np.clip(np.floor(sy.max(axis=1) - 0.5), -1, size - 1).astype(np.int32)
    w = np.maximum(x1 - x0 + 1, 0)
    area = w.astype(np.int64) * np.maximum(y1 - y0 + 1, 0)
    live = np.nonzero(area)[0]
    if not len(live):
        return face_buf, np.zeros(size * size, bool)
    # Per-triangle plane equations: barycentrics and 1/z are affine in screen
    # space, so each fragment needs value = a*x + b*y + c.
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / ((sy[live, 1] - sy[live, 2]).astype(np.float64) * (sx[live, 0] - sx[live, 2])
                     + (sx[live, 2] - sx[live, 1]).astype(np.float64) * (sy[live, 0] - sy[live, 2]))
    ok = np.isfinite(inv)  # drop degenerate (zero-area) triangles
    live, inv = live[ok], inv[ok]
    ax, bx, cx = (sx[live, k].astype(np.float64) for k in range(3))
    ay, by, cy = (sy[live, k].astype(np.float64) for k in range(3))
    l0 = ((by - cy) * inv, (cx - bx) * inv)
    l0 = (*l0, -(l0[0] * cx + l0[1] * cy))
    l1 = ((cy - ay) * inv, (ax - cx) * inv)
    l1 = (*l1, -(l1[0] * cx + l1[1] * cy))
    za, zb, zc = (inv_z[live, k].astype(np.float64) for k in range(3))
    zp = (l0[0] * (za - zc) + l1[0] * (zb - zc), l0[1] * (za - zc) + l1[1] * (zb - zc))
    zp = (*zp, zc + l0[2] * (za - zc) + l1[2] * (zb - zc))
    planes = np.stack([*l0, *l1, *zp], axis=1).astype(np.float32)
    ends = np.cumsum(area[live])
    start = 0
    done_frags = 0
    while start < len(live):
        stop = int(np.searchsorted(ends, done_frags + _FRAGMENT_CHUNK, side="right"))
        stop = max(stop, start + 1)
        _rasterize_chunk(live[start:stop], planes[start:stop], x0, y0, w, area, size, zbuf, face_buf)
        done_frags = int(ends[stop - 1])
        start = stop
    return face_buf, face_buf < count


def _rasterize_chunk(faces, planes, x0, y0, w, area, size, zbuf, face_buf):
    counts = area[faces]
    total = int(counts.sum())
    slot = np.repeat(np.arange(len(faces), dtype=np.int32), counts)
    local = np.arange(total, dtype=np.int32) - np.repeat((np.cumsum(counts) - counts).astype(np.int32), counts)
    tw = w[faces][slot]
    px = x0[faces][slot] + local % tw
    py = y0[faces][slot] + local // tw
    del local, tw
    fx = px.astype(np.float32) + np.float32(0.5)
    fy = py.astype(np.float32) + np.float32(0.5)
    p = planes[slot]
    l0 = p[:, 0] * fx + p[:, 1] * fy + p[:, 2]
    l1 = p[:, 3] * fx + p[:, 4] * fy + p[:, 5]
    eps = np.float32(-1e-5)
    inside = (l0 >= eps) & (l1 >= eps) & (l0 + l1 <= 1 - eps)
    z = p[inside, 6] * fx[inside] + p[inside, 7] * fy[inside] + p[inside, 8]
    pix = py[inside] * size + px[inside]
    face = faces[slot[inside]]
    np.maximum.at(zbuf, pix, z)
    win = z >= zbuf[pix]
    face_buf[pix[win]] = face[win]
