"""Transparent PNG signature watermark engine with adaptive contrast shadow."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

WATERMARK_POSITIONS = ("bottom-right", "bottom-left", "top-right", "top-left")

_CACHE_LOCK = threading.Lock()
_TRIMMED_CACHE: dict[tuple[str, int], Image.Image] = {}
_MAX_CACHE_ENTRIES = 16


@dataclass
class WatermarkConfig:
    """Configuration for optional transparent PNG signature watermarking."""

    enabled: bool = False
    path: str = ""
    position: str = "bottom-right"
    scale: float = 0.20
    opacity: float = 0.85


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def clear_watermark_cache() -> None:
    """Clear the in-memory trimmed watermark cache (primarily for tests)."""
    with _CACHE_LOCK:
        _TRIMMED_CACHE.clear()


def load_trimmed_watermark(path_str: str) -> Image.Image:
    """Load an RGBA PNG watermark, trim transparent margins, and cache by (path, mtime_ns)."""
    raw = (path_str or "").strip()
    if not raw:
        raise ValueError("Empty watermark path")
    path = Path(raw).expanduser()
    resolved = str(path.resolve())
    st = path.stat()
    cache_key = (resolved, int(st.st_mtime_ns))

    with _CACHE_LOCK:
        cached = _TRIMMED_CACHE.get(cache_key)
        if cached is not None:
            return cached.copy()

    with Image.open(path) as wm_file:
        rgba = wm_file.convert("RGBA")
        bbox = rgba.getbbox()
        if bbox is None:
            raise ValueError("Watermark image is completely transparent")
        trimmed = rgba.crop(bbox)

    with _CACHE_LOCK:
        if len(_TRIMMED_CACHE) >= _MAX_CACHE_ENTRIES:
            oldest_key = next(iter(_TRIMMED_CACHE))
            _TRIMMED_CACHE.pop(oldest_key, None)
        _TRIMMED_CACHE[cache_key] = trimmed
        return trimmed.copy()


def _compute_placement(
    img_size: Tuple[int, int],
    wm_size: Tuple[int, int],
    position: str,
) -> Tuple[int, int]:
    """Compute top-left (x, y) placement with proportional margins (3.2% H, 4.2% V)."""
    img_w, img_h = img_size
    wm_w, wm_h = wm_size
    margin_x = int(round(img_w * 0.032))
    margin_y = int(round(img_h * 0.042))

    pos = position if position in WATERMARK_POSITIONS else "bottom-right"
    if pos in ("bottom-left", "top-left"):
        x = margin_x
    else:
        x = img_w - margin_x - wm_w

    if pos in ("top-left", "top-right"):
        y = margin_y
    else:
        y = img_h - margin_y - wm_h

    x = max(0, min(img_w - wm_w, x))
    y = max(0, min(img_h - wm_h, y))
    return x, y


def _corner_mean_luminance(img: Image.Image, box: Tuple[int, int, int, int]) -> float:
    """Compute Rec.709 mean luminance (0.0-1.0) in the target placement box."""
    x0, y0, x1, y1 = box
    crop = img.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))).convert("RGB")
    arr = np.asarray(crop, dtype=np.float32) / 255.0
    luma = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    return float(luma.mean()) if luma.size > 0 else 0.0


def apply_watermark(
    img: Image.Image,
    config: WatermarkConfig,
) -> tuple[Image.Image, Optional[str]]:
    """Overlay an adaptive-shadow PNG signature watermark onto ``img``.

    Returns ``(result_image, warning_message)``. Missing or corrupted watermark
    files are skipped gracefully with a warning so export never aborts.
    """
    if not config.enabled:
        return img, None

    path_str = (config.path or "").strip()
    if not path_str:
        return img, "Watermark skipped: no PNG file selected."

    try:
        wm = load_trimmed_watermark(path_str)
    except (OSError, ValueError) as exc:
        return img, f"Watermark skipped ({exc}): {path_str}"

    img_w, img_h = img.size
    if img_w <= 0 or img_h <= 0:
        return img, None

    scale = _clamp(float(config.scale), 0.10, 0.35)
    opacity = _clamp(float(config.opacity), 0.30, 1.00)

    target_w = max(1, int(round(img_w * scale)))
    target_h = max(1, int(round(wm.height * target_w / max(1, wm.width))))
    max_h = max(1, int(round(img_h * 0.45)))
    if target_h > max_h:
        target_h = max_h
        target_w = max(1, int(round(wm.width * target_h / max(1, wm.height))))

    wm_resized = wm.resize((target_w, target_h), Image.Resampling.LANCZOS)
    x, y = _compute_placement((img_w, img_h), (target_w, target_h), config.position)

    mean_luma = _corner_mean_luminance(img, (x, y, x + target_w, y + target_h))

    if mean_luma > 0.55:
        t = _clamp((mean_luma - 0.55) / 0.30, 0.0, 1.0)
        shadow_strength = (0.42 + 0.26 * t) * opacity
        blur_radius = max(1.5, img_w * 0.0032)
        dx = max(1, int(round(img_w * 0.0012)))
        dy = max(1, int(round(img_w * 0.0016)))
    else:
        shadow_strength = 0.12 * opacity
        blur_radius = max(1.0, img_w * 0.0018)
        dx = max(1, int(round(img_w * 0.0008)))
        dy = max(1, int(round(img_w * 0.0010)))

    orig_mode = img.mode
    base = img.convert("RGBA")

    # Build padded shadow patch from watermark alpha so blur never clips at tile edges.
    pad = max(4, int(round(blur_radius * 3.0)) + max(dx, dy) + 2)
    alpha_mask = wm_resized.getchannel("A")
    shadow_alpha = Image.new("L", (target_w + pad * 2, target_h + pad * 2), 0)
    shadow_alpha.paste(alpha_mask, (pad + dx, pad + dy))
    shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    if shadow_strength < 1.0:
        shadow_alpha = shadow_alpha.point(lambda p: int(round(p * shadow_strength)))

    shadow_patch = Image.new("RGBA", shadow_alpha.size, (0, 0, 0, 0))
    shadow_patch.putalpha(shadow_alpha)

    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow_layer.paste(shadow_patch, (x - pad, y - pad))
    composited = Image.alpha_composite(base, shadow_layer)

    if opacity < 1.0:
        r, g, b, a = wm_resized.split()
        a = a.point(lambda p: int(round(p * opacity)))
        wm_resized = Image.merge("RGBA", (r, g, b, a))

    wm_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    wm_layer.paste(wm_resized, (x, y))
    composited = Image.alpha_composite(composited, wm_layer)

    if orig_mode == "RGBA":
        return composited, None
    return composited.convert("RGB"), None
