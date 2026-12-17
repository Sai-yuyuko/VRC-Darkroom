"""VRCX photo metadata extraction and Leica/glassmorphic frame renderer.

Supports four frame styles:
- ``none``: Returns the graded image unchanged.
- ``classic_white``: Minimalist Fuji/Leica-style white print border.
- ``darkroom_black``: Deep charcoal border with warm accent dot.
- ``blurred_glass``: Gaussian-blurred ambient backdrop with rounded card & shadow.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

FRAME_STYLES = {
    "none": "None",
    "classic_white": "Classic White",
    "darkroom_black": "Darkroom Black",
    "blurred_glass": "Blurred Glass",
}

_VRC_FILENAME_RE = re.compile(
    r"VRChat_(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})"
)


@dataclass
class PhotoMetadata:
    """Extracted VRCX/VRChat display metadata for photo framing."""

    world_name: str = "VRChat"
    author_name: Optional[str] = None
    taken_at: str = ""
    resolution: str = ""


@dataclass
class FrameConfig:
    """Configuration for photo frame rendering."""

    style: str = "none"
    show_author: bool = False
    preset_label: str = "Adaptive Airy"
    brand_label: str = "VRC-Darkroom"
    camera_label: str = "VRChat Camera"
    font_bold_path: Optional[Path] = None
    font_regular_path: Optional[Path] = None


def extract_vrcx_metadata(
    img: Image.Image, src_path: Optional[Path] = None
) -> PhotoMetadata:
    """Safely extract world name, author, timestamp, and resolution.

    Never reads or exposes the ``players`` list from VRCX metadata to protect
    friends' privacy. Falls back to VRChat filename timestamp or file mtime.
    """
    world_name = "VRChat"
    author_name: Optional[str] = None

    raw_desc = img.info.get("Description")
    if isinstance(raw_desc, str) and raw_desc.strip().startswith("{"):
        try:
            data = json.loads(raw_desc)
            if isinstance(data, dict):
                world = data.get("world")
                if isinstance(world, dict) and world.get("name"):
                    world_name = str(world["name"]).strip()
                author = data.get("author")
                if isinstance(author, dict) and author.get("displayName"):
                    author_name = str(author["displayName"]).strip()
        except Exception:
            pass

    taken_at = ""
    if src_path is not None:
        m = _VRC_FILENAME_RE.search(src_path.name)
        if m:
            y, mo, d, hh, mm, _ss = m.groups()
            taken_at = f"{y}.{mo}.{d}  {hh}:{mm}"
        elif src_path.exists():
            dt = datetime.fromtimestamp(src_path.stat().st_mtime)
            taken_at = dt.strftime("%Y.%m.%d  %H:%M")

    if not taken_at:
        taken_at = datetime.now().strftime("%Y.%m.%d  %H:%M")

    resolution = f"{img.width} × {img.height}"
    return PhotoMetadata(
        world_name=world_name,
        author_name=author_name,
        taken_at=taken_at,
        resolution=resolution,
    )


def _find_system_font(bold: bool = False) -> Optional[str]:
    """Locate a system font with strong CJK (Japanese/Chinese/English) coverage."""
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if bold:
        candidates = [
            win_fonts / "YuGothB.ttc",
            win_fonts / "meiryob.ttc",
            win_fonts / "msyhbd.ttc",
            win_fonts / "seguisb.ttf",
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
            Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ]
    else:
        candidates = [
            win_fonts / "YuGothR.ttc",
            win_fonts / "meiryo.ttc",
            win_fonts / "msyh.ttc",
            win_fonts / "segoeui.ttf",
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None


def _load_font(
    size: int, bold: bool = False, custom_path: Optional[Path] = None
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_file = (
        str(custom_path)
        if custom_path and custom_path.exists()
        else _find_system_font(bold=bold)
    )
    if font_file:
        try:
            return ImageFont.truetype(font_file, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> str:
    """Truncate long world names with an ellipsis so they never overlap EXIF text."""
    if max_width <= 20:
        return ""
    if draw.textbbox((0, 0), text, font=font)[2] <= max_width:
        return text
    ellipsis = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textbbox((0, 0), text[:mid] + ellipsis, font=font)[2] <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ellipsis


def _build_subtitle(meta: PhotoMetadata, cfg: FrameConfig) -> str:
    parts = [cfg.brand_label]
    if cfg.preset_label:
        parts.append(cfg.preset_label)
    if cfg.show_author and meta.author_name:
        parts.append(f"Photo by {meta.author_name}")
    return "  ·  ".join(parts)


def _render_classic_frame(
    img: Image.Image,
    meta: PhotoMetadata,
    cfg: FrameConfig,
    dark: bool = False,
) -> Image.Image:
    photo = img.convert("RGB")
    w, h = photo.size
    unit = min(w, h)

    pad = max(18, int(unit * 0.032))
    footer_h = max(76, int(unit * 0.135))

    bg = (22, 22, 26) if dark else (250, 249, 246)
    fg_main = (242, 242, 245) if dark else (28, 28, 32)
    fg_sub = (150, 152, 160) if dark else (118, 120, 126)
    accent = (224, 155, 102) if dark else (196, 82, 58)
    div_col = (60, 62, 70) if dark else (220, 218, 214)

    canvas = Image.new("RGB", (w + pad * 2, h + pad + footer_h), bg)
    canvas.paste(photo, (pad, pad))

    draw = ImageDraw.Draw(canvas)
    f_title = _load_font(
        max(18, int(footer_h * 0.28)), bold=True, custom_path=cfg.font_bold_path
    )
    f_sub = _load_font(
        max(12, int(footer_h * 0.17)), bold=False, custom_path=cfg.font_regular_path
    )
    f_meta = _load_font(
        max(14, int(footer_h * 0.20)), bold=True, custom_path=cfg.font_bold_path
    )
    f_date = _load_font(
        max(12, int(footer_h * 0.17)), bold=False, custom_path=cfg.font_regular_path
    )

    res_text = f"{cfg.camera_label}  |  {meta.resolution}"
    date_text = meta.taken_at
    sub_left = _build_subtitle(meta, cfg)

    y_top = pad + h + int(footer_h * 0.21)
    y_sub = y_top + int(footer_h * 0.36)

    rx = pad + w - max(4, int(pad * 0.15))
    w1 = draw.textbbox((0, 0), res_text, font=f_meta)[2]
    w2 = draw.textbbox((0, 0), date_text, font=f_date)[2]
    right_block_w = max(w1, w2)
    draw.text((rx - w1, y_top + int(footer_h * 0.04)), res_text, fill=fg_main, font=f_meta)
    draw.text((rx - w2, y_sub), date_text, fill=fg_sub, font=f_date)

    div_gap = max(14, int(unit * 0.022))
    div_x = rx - right_block_w - div_gap
    draw.line(
        [(div_x, y_top + int(footer_h * 0.06)), (div_x, y_sub + int(footer_h * 0.18))],
        fill=div_col,
        width=max(2, int(unit * 0.002)),
    )

    dot_r = max(4, int(footer_h * 0.055))
    dot_cx = pad + dot_r + 2
    dot_cy = y_top + int(footer_h * 0.15)
    draw.ellipse(
        [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r], fill=accent
    )

    left_x = dot_cx + dot_r + max(10, int(unit * 0.014))
    max_left_w = max(80, div_x - left_x - div_gap)
    world_display = _truncate_text(draw, meta.world_name, f_title, max_left_w)
    sub_display = _truncate_text(draw, sub_left, f_sub, max_left_w)

    draw.text((left_x, y_top), world_display, fill=fg_main, font=f_title)
    draw.text((left_x, y_sub), sub_display, fill=fg_sub, font=f_sub)

    return canvas


def _render_blurred_glass_frame(
    img: Image.Image,
    meta: PhotoMetadata,
    cfg: FrameConfig,
) -> Image.Image:
    photo = img.convert("RGB")
    w, h = photo.size
    unit = min(w, h)

    margin_x = max(48, int(unit * 0.11))
    margin_top = max(40, int(unit * 0.085))
    footer_h = max(108, int(unit * 0.185))

    cw = w + margin_x * 2
    ch = h + margin_top + footer_h

    # Downsample before Gaussian blur for 5x+ faster backdrop rendering
    small_w = max(160, cw // 4)
    small_h = max(120, ch // 4)
    bg = (
        photo.resize((small_w, small_h), Image.Resampling.BILINEAR)
        .filter(ImageFilter.GaussianBlur(radius=max(12.0, small_w * 0.055)))
        .resize((cw, ch), Image.Resampling.BILINEAR)
    )
    bg = ImageEnhance.Brightness(bg).enhance(0.60)
    bg = ImageEnhance.Color(bg).enhance(1.15)
    canvas = bg.convert("RGBA")

    radius = max(14, int(unit * 0.022))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, h], radius=radius, fill=255)

    px, py = margin_x, margin_top

    s_scale = 4
    sw, sh = max(64, cw // s_scale), max(64, ch // s_scale)
    shadow_small = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    offset_y = max(4, int(unit * 0.018) // s_scale)
    ImageDraw.Draw(shadow_small).rounded_rectangle(
        [
            px // s_scale,
            py // s_scale + offset_y,
            (px + w) // s_scale,
            (py + h) // s_scale + offset_y,
        ],
        radius=max(4, radius // s_scale),
        fill=(0, 0, 0, 160),
    )
    shadow = shadow_small.filter(
        ImageFilter.GaussianBlur(radius=max(5.0, sw * 0.018))
    ).resize((cw, ch), Image.Resampling.BILINEAR)
    canvas = Image.alpha_composite(canvas, shadow)

    photo_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    photo_layer.paste(photo.convert("RGBA"), (px, py), mask)
    canvas = Image.alpha_composite(canvas, photo_layer)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [px, py, px + w, py + h],
        radius=radius,
        outline=(255, 255, 255, 58),
        width=max(2, int(unit * 0.002)),
    )

    f_title = _load_font(
        max(20, int(footer_h * 0.24)), bold=True, custom_path=cfg.font_bold_path
    )
    f_sub = _load_font(
        max(13, int(footer_h * 0.14)), bold=False, custom_path=cfg.font_regular_path
    )
    f_meta = _load_font(
        max(15, int(footer_h * 0.17)), bold=True, custom_path=cfg.font_bold_path
    )
    f_date = _load_font(
        max(13, int(footer_h * 0.14)), bold=False, custom_path=cfg.font_regular_path
    )

    res_text = f"{cfg.camera_label}  |  {meta.resolution}"
    date_text = meta.taken_at
    sub_left = _build_subtitle(meta, cfg)

    ty = py + h + int(footer_h * 0.24)
    y_sub = ty + int(footer_h * 0.30)

    rx = px + w - 4
    w1 = draw.textbbox((0, 0), res_text, font=f_meta)[2]
    w2 = draw.textbbox((0, 0), date_text, font=f_date)[2]
    draw.text(
        (rx - w1, ty + int(footer_h * 0.04)),
        res_text,
        fill=(255, 255, 255, 240),
        font=f_meta,
    )
    draw.text((rx - w2, y_sub), date_text, fill=(225, 228, 238, 195), font=f_date)

    left_x = px + 4
    max_left_w = max(80, rx - max(w1, w2) - left_x - max(24, int(unit * 0.03)))
    world_display = _truncate_text(draw, meta.world_name, f_title, max_left_w)
    sub_display = _truncate_text(draw, sub_left, f_sub, max_left_w)

    draw.text((left_x, ty), world_display, fill=(255, 255, 255, 248), font=f_title)
    draw.text((left_x, y_sub), sub_display, fill=(225, 228, 238, 195), font=f_sub)

    return canvas.convert("RGB")


def apply_photo_frame(
    img: Image.Image,
    metadata: PhotoMetadata,
    config: FrameConfig,
) -> Image.Image:
    """Render the configured photo frame around a graded image."""
    style = (config.style or "none").lower()
    if style == "none":
        return img
    if style == "classic_white":
        return _render_classic_frame(img, metadata, config, dark=False)
    if style == "darkroom_black":
        return _render_classic_frame(img, metadata, config, dark=True)
    if style == "blurred_glass":
        return _render_blurred_glass_frame(img, metadata, config)
    raise ValueError(
        f"Unsupported frame style: {style}. Available: {list(FRAME_STYLES)}"
    )
