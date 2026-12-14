from pathlib import Path

import pytest
from PIL import Image

from findme.config import AppConfig, SourceConfig
from findme.db import connect, initialize_database
from findme.indexer import index_sources
from findme import model_render, thumbnails
from findme.model_render import MODEL_BACKGROUND, render_model

from helpers import box_triangles, write_obj, write_stl


def _index(tmp_path: Path, **kwargs):
    config = AppConfig(
        data_root=tmp_path / "data",
        sources=(
            SourceConfig(
                id="models",
                display_name="Models",
                root=tmp_path / "models",
                priority=10,
                media_extensions=frozenset({".stl", ".obj", ".blend"}),
            ),
        ),
        additional_thumbnail_mipmaps=(512, 1024),
    )
    with connect(tmp_path / "findme.sqlite3") as db:
        initialize_database(db)
        summary = index_sources(db, config, **kwargs)
        rows = {
            row["relative_path"]: row
            for row in db.execute(
                "SELECT asset_id, relative_path, thumbnail_path, thumbnail_width, thumbnail_height FROM assets"
            )
        }
        variants: dict[str, list[tuple[str, int, int, int, str]]] = {}
        for row in db.execute(
            """
            SELECT relative_path, kind, max_edge, width, height, cache_path
            FROM asset_thumbnail_variants ORDER BY relative_path, max_edge
            """
        ):
            variants.setdefault(row["relative_path"], []).append(
                (row["kind"], row["max_edge"], row["width"], row["height"], row["cache_path"])
            )
    return summary, rows, variants


def _content_box(image: Image.Image) -> tuple[int, int]:
    """Width and height of the non-background part of a render."""
    background = Image.new("RGB", image.size, MODEL_BACKGROUND)
    from PIL import ImageChops

    left, top, right, bottom = ImageChops.difference(image.convert("RGB"), background).getbbox()
    return right - left, bottom - top


def test_indexing_renders_stl_thumbnails_at_256_and_512(tmp_path: Path) -> None:
    write_stl(tmp_path / "models" / "Cube.stl", box_triangles(10, 10, 10))

    summary, rows, variants = _index(tmp_path)

    assert summary.thumbnail_failures == ()
    assert summary.generated_thumbnails == 1
    row = rows["Cube.stl"]
    assert (row["thumbnail_width"], row["thumbnail_height"]) == (256, 256)
    assert [(kind, edge, w, h) for kind, edge, w, h, _ in variants["Cube.stl"]] == [
        ("thumbnail", 256, 256, 256),
        ("thumbnail", 512, 512, 512),
    ]
    with Image.open(row["thumbnail_path"]) as thumb:
        rgb = thumb.convert("RGB")
        assert rgb.getpixel((0, 0)) == pytest.approx(MODEL_BACKGROUND, abs=3)
        center = rgb.getpixel((128, 128))
        assert max(abs(a - b) for a, b in zip(center, MODEL_BACKGROUND)) > 40


def test_stl_is_rendered_z_up_and_obj_y_up(tmp_path: Path) -> None:
    write_stl(tmp_path / "tall_z.stl", box_triangles(2, 2, 10))
    write_stl(tmp_path / "tall_y.stl", box_triangles(2, 10, 2))
    tall_y_box = box_triangles(2, 10, 2)
    vertices = [vertex for triangle in tall_y_box for vertex in triangle]
    faces = [f"{3 * i + 1} {3 * i + 2} {3 * i + 3}" for i in range(len(tall_y_box))]
    write_obj(tmp_path / "tall_y.obj", vertices, faces)

    z_width, z_height = _content_box(render_model(tmp_path / "tall_z.stl"))
    y_stl_width, y_stl_height = _content_box(render_model(tmp_path / "tall_y.stl"))
    obj_width, obj_height = _content_box(render_model(tmp_path / "tall_y.obj"))

    assert z_height > 2 * z_width
    assert obj_height > 2 * obj_width
    assert y_stl_height < 2 * y_stl_width


