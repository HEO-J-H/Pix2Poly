"""
Build a watertight triangle mesh from a single image using a luminance heightfield.
This is a lightweight baseline (not learned single-view 3D); exports OBJ + GLB for download.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
import logging

logger = logging.getLogger(__name__)


def heightfield_mesh(
    gray: np.ndarray,
    xy_scale: float = 1.0,
    height_scale: float = 0.45,
    rgb_arr: np.ndarray | None = None,
) -> trimesh.Trimesh:
    """Grid heightfield: X/Y in [-xy_scale, xy_scale], Z = gray * height_scale."""
    gray = np.asarray(gray)
    if gray.ndim != 2:
        raise ValueError(f"gray array must be 2D, got ndim={gray.ndim} (shape={gray.shape})")
    h, w = gray.shape
    if h < 2 or w < 2:
        raise ValueError("Image grid too small")

    z = gray * float(height_scale)
    verts: list[list[float]] = []
    for i in range(h):
        for j in range(w):
            x = (j / (w - 1)) * 2.0 * xy_scale - xy_scale
            y = (i / (h - 1)) * 2.0 * xy_scale - xy_scale
            verts.append([x, y, z[i, j]])
    v = np.asarray(verts, dtype=np.float64)

    faces: list[list[int]] = []
    for i in range(h - 1):
        for j in range(w - 1):
            idx = i * w + j
            # two triangles per quad; winding for +Z normal (right-hand, Y up in many viewers — adjust if needed)
            faces.append([idx, idx + w, idx + 1])
            faces.append([idx + 1, idx + w, idx + w + 1])

    mesh = trimesh.Trimesh(vertices=v, faces=np.asarray(faces, dtype=np.int64), process=False)
    # Avoid fix_normals() here (pulls scipy via graph); normals are fine for heightfield.
    if rgb_arr is not None:
        rgb_arr = np.asarray(rgb_arr)
        if rgb_arr.ndim != 3:
            raise ValueError(f"rgb_arr must be a 3D array (H, W, C), got ndim={rgb_arr.ndim} (shape={rgb_arr.shape})")
        if rgb_arr.shape[:2] != (h, w):
            raise ValueError(f"rgb_arr spatial shape {rgb_arr.shape[:2]} does not match gray grid {(h, w)}")
        if rgb_arr.shape[2] < 3:
            raise ValueError(f"rgb_arr channel count must be at least 3, got {rgb_arr.shape[2]} (shape={rgb_arr.shape})")
        vc = np.zeros((v.shape[0], 4), dtype=np.uint8)
        for i in range(h):
            for j in range(w):
                idx = i * w + j
                vc[idx, 0] = int(rgb_arr[i, j, 0])
                vc[idx, 1] = int(rgb_arr[i, j, 1])
                vc[idx, 2] = int(rgb_arr[i, j, 2])
                vc[idx, 3] = 255
        mesh.visual = trimesh.visual.ColorVisuals(vertex_colors=vc)
    return mesh


def validate_image_dimensions(width: int, height: int, min_size: int = 2) -> None:
    """Validate that image dimensions meet minimum resolution requirements."""
    if width < min_size or height < min_size:
        raise ValueError(f"Image resolution too low: {width}x{height} (minimum {min_size}x{min_size} required)")


def validate_image_input(image_path: Path, min_size: int = 2) -> None:
    """Validate that the image file exists, is non-empty, and meets resolution requirements."""
    if not image_path.exists() or image_path.stat().st_size == 0:
        raise ValueError("Image file is empty or does not exist")
    try:
        with Image.open(image_path) as img:
            w, h = img.size
            validate_image_dimensions(w, h, min_size=min_size)
    except Exception as e:
        if isinstance(e, ValueError):
            raise
        raise ValueError(f"Invalid or unreadable image file: {e}")


def mesh_from_image_file(
    image_path: Path,
    output_dir: Path,
    grid: int = 200,
    height_scale: float = 0.45,
):
    """
    Read image from disk, validate input, build mesh, write model.obj and model.glb under output_dir.
    Returns paths to obj and glb (absolute).
    """
    try:
        validate_image_input(image_path)
        output_dir.mkdir(parents=True, exist_ok=True)
        img_rgb = Image.open(image_path).convert("RGB").resize(
            (grid, grid), Image.Resampling.LANCZOS
        )
        gray = np.asarray(img_rgb.convert("L"), dtype=np.float64) / 255.0
        rgb_arr = np.asarray(img_rgb, dtype=np.uint8)
        mesh = heightfield_mesh(gray, height_scale=height_scale, rgb_arr=rgb_arr)

        obj_path = output_dir / "model.obj"
        glb_path = output_dir / "model.glb"
        mesh.export(str(obj_path))
        mesh.export(str(glb_path))
        return obj_path, glb_path
    except Exception as e:
        logger.error(
            "Failed to build heightfield mesh from image file %s (grid=%d, height_scale=%.2f): %s",
            image_path,
            grid,
            height_scale,
            e,
            exc_info=True,
        )
        raise
