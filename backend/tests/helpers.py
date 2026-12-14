from pathlib import Path
import subprocess

from PIL import Image
from fastapi.testclient import TestClient


def write_image(path: Path, *, size: tuple[int, int] = (32, 24), alpha: int = 255) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "RGB" if path.suffix.lower() in {".jpg", ".jpeg"} else "RGBA"
    color = (30, 120, 90) if mode == "RGB" else (30, 120, 90, alpha)
    image = Image.new(mode, size, color)
    image.save(path)


def write_video(path: Path, *, size: tuple[int, int] = (640, 360)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=red:s={size[0]}x{size[1]}:d=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )


def write_audio(path: Path, *, duration_seconds: float = 2.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_seconds}",
            "-c:a",
            "libmp3lame" if path.suffix.lower() == ".mp3" else "aac",
            str(path),
        ],
        check=True,
    )


def search_query(client: TestClient, params: dict[str, object] | None = None):
    return client.post("/api/search/query", json=params or {})


def directory_query(client: TestClient, params: dict[str, object] | None = None):
    body = dict(params or {})
    body["result_shape"] = "directories"
    return client.post("/api/search/query", json=body)


Triangle = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]


def box_triangles(sx: float, sy: float, sz: float) -> list[Triangle]:
    """The 12 triangles of an axis-aligned box from the origin to (sx, sy, sz)."""
    corners = [(x, y, z) for x in (0.0, sx) for y in (0.0, sy) for z in (0.0, sz)]
    quads = [
        (0, 1, 3, 2), (4, 6, 7, 5),  # x = 0, x = sx
        (0, 4, 5, 1), (2, 3, 7, 6),  # y = 0, y = sy
        (0, 2, 6, 4), (1, 5, 7, 3),  # z = 0, z = sz
    ]
    triangles: list[Triangle] = []
    for a, b, c, d in quads:
        triangles.append((corners[a], corners[b], corners[c]))
        triangles.append((corners[a], corners[c], corners[d]))
    return triangles


def write_stl(
    path: Path,
    triangles: list[Triangle],
    *,
    ascii: bool = False,
    trailing: bytes = b"",
) -> None:
    import struct

    path.parent.mkdir(parents=True, exist_ok=True)
    if ascii:
        lines = ["solid test"]
        for triangle in triangles:
            lines += ["facet normal 0 0 0", "outer loop"]
            lines += [f"vertex {x} {y} {z}" for x, y, z in triangle]
            lines += ["endloop", "endfacet"]
        lines.append("endsolid test")
        path.write_text("\n".join(lines) + "\n", encoding="ascii")
        return
    data = bytearray(b"\0" * 80 + struct.pack("<I", len(triangles)))
    for triangle in triangles:
        data += struct.pack("<3f", 0, 0, 0)
        for vertex in triangle:
            data += struct.pack("<3f", *vertex)
        data += b"\0\0"
    path.write_bytes(bytes(data) + trailing)


def write_obj(path: Path, vertices: list[tuple[float, float, float]], faces: list[str]) -> None:
    """Write an OBJ; each face is the text after `f `, e.g. `1/1/1 2/2/2 3/3/3 4/4/4`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"v {x} {y} {z}" for x, y, z in vertices]
    lines += [f"f {face}" for face in faces]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