def test_reads_ascii_stl_and_obj_polygons_with_texture_tokens(tmp_path: Path) -> None:
    write_stl(tmp_path / "ascii.stl", box_triangles(4, 4, 4), ascii=True)
    write_obj(
        tmp_path / "quads.obj",
        [(0, 0, 0), (4, 0, 0), (4, 4, 0), (0, 4, 0), (0, 0, 4), (4, 0, 4), (4, 4, 4), (0, 4, 4)],
        [
            "1/1/1 2/2/1 3/3/1 4/4/1",
            "5//2 8//2 7//2 6//2",
            "-8 -7 -3 -4",
            "2 3 7 6",
        ],
    )
    write_stl(tmp_path / "junk_tail.stl", box_triangles(4, 4, 4), trailing=b"\x07" * 333)

    for name in ("ascii.stl", "quads.obj", "junk_tail.stl"):
        image = render_model(tmp_path / name)
        assert image.mode == "RGB"
        assert image.width == image.height
        width, height = _content_box(image)
        assert width > image.width / 2 and height > image.height / 2


def test_render_is_deterministic(tmp_path: Path) -> None:
    write_stl(tmp_path / "Cube.stl", box_triangles(3, 5, 7))

    assert render_model(tmp_path / "Cube.stl").tobytes() == render_model(tmp_path / "Cube.stl").tobytes()


def test_unreadable_models_are_reported_and_still_indexed(tmp_path: Path) -> None:
    write_stl(tmp_path / "models" / "empty.stl", [])
    (tmp_path / "models" / "garbage.stl").write_bytes(b"not a mesh at all")
    write_obj(tmp_path / "models" / "points.obj", [(0, 0, 0), (1, 1, 1)], [])

    summary, rows, variants = _index(tmp_path)

    assert sorted(rows) == ["empty.stl", "garbage.stl", "points.obj"]
    assert all(row["thumbnail_path"] is None for row in rows.values())
    assert variants == {}
    messages = {failure.relative_path: failure.message for failure in summary.thumbnail_failures}
    assert sorted(messages) == ["empty.stl", "garbage.stl", "points.obj"]
    for relative_path, message in messages.items():
        assert relative_path in message
        assert "triangles" in message or "faces" in message


def test_oversized_models_are_reported_without_rendering(tmp_path: Path, monkeypatch) -> None:
    write_stl(tmp_path / "models" / "Huge.stl", box_triangles(4, 4, 4))
    monkeypatch.setattr(thumbnails, "MODEL_MAX_BYTES", 100)

    def fail_render(*_args, **_kwargs):
        raise AssertionError("render_model must not run for oversized files")

    monkeypatch.setattr(model_render, "render_model", fail_render)
    monkeypatch.setattr(thumbnails, "render_model", fail_render)

    summary, rows, _variants = _index(tmp_path)

    assert rows["Huge.stl"]["thumbnail_path"] is None
    assert [failure.relative_path for failure in summary.thumbnail_failures] == ["Huge.stl"]
    assert "too large" in summary.thumbnail_failures[0].message


def test_blend_files_reuse_the_same_stem_mesh_render(tmp_path: Path) -> None:
    models = tmp_path / "models"
    write_stl(models / "Rangers" / "Ranger.stl", box_triangles(2, 2, 6))
    (models / "Rangers" / "Ranger.blend").write_bytes(b"BLENDER-v279")
    (models / "Rangers" / "Lonely.blend").write_bytes(b"BLENDER-v279")
    write_stl(models / "Mixed" / "mixed.STL", box_triangles(5, 5, 1))
    (models / "Mixed" / "Mixed.BLEND").write_bytes(b"BLENDER-v279")

    summary, rows, variants = _index(tmp_path)

    assert summary.thumbnail_failures == ()
    assert summary.generated_thumbnails == 2
    assert variants["Rangers/Ranger.blend"] == variants["Rangers/Ranger.stl"]
    assert variants["Mixed/Mixed.BLEND"] == variants["Mixed/mixed.STL"]
    assert rows["Rangers/Lonely.blend"]["thumbnail_path"] is None
    assert "Rangers/Lonely.blend" not in variants


def test_cached_model_renders_are_reused(tmp_path: Path, monkeypatch) -> None:
    write_stl(tmp_path / "models" / "Cube.stl", box_triangles(4, 4, 4))
    (tmp_path / "models" / "Lonely.blend").write_bytes(b"BLENDER-v279")
    _index(tmp_path)

    def fail_render(*_args, **_kwargs):
        raise AssertionError("cached renders must not be rendered again")

    monkeypatch.setattr(thumbnails, "render_model", fail_render)
    summary, rows, _variants = _index(tmp_path, retry_failed_thumbnails=True)

    assert summary.generated_thumbnails == 0
    assert summary.thumbnail_failures == ()
    assert rows["Cube.stl"]["thumbnail_path"] is not None
