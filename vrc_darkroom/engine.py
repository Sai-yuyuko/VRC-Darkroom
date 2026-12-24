"""Pure-NumPy/Pillow color-grading engine for VRChat photos."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional, Tuple

import numpy as np
from PIL import Image, PngImagePlugin

from .airy import classify, grade
from .config import OptimizerConfig
from .frame import FrameConfig, apply_photo_frame, extract_vrcx_metadata
from .watermark import WatermarkConfig, apply_watermark

VALID_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
AVAILABLE_STYLES = {
    "adaptive_airy": "Airy v3.8 (Default)",
    "natural": "Natural (v3.3)",
    "film": "Film",
    "dream": "Dream",
    "none": "Original (No Grading)",
}
PRESET_DISPLAY_LABELS = {
    "adaptive_airy": "Adaptive Airy",
    "natural": "Natural",
    "film": "Film",
    "dream": "Dream",
    "none": "Original",
}


def compute_auto_strength(arr: np.ndarray) -> float:
    return classify(arr).strength


def matches_target_size(
    size: Tuple[int, int],
    target_size: Optional[Tuple[int, int]],
    allow_portrait: bool,
) -> bool:
    """Return True if image dimensions match target_size (or portrait swap)."""
    if target_size is None:
        return True
    if size == target_size:
        return True
    if allow_portrait and size == (target_size[1], target_size[0]):
        return True
    return False


def extract_png_save_kwargs(img: Image.Image) -> dict[str, Any]:
    """Extract safe PNG metadata kwargs (VRCX iTXt text, icc_profile, dpi).

    Only string key/value pairs are written into PngInfo via add_itxt so non-text
    keys like ``dpi``, ``gamma``, or ``icc_profile`` never raise TypeError.
    """
    kwargs: dict[str, Any] = {}
    pnginfo = PngImagePlugin.PngInfo()
    has_text = False

    for key, value in img.info.items():
        if isinstance(key, str) and isinstance(value, str):
            pnginfo.add_itxt(key, value)
            has_text = True

    if has_text:
        kwargs["pnginfo"] = pnginfo

    kwargs.update(_color_metadata(img))
    return kwargs


def _color_metadata(img: Image.Image) -> dict[str, Any]:
    """Allow only the color profile and print resolution, without source text."""
    kwargs = {}
    icc = img.info.get("icc_profile")
    if isinstance(icc, (bytes, bytearray)) and len(icc) > 0:
        kwargs["icc_profile"] = bytes(icc)

    dpi = img.info.get("dpi")
    if (
        isinstance(dpi, (tuple, list))
        and len(dpi) == 2
        and all(isinstance(v, (int, float)) for v in dpi)
    ):
        kwargs["dpi"] = (float(dpi[0]), float(dpi[1]))

    return kwargs


def _extract_alpha_if_transparent(img: Image.Image) -> Optional[Image.Image]:
    """Return the alpha channel if the image contains non-opaque pixels."""
    if img.mode in ("RGBA", "LA") or (
        img.mode == "P" and "transparency" in img.info
    ):
        rgba = img.convert("RGBA")
        alpha = rgba.getchannel("A")
        min_alpha, _ = alpha.getextrema()
        if min_alpha < 255:
            return alpha
    return None


class ImageOptimizer:
    """Algorithmic color-grading engine with zero OpenCV dependency."""

    def __init__(self, config: OptimizerConfig):
        self.config = config
        self.last_scene = None
        self.last_watermark_warning: Optional[str] = None
        self.last_skip_reason: Optional[str] = None

    def apply(self, img: Image.Image) -> Image.Image:
        """Apply the configured style, preserving alpha when transparent."""
        alpha = _extract_alpha_if_transparent(img)
        rgb = img.convert("RGB")

        self.last_scene = None
        style = self.config.style
        if style not in AVAILABLE_STYLES:
            raise ValueError(
                f"Unsupported style: {style}. Available: {list(AVAILABLE_STYLES)}"
            )

        if style == "none":
            if alpha is not None:
                return Image.merge("RGBA", (*rgb.split(), alpha))
            return rgb

        graded, self.last_scene = grade(rgb, alpha, self.config)
        if alpha is not None:
            return Image.merge("RGBA", (*graded.split(), alpha))
        return graded

    def process_file(self, src_path: Path) -> Optional[list[Path]]:
        """Process a single photo and write outputs. Returns None if skipped by size."""
        self.last_watermark_warning = None
        self.last_skip_reason = None
        if src_path.resolve().parent == self.config.output_dir.resolve():
            raise ValueError("Choose an output folder separate from the source folder")
        src_stat = src_path.stat()
        with Image.open(src_path) as img:
            if not matches_target_size(
                img.size, self.config.target_size, self.config.allow_portrait
            ):
                self.last_skip_reason = "size"
                return None
            mode = self.config.metadata_mode if self.config.preserve_metadata else "private"
            frame_meta = None
            png_kwargs = {}
            if mode == "archive":
                png_kwargs = extract_png_save_kwargs(img)
            if mode in ("archive", "share") and (
                mode == "share" or self.config.frame_style != "none"
            ):
                frame_meta = extract_vrcx_metadata(img, src_path)
            if mode == "share":
                data = {"world": {"name": frame_meta.world_name}, "takenAt": frame_meta.taken_at}
                if frame_meta.author_name:
                    data["author"] = {"displayName": frame_meta.author_name}
                info = PngImagePlugin.PngInfo()
                info.add_itxt("Description", json.dumps(data, ensure_ascii=False))
                png_kwargs = {**_color_metadata(img), "pnginfo": info}
            result = self.apply(img)
            result.info.clear()

        watermark_applied = False
        if self.config.watermark_enabled:
            result, self.last_watermark_warning = apply_watermark(
                result,
                WatermarkConfig(
                    enabled=self.config.watermark_enabled,
                    path=self.config.watermark_path,
                    position=self.config.watermark_position,
                    scale=self.config.watermark_scale,
                    opacity=self.config.watermark_opacity,
                ),
            )
            watermark_applied = self.last_watermark_warning is None

        frame_applied = False
        if (
            frame_meta is not None
            and self.config.frame_style != "none"
            and result.mode != "RGBA"
        ):
            result = apply_photo_frame(
                result,
                frame_meta,
                FrameConfig(
                    style=self.config.frame_style,
                    show_author=self.config.show_frame_author,
                    preset_label=PRESET_DISPLAY_LABELS.get(
                        self.config.style, self.config.style
                    ),
                ),
            )
            frame_applied = True

        if self.config.style == "none" and not watermark_applied and not frame_applied:
            self.last_skip_reason = "no_op"
            return None

        watch_root = self.config.watch_dir.resolve()
        src_resolved = src_path.resolve()
        if self.config.preserve_subfolders and src_resolved.parent.is_relative_to(
            watch_root
        ):
            rel_parent = src_resolved.parent.relative_to(watch_root)
            out_folder = self.config.output_dir / rel_parent
        else:
            out_folder = self.config.output_dir

        out_folder.mkdir(parents=True, exist_ok=True)
        if self.config.style == "none":
            if watermark_applied and frame_applied:
                stem = f"{src_path.stem}_Signed_Framed"
            elif watermark_applied:
                stem = f"{src_path.stem}_Signed"
            else:
                stem = f"{src_path.stem}_Framed"
        else:
            stem = src_path.stem
        fmt = self.config.output_format.upper()
        saved_paths: list[Path] = []
        if out_folder.resolve() == src_resolved.parent:
            raise ValueError("Choose an output folder separate from the source folder")
        # Exclusive creation protects originals, duplicate stems and concurrent exports.
        def save_new(suffix, image, **kwargs):
            index = 0
            while True:
                name = stem if not index else f"{stem}_{index}"
                path = out_folder / f"{name}.{suffix}"
                try:
                    stream = path.open("xb")
                except FileExistsError:
                    index += 1
                    continue
                try:
                    with stream:
                        image.save(stream, **kwargs)
                except Exception:
                    path.unlink(missing_ok=True)
                    raise
                saved_paths.append(path)
                return

        if fmt in ("PNG", "BOTH"):
            save_new(
                "png", result,
                format="PNG",
                compress_level=self.config.png_compress_level,
                **png_kwargs,
            )

        if fmt in ("JPEG", "JPG", "BOTH"):
            jpg_img = result
            if result.mode == "RGBA":
                jpg_img = Image.new("RGB", result.size, "white")
                jpg_img.paste(result, mask=result.getchannel("A"))
            jpg_kwargs: dict[str, Any] = {
                "format": "JPEG",
                "quality": self.config.jpeg_quality,
                "subsampling": 0,
                "optimize": True,
            }
            if "icc_profile" in png_kwargs:
                jpg_kwargs["icc_profile"] = png_kwargs["icc_profile"]
            if "dpi" in png_kwargs:
                jpg_kwargs["dpi"] = png_kwargs["dpi"]
            save_new("jpg", jpg_img, **jpg_kwargs)

        if self.config.preserve_timestamps and mode != "private":
            for out_path in saved_paths:
                os.utime(out_path, (src_stat.st_atime, src_stat.st_mtime))

        return saved_paths
