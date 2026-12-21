"""Lightweight SteamVR (OpenVR) floating overlay for VRC-Darkroom.

Allows PCVR players to toggle a Hakugyokurou-themed control panel in VR using
a remappable controller shortcut (default: double-tap Right A), switch the 3
color-grading presets and 4 photo frames, toggle watching, and see live scene
classification feedback — synced 1:1 with the desktop app's fonts, language,
dark/light theme, and seasonal palette.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PANEL_WIDTH_PX = 760
PANEL_HEIGHT_PX = 460
PANEL_WIDTH_M = 0.30
PANEL_HEIGHT_M = PANEL_WIDTH_M * PANEL_HEIGHT_PX / PANEL_WIDTH_PX
HMD_FALLBACK_WIDTH_M = 0.52
HMD_FALLBACK_HEIGHT_M = HMD_FALLBACK_WIDTH_M * PANEL_HEIGHT_PX / PANEL_WIDTH_PX
POINTER_PITCH_DEG = -38.0
LASER_WIDTH_M = 0.008
LASER_LENGTH_M = 0.54
CURSOR_WIDTH_M = 0.016
PANEL_SWAP_OVERLAP_SEC = 0.045

VR_BINDINGS: tuple[str, ...] = ("right_a", "right_b", "left_x", "left_y", "grip_a")

# OpenVR button bitmasks (matches openvr.k_EButton_*)
BTN_A_MASK = 1 << 7
BTN_MENU_MASK = 1 << 1  # B on right controller, Y on left controller
BTN_GRIP_MASK = 1 << 2
BTN_TRIGGER_MASK = 1 << 33


@dataclass(frozen=True)
class ThemePalette:
    """Color palette transcribed from vrc_darkroom/web/style.css."""

    bg_base: tuple[int, int, int, int]
    surface: tuple[int, int, int, int]
    surface_strong: tuple[int, int, int, int]
    border: tuple[int, int, int, int]
    text_primary: tuple[int, int, int, int]
    text_secondary: tuple[int, int, int, int]
    text_muted: tuple[int, int, int, int]
    sakura: tuple[int, int, int, int]
    sakura_soft: tuple[int, int, int, int]
    cta_fill: tuple[int, int, int, int]
    cta_text: tuple[int, int, int, int]
    cerulean: tuple[int, int, int, int]


PALETTES: dict[tuple[str, str], ThemePalette] = {
    ("spring", "dark"): ThemePalette(
        bg_base=(18, 16, 32, 238),
        surface=(28, 24, 48, 224),
        surface_strong=(20, 16, 36, 236),
        border=(244, 182, 208, 72),
        text_primary=(247, 242, 250, 255),
        text_secondary=(190, 181, 208, 255),
        text_muted=(147, 137, 170, 255),
        sakura=(245, 169, 199, 255),
        sakura_soft=(245, 169, 199, 44),
        cta_fill=(232, 143, 181, 255),
        cta_text=(22, 16, 36, 255),
        cerulean=(141, 189, 247, 255),
    ),
    ("spring", "light"): ThemePalette(
        bg_base=(250, 244, 248, 242),
        surface=(255, 255, 255, 228),
        surface_strong=(248, 242, 249, 238),
        border=(186, 120, 154, 78),
        text_primary=(37, 28, 54, 255),
        text_secondary=(62, 50, 86, 255),
        text_muted=(85, 73, 109, 255),
        sakura=(184, 60, 114, 255),
        sakura_soft=(184, 60, 114, 34),
        cta_fill=(198, 75, 128, 255),
        cta_text=(255, 255, 255, 255),
        cerulean=(44, 98, 176, 255),
    ),
    ("summer", "dark"): ThemePalette(
        bg_base=(9, 27, 35, 238),
        surface=(12, 34, 44, 224),
        surface_strong=(9, 26, 35, 236),
        border=(130, 228, 203, 74),
        text_primary=(238, 250, 246, 255),
        text_secondary=(182, 212, 205, 255),
        text_muted=(132, 171, 162, 255),
        sakura=(130, 228, 203, 255),
        sakura_soft=(130, 228, 203, 42),
        cta_fill=(123, 224, 197, 255),
        cta_text=(6, 33, 28, 255),
        cerulean=(145, 200, 255, 255),
    ),
    ("summer", "light"): ThemePalette(
        bg_base=(239, 250, 246, 242),
        surface=(255, 255, 255, 228),
        surface_strong=(240, 250, 246, 238),
        border=(18, 128, 108, 76),
        text_primary=(16, 42, 39, 255),
        text_secondary=(40, 75, 70, 255),
        text_muted=(70, 105, 99, 255),
        sakura=(8, 118, 97, 255),
        sakura_soft=(8, 118, 97, 34),
        cta_fill=(13, 141, 117, 255),
        cta_text=(255, 255, 255, 255),
        cerulean=(30, 98, 168, 255),
    ),
    ("autumn", "dark"): ThemePalette(
        bg_base=(33, 21, 28, 238),
        surface=(44, 27, 34, 224),
        surface_strong=(34, 21, 27, 236),
        border=(242, 171, 129, 74),
        text_primary=(251, 243, 238, 255),
        text_secondary=(216, 192, 180, 255),
        text_muted=(172, 142, 130, 255),
        sakura=(242, 171, 129, 255),
        sakura_soft=(242, 171, 129, 42),
        cta_fill=(238, 158, 114, 255),
        cta_text=(34, 18, 12, 255),
        cerulean=(242, 201, 119, 255),
    ),
    ("autumn", "light"): ThemePalette(
        bg_base=(255, 246, 235, 242),
        surface=(255, 252, 248, 228),
        surface_strong=(251, 243, 234, 238),
        border=(176, 92, 56, 76),
        text_primary=(48, 28, 22, 255),
        text_secondary=(84, 55, 45, 255),
        text_muted=(118, 85, 73, 255),
        sakura=(162, 71, 38, 255),
        sakura_soft=(162, 71, 38, 34),
        cta_fill=(184, 83, 47, 255),
        cta_text=(255, 255, 255, 255),
        cerulean=(154, 101, 16, 255),
    ),
    ("winter", "dark"): ThemePalette(
        bg_base=(16, 24, 44, 238),
        surface=(22, 32, 56, 224),
        surface_strong=(16, 24, 42, 236),
        border=(173, 218, 255, 74),
        text_primary=(242, 247, 253, 255),
        text_secondary=(192, 207, 228, 255),
        text_muted=(142, 162, 191, 255),
        sakura=(173, 218, 255, 255),
        sakura_soft=(173, 218, 255, 42),
        cta_fill=(157, 209, 255, 255),
        cta_text=(13, 25, 44, 255),
        cerulean=(199, 190, 248, 255),
    ),
    ("winter", "light"): ThemePalette(
        bg_base=(242, 247, 253, 242),
        surface=(255, 255, 255, 228),
        surface_strong=(238, 245, 252, 238),
        border=(68, 114, 168, 76),
        text_primary=(23, 36, 58, 255),
        text_secondary=(50, 70, 102, 255),
        text_muted=(82, 104, 138, 255),
        sakura=(50, 102, 160, 255),
        sakura_soft=(50, 102, 160, 34),
        cta_fill=(60, 116, 180, 255),
        cta_text=(255, 255, 255, 255),
        cerulean=(89, 78, 158, 255),
    ),
}

_VR_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "status_idle": "Idle",
        "status_watching": "Watching",
        "processed": "Processed: {count}",
        "section_style": "Preset Style",
        "section_frame": "Photo Frame (VRCX)",
        "private_note": "Private mode disables frames",
        "style_adaptive_airy": "Airy",
        "style_natural": "Natural",
        "style_film": "Film",
        "style_dream": "Dream",
        "style_none": "Original",
        "frame_none": "None",
        "frame_classic_white": "Classic White",
        "frame_darkroom_black": "Darkroom Black",
        "frame_blurred_glass": "Blurred Glass",
        "start_watching": "Start Watching",
        "stop_watching": "Stop Watching",
        "wm_on": "Watermark: ON",
        "wm_off": "Watermark: OFF",
        "no_scene": "Ready — waiting for next photo",
        "bind_right_a": "Double-tap Right A",
        "bind_right_b": "Double-tap Right B",
        "bind_left_x": "Double-tap Left X",
        "bind_left_y": "Double-tap Left Y",
        "bind_grip_a": "Right Grip + A",
    },
    "zh": {
        "status_idle": "待机中",
        "status_watching": "监听中",
        "processed": "已处理: {count}",
        "section_style": "调色预设",
        "section_frame": "VRCX 摄影边框",
        "private_note": "隐私模式已禁用边框",
        "style_adaptive_airy": "通透",
        "style_natural": "自然",
        "style_film": "胶片",
        "style_dream": "梦幻",
        "style_none": "无 · 原图",
        "frame_none": "无边框",
        "frame_classic_white": "极简纯白",
        "frame_darkroom_black": "暗房深黑",
        "frame_blurred_glass": "毛玻璃悬浮",
        "start_watching": "开始监听",
        "stop_watching": "停止监听",
        "wm_on": "水印: 开",
        "wm_off": "水印: 关",
        "no_scene": "就绪 — 等待下一张照片",
        "bind_right_a": "双击右手 A",
        "bind_right_b": "双击右手 B",
        "bind_left_x": "双击左手 X",
        "bind_left_y": "双击左手 Y",
        "bind_grip_a": "右手握持 + A",
    },
    "ja": {
        "status_idle": "待機中",
        "status_watching": "監視中",
        "processed": "処理済み: {count}",
        "section_style": "カラープリセット",
        "section_frame": "VRCX フォトフレーム",
        "private_note": "非公開モード中はフレーム無効",
        "style_adaptive_airy": "クリア",
        "style_natural": "自然",
        "style_film": "フィルム",
        "style_dream": "ドリーム",
        "style_none": "なし",
        "frame_none": "なし",
        "frame_classic_white": "クラシック白",
        "frame_darkroom_black": "暗室ブラック",
        "frame_blurred_glass": "すりガラス",
        "start_watching": "監視を開始",
        "stop_watching": "監視を停止",
        "wm_on": "透かし: ON",
        "wm_off": "透かし: OFF",
        "no_scene": "待機中 — 次の写真を待っています",
        "bind_right_a": "右 A ダブルタップ",
        "bind_right_b": "右 B ダブルタップ",
        "bind_left_x": "左 X ダブルタップ",
        "bind_left_y": "左 Y ダブルタップ",
        "bind_grip_a": "右グリップ + A",
    },
}


class DoubleTapDetector:
    """Detects double-tap or chord controller shortcuts on rising edges."""

    def __init__(self, window_sec: float = 0.42) -> None:
        self.window_sec = window_sec
        self._prev_target_down = False
        self._last_tap: Optional[float] = None

    def reset(self) -> None:
        self._prev_target_down = False
        self._last_tap = None

    def update(self, binding: str, right_mask: int, left_mask: int, now: float) -> bool:
        """Return True when the configured VR shortcut triggers."""
        key = binding if binding in VR_BINDINGS else "right_a"
        if key == "right_a":
            target_down = bool(right_mask & BTN_A_MASK)
            chord_mode = False
        elif key == "right_b":
            target_down = bool(right_mask & BTN_MENU_MASK)
            chord_mode = False
        elif key == "left_x":
            target_down = bool(left_mask & BTN_A_MASK)
            chord_mode = False
        elif key == "left_y":
            target_down = bool(left_mask & BTN_MENU_MASK)
            chord_mode = False
        else:  # grip_a
            target_down = bool(right_mask & BTN_A_MASK)
            chord_mode = True

        rising = target_down and not self._prev_target_down
        self._prev_target_down = target_down
        if not rising:
            return False

        if chord_mode:
            return bool(right_mask & BTN_GRIP_MASK)

        if self._last_tap is not None and (now - self._last_tap) <= self.window_sec:
            self._last_tap = None
            return True
        self._last_tap = now
        return False


def compute_panel_transform(
    hmd_matrix_3x4: np.ndarray,
    distance: float = 0.85,
    y_offset: float = -0.12,
) -> np.ndarray:
    """Place an upright overlay panel in front of the HMD's horizontal gaze."""
    mat = np.asarray(hmd_matrix_3x4, dtype=np.float32)
    hmd_pos = mat[:, 3]
    # OpenVR HMD forward is -Z (column 2 negated). Project onto XZ plane.
    fwd = np.array([-mat[0, 2], 0.0, -mat[2, 2]], dtype=np.float32)
    norm = float(np.linalg.norm(fwd))
    if norm < 1e-5:
        fwd = np.array([0.0, 0.0, -1.0], dtype=np.float32)
    else:
        fwd /= norm

    pos = hmd_pos + fwd * float(distance)
    pos[1] += float(y_offset)

    # Overlay +Z points toward the user so the texture faces the HMD.
    panel_z = -fwd
    panel_y = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    panel_x = np.cross(panel_y, panel_z)
    panel_x /= max(float(np.linalg.norm(panel_x)), 1e-5)

    out = np.zeros((3, 4), dtype=np.float32)
    out[:, 0] = panel_x
    out[:, 1] = panel_y
    out[:, 2] = panel_z
    out[:, 3] = pos
    return out


def compose_3x4(parent: np.ndarray, child: np.ndarray) -> np.ndarray:
    """Compose two 3x4 rigid transform matrices (parent * child)."""
    p = np.asarray(parent, dtype=np.float32)
    c = np.asarray(child, dtype=np.float32)
    out = np.zeros((3, 4), dtype=np.float32)
    out[:, :3] = p[:, :3] @ c[:, :3]
    out[:, 3] = p[:, :3] @ c[:, 3] + p[:, 3]
    return out


def compute_left_hand_offset(pitch_deg: float = -55.0) -> np.ndarray:
    """Local 3x4 transform placing the panel above the left controller like a wrist tablet."""
    rad = math.radians(pitch_deg)
    c, s = math.cos(rad), math.sin(rad)
    return np.array(
        [
            [1.0, 0.0, 0.0, 0.04],
            [0.0, c, -s, 0.11],
            [0.0, s, c, -0.02],
        ],
        dtype=np.float32,
    )


def compute_pointer_ray(
    controller_3x4: np.ndarray, pitch_deg: float = POINTER_PITCH_DEG
) -> tuple[np.ndarray, np.ndarray]:
    """Return (origin, world_dir) pitched downward to match natural Oculus pointing."""
    mat = np.asarray(controller_3x4, dtype=np.float32)
    rad = math.radians(pitch_deg)
    local_dir = np.array([0.0, math.sin(rad), -math.cos(rad)], dtype=np.float32)
    world_dir = mat[:, :3] @ local_dir
    norm = float(np.linalg.norm(world_dir))
    if norm > 1e-6:
        world_dir /= norm
    return mat[:, 3], world_dir


def compute_laser_offset(
    length_m: float = LASER_LENGTH_M, pitch_deg: float = POINTER_PITCH_DEG
) -> np.ndarray:
    """Local 3x4 transform stretching a thin beam along the pitched pointer ray."""
    rad = math.radians(pitch_deg)
    c, s = math.cos(rad), math.sin(rad)
    rx = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, c, -s, 0.0],
            [0.0, s, c, 0.0],
        ],
        dtype=np.float32,
    )
    base = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, -1.0, 0.0, -(0.04 + float(length_m) * 0.5)],
        ],
        dtype=np.float32,
    )
    return compose_3x4(rx, base)


def compute_cursor_in_panel(
    u: float,
    v: float,
    width_m: float = PANEL_WIDTH_M,
    height_m: float = PANEL_HEIGHT_M,
    z_offset: float = 0.003,
) -> np.ndarray:
    """Return a 3x4 translation in panel local space for the separate cursor overlay."""
    return np.array(
        [
            [1.0, 0.0, 0.0, (float(u) - 0.5) * float(width_m)],
            [0.0, 1.0, 0.0, (0.5 - float(v)) * float(height_m)],
            [0.0, 0.0, 1.0, float(z_offset)],
        ],
        dtype=np.float32,
    )


def render_cursor_texture(accent_rgba: tuple[int, int, int, int]) -> Image.Image:
    """Render a crisp 32x32 RGBA glowing pointer dot."""
    size = 32
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    r, g, b, _ = accent_rgba
    draw.ellipse([2, 2, size - 3, size - 3], fill=(r, g, b, 110))
    draw.ellipse([7, 7, size - 8, size - 8], fill=accent_rgba, outline=(255, 255, 255, 250), width=2)
    return img


def render_laser_texture(accent_rgba: tuple[int, int, int, int]) -> Image.Image:
    """Render an 8x720 RGBA glowing pointer beam (bright core, fades at far tip)."""
    w, h = 8, 720
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    # y=0 is far tip (top of texture), y=1 is controller origin
    length_fade = np.clip(y * 1.4, 0.0, 1.0) * np.clip((1.0 - y) * 16.0, 0.15, 1.0)
    x_dist = np.abs(np.linspace(-1.0, 1.0, w, dtype=np.float32))[None, :]
    core = np.clip(1.0 - x_dist * 1.35, 0.0, 1.0)
    glow = np.clip(1.0 - x_dist, 0.0, 1.0) ** 1.6
    r, g, b, _ = accent_rgba
    arr[..., 0] = np.clip(r * glow + (255 - r) * core * 0.65, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip(g * glow + (255 - g) * core * 0.65, 0, 255).astype(np.uint8)
    arr[..., 2] = np.clip(b * glow + (255 - b) * core * 0.65, 0, 255).astype(np.uint8)
    arr[..., 3] = np.clip((glow * 215.0 + core * 40.0) * length_fade, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def intersect_ray_panel(
    ray_origin: np.ndarray,
    ray_dir: np.ndarray,
    panel_matrix_3x4: np.ndarray,
    width_m: float = PANEL_WIDTH_M,
    height_m: float = PANEL_HEIGHT_M,
) -> Optional[tuple[float, float]]:
    """Intersect a 3D ray with the overlay quad, returning (u, v) in [0, 1]^2."""
    origin = np.asarray(ray_origin, dtype=np.float32)
    direction = np.asarray(ray_dir, dtype=np.float32)
    d_norm = float(np.linalg.norm(direction))
    if d_norm < 1e-6:
        return None
    direction = direction / d_norm

    panel = np.asarray(panel_matrix_3x4, dtype=np.float32)
    rot = panel[:, :3]
    pos = panel[:, 3]

    # Transform ray into panel local space (rot is orthonormal).
    local_o = rot.T @ (origin - pos)
    local_d = rot.T @ direction

    if abs(float(local_d[2])) < 1e-5:
        return None
    t = -float(local_o[2]) / float(local_d[2])
    if t <= 0.05 or t >= 4.0:
        return None

    hit = local_o + t * local_d
    u = 0.5 + float(hit[0]) / float(width_m)
    v = 0.5 - float(hit[1]) / float(height_m)
    if 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
        return (u, v)
    return None


def _web_fonts_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")) / "vrc_darkroom" / "web" / "fonts"
    return Path(__file__).resolve().parent / "web" / "fonts"


def _find_cjk_font(language: str, bold: bool = False) -> Optional[Path]:
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if language == "ja":
        candidates = (
            [win_fonts / "YuGothB.ttc", win_fonts / "meiryob.ttc", win_fonts / "msyhbd.ttc"]
            if bold
            else [win_fonts / "YuGothM.ttc", win_fonts / "YuGothR.ttc", win_fonts / "meiryo.ttc", win_fonts / "msyh.ttc"]
        )
    else:
        candidates = (
            [win_fonts / "msyhbd.ttc", win_fonts / "YuGothB.ttc"]
            if bold
            else [win_fonts / "msyh.ttc", win_fonts / "YuGothR.ttc"]
        )
    for path in candidates:
        if path.exists():
            return path
    return None


class VROverlayRenderer:
    """Renders the Hakugyokurou-styled VR control panel and tracks hitboxes."""

    def __init__(self) -> None:
        self._font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
        self._buttons: list[tuple[tuple[int, int, int, int], str, str]] = []
        self._fonts_dir = _web_fonts_dir()

    def _load_font(self, kind: str, size: int, language: str, text: str) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        is_ascii = text.isascii()
        if is_ascii:
            if kind == "brand":
                candidates = [self._fonts_dir / "GeosansLight.woff2", self._fonts_dir / "Exo-Light.woff2"]
                cache_key = ("brand", size)
            elif kind == "ui_bold":
                candidates = [self._fonts_dir / "Inter-Variable.woff2", self._fonts_dir / "Exo-Light.woff2"]
                cache_key = ("inter", size)
            else:
                candidates = [self._fonts_dir / "Exo-Light.woff2", self._fonts_dir / "Inter-Variable.woff2"]
                cache_key = ("exo", size)
        else:
            bold = kind in ("brand", "ui_bold")
            cjk = _find_cjk_font(language, bold=bold)
            candidates = [cjk] if cjk else []
            cache_key = (f"cjk_{language}_{bold}", size)

        if cache_key in self._font_cache:
            return self._font_cache[cache_key]

        for path in candidates:
            if path and path.exists():
                try:
                    font = ImageFont.truetype(str(path), size)
                    self._font_cache[cache_key] = font
                    return font
                except Exception:
                    continue

        fallback = ImageFont.load_default()
        self._font_cache[cache_key] = fallback
        return fallback

    def hit_test(self, u: Optional[float], v: Optional[float]) -> Optional[tuple[str, str]]:
        if u is None or v is None:
            return None
        px = u * PANEL_WIDTH_PX
        py = v * PANEL_HEIGHT_PX
        for (x0, y0, x1, y1), action, value in self._buttons:
            if x0 <= px <= x1 and y0 <= py <= y1:
                return (action, value)
        return None

    def render(
        self,
        *,
        style: str = "adaptive_airy",
        frame_style: str = "none",
        metadata_mode: str = "share",
        watermark_enabled: bool = False,
        watching: bool = False,
        processed: int = 0,
        language: str = "en",
        theme: str = "dark",
        season: str = "spring",
        last_scene_text: str = "",
        vr_toggle_binding: str = "right_a",
        hover_uv: Optional[tuple[float, float]] = None,
        hover_btn: Optional[tuple[str, str]] = None,
    ) -> Image.Image:
        lang = language if language in _VR_STRINGS else "en"
        strings = _VR_STRINGS[lang]
        pal = PALETTES.get((season, theme), PALETTES[("spring", "dark")])

        img = Image.new("RGBA", (PANEL_WIDTH_PX, PANEL_HEIGHT_PX), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Outer glassmorphic shell
        draw.rounded_rectangle(
            [4, 4, PANEL_WIDTH_PX - 5, PANEL_HEIGHT_PX - 5],
            radius=28,
            fill=pal.bg_base,
            outline=pal.border,
            width=2,
        )

        hovered = (
            hover_btn
            if hover_btn is not None
            else (self.hit_test(hover_uv[0], hover_uv[1]) if hover_uv else None)
        )
        self._buttons = []

        # Header
        draw.ellipse([28, 28, 42, 42], fill=pal.sakura)
        f_brand = self._load_font("brand", 28, lang, "VRC-Darkroom")
        draw.text((54, 18), "VRC-Darkroom", fill=pal.text_primary, font=f_brand)

        # Close button (top-right)
        close_box = (PANEL_WIDTH_PX - 64, 18, PANEL_WIDTH_PX - 22, 54)
        self._buttons.append((close_box, "close", ""))
        close_fill = pal.sakura_soft if hovered == ("close", "") else pal.surface
        draw.rounded_rectangle(close_box, radius=18, fill=close_fill, outline=pal.border, width=1)
        f_close = self._load_font("ui_bold", 20, lang, "×")
        draw.text((close_box[0] + 15, close_box[1] + 5), "×", fill=pal.text_primary, font=f_close)

        # Status & processed pills
        status_text = strings["status_watching"] if watching else strings["status_idle"]
        proc_text = strings["processed"].format(count=processed)
        f_pill = self._load_font("ui", 15, lang, status_text + proc_text)

        st_w = max(84, int(draw.textlength(status_text, font=f_pill)) + 28)
        st_box = (close_box[0] - st_w - 10, 20, close_box[0] - 10, 52)
        st_fill = pal.sakura_soft if watching else pal.surface
        st_col = pal.sakura if watching else pal.text_secondary
        draw.rounded_rectangle(st_box, radius=16, fill=st_fill, outline=pal.border, width=1)
        draw.text((st_box[0] + 14, st_box[1] + 7), status_text, fill=st_col, font=f_pill)

        pr_w = max(110, int(draw.textlength(proc_text, font=f_pill)) + 28)
        pr_box = (st_box[0] - pr_w - 10, 20, st_box[0] - 10, 52)
        draw.rounded_rectangle(pr_box, radius=16, fill=pal.surface, outline=pal.border, width=1)
        draw.text((pr_box[0] + 14, pr_box[1] + 7), proc_text, fill=pal.text_secondary, font=f_pill)

        # Section 1: Preset Style
        f_sec = self._load_font("ui_bold", 15, lang, strings["section_style"])
        draw.text((28, 72), strings["section_style"], fill=pal.text_muted, font=f_sec)

        style_items = [
            ("adaptive_airy", strings["style_adaptive_airy"]),
            ("natural", strings["style_natural"]),
            ("film", strings["style_film"]),
            ("dream", strings["style_dream"]),
            ("none", strings["style_none"]),
        ]
        self._draw_pill_row(
            draw,
            items=style_items,
            active_val=style,
            action_type="style",
            y_top=98,
            height=68,
            pal=pal,
            lang=lang,
            hovered=hovered,
            disabled=False,
        )

        # Section 2: Photo Frame (4 buttons)
        frame_header = strings["section_frame"]
        private_frames = metadata_mode == "private"
        if private_frames:
            frame_header = f"{frame_header} · {strings['private_note']}"
        draw.text((28, 190), frame_header, fill=pal.text_muted, font=f_sec)

        frame_items = [
            ("none", strings["frame_none"]),
            ("classic_white", strings["frame_classic_white"]),
            ("darkroom_black", strings["frame_darkroom_black"]),
            ("blurred_glass", strings["frame_blurred_glass"]),
        ]
        self._draw_pill_row(
            draw,
            items=frame_items,
            active_val=frame_style,
            action_type="frame",
            y_top=216,
            height=68,
            pal=pal,
            lang=lang,
            hovered=hovered,
            disabled=private_frames,
        )

        # Footer card: Watching CTA + last scene + shortcut hint
        draw.rounded_rectangle(
            [24, 312, PANEL_WIDTH_PX - 24, PANEL_HEIGHT_PX - 24],
            radius=20,
            fill=pal.surface_strong,
            outline=pal.border,
            width=1,
        )

        watch_lbl = strings["stop_watching"] if watching else strings["start_watching"]
        f_btn = self._load_font("ui_bold", 18, lang, watch_lbl)
        watch_box = (40, 332, 240, 392)
        self._buttons.append((watch_box, "toggle_watch", ""))
        is_watch_hov = hovered == ("toggle_watch", "")
        if watching:
            w_fill = pal.sakura_soft if not is_watch_hov else pal.surface
            w_text = pal.sakura
            w_outline = pal.sakura
        else:
            w_fill = pal.cta_fill
            w_text = pal.cta_text
            w_outline = pal.sakura if is_watch_hov else pal.border
        draw.rounded_rectangle(watch_box, radius=22, fill=w_fill, outline=w_outline, width=2 if is_watch_hov else 1)
        tw = draw.textlength(watch_lbl, font=f_btn)
        draw.text((watch_box[0] + (200 - tw) / 2, watch_box[1] + 18), watch_lbl, fill=w_text, font=f_btn)

        scene_msg = last_scene_text.strip() or strings["no_scene"]
        f_scene = self._load_font("ui", 16, lang, scene_msg)
        draw.text((262, 338), scene_msg[:34], fill=pal.text_primary, font=f_scene)

        bind_key = f"bind_{vr_toggle_binding if vr_toggle_binding in VR_BINDINGS else 'right_a'}"
        hint_msg = strings.get(bind_key, strings["bind_right_a"])
        f_hint = self._load_font("ui", 14, lang, hint_msg)
        draw.text((262, 370), hint_msg, fill=pal.cerulean, font=f_hint)

        # Watermark quick toggle (footer right)
        wm_box = (560, 332, 720, 392)
        self._buttons.append((wm_box, "toggle_watermark", ""))
        is_wm_hov = hovered == ("toggle_watermark", "")
        wm_lbl = strings["wm_on"] if watermark_enabled else strings["wm_off"]
        if watermark_enabled:
            wm_fill = pal.sakura_soft
            wm_outline = pal.sakura
            wm_txt = pal.sakura
            wm_w = 2
        elif is_wm_hov:
            wm_fill = pal.surface
            wm_outline = pal.cerulean
            wm_txt = pal.text_primary
            wm_w = 2
        else:
            wm_fill = pal.surface
            wm_outline = pal.border
            wm_txt = pal.text_secondary
            wm_w = 1
        draw.rounded_rectangle(wm_box, radius=18, fill=wm_fill, outline=wm_outline, width=wm_w)
        f_wm = self._load_font("ui_bold" if watermark_enabled else "ui", 16, lang, wm_lbl)
        wm_tw = draw.textlength(wm_lbl, font=f_wm)
        if wm_tw > 142:
            f_wm = self._load_font("ui_bold" if watermark_enabled else "ui", 14, lang, wm_lbl)
            wm_tw = draw.textlength(wm_lbl, font=f_wm)
        draw.text((wm_box[0] + (160 - wm_tw) / 2, wm_box[1] + 20), wm_lbl, fill=wm_txt, font=f_wm)

        # Hover laser dot
        if hover_uv is not None:
            cx = int(hover_uv[0] * PANEL_WIDTH_PX)
            cy = int(hover_uv[1] * PANEL_HEIGHT_PX)
            r = 10
            draw.ellipse([cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4], fill=pal.sakura_soft)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pal.sakura, outline=(255, 255, 255, 250), width=3)

        return img

    def _draw_pill_row(
        self,
        draw: ImageDraw.ImageDraw,
        *,
        items: list[tuple[str, str]],
        active_val: str,
        action_type: str,
        y_top: int,
        height: int,
        pal: ThemePalette,
        lang: str,
        hovered: Optional[tuple[str, str]],
        disabled: bool,
    ) -> None:
        left = 24
        right = PANEL_WIDTH_PX - 24
        gap = 12
        n = len(items)
        btn_w = (right - left - gap * (n - 1)) // n
        for idx, (val, label) in enumerate(items):
            x0 = left + idx * (btn_w + gap)
            box = (x0, y_top, x0 + btn_w, y_top + height)
            if not disabled:
                self._buttons.append((box, action_type, val))
            is_active = val == active_val
            is_hov = (not disabled) and (hovered == (action_type, val))

            if disabled:
                fill = pal.surface_strong
                outline = pal.border
                txt_col = pal.text_muted
                width = 1
            elif is_active:
                fill = pal.sakura_soft
                outline = pal.sakura
                txt_col = pal.text_primary
                width = 2
            elif is_hov:
                fill = pal.surface
                outline = pal.cerulean
                txt_col = pal.text_primary
                width = 2
            else:
                fill = pal.surface
                outline = pal.border
                txt_col = pal.text_secondary
                width = 1

            draw.rounded_rectangle(box, radius=18, fill=fill, outline=outline, width=width)
            font = self._load_font("ui_bold" if is_active else "ui", 16, lang, label)
            tw = draw.textlength(label, font=font)
            if tw > btn_w - 18:
                font = self._load_font("ui_bold" if is_active else "ui", 14, lang, label)
                tw = draw.textlength(label, font=font)
            draw.text((x0 + (btn_w - tw) / 2, y_top + (height - 20) // 2), label, fill=txt_col, font=font)


def _hmd_mat_to_numpy(mat: Any) -> np.ndarray:
    return np.array(
        [[mat.m[r][c] for c in range(4)] for r in range(3)],
        dtype=np.float32,
    )


def _numpy_to_hmd_mat(openvr_mod: Any, arr: np.ndarray) -> Any:
    mat = openvr_mod.HmdMatrix34_t()
    for r in range(3):
        for c in range(4):
            mat.m[r][c] = float(arr[r, c])
    return mat


def is_steamvr_running() -> bool:
    """Return True if SteamVR's vrserver.exe is currently running (Windows only).

    Checking before calling ``openvr.init`` prevents OpenVR from automatically
    launching SteamVR when the user is only running VRC-Darkroom on desktop.
    """
    if os.name != "nt":
        return False

    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return False
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return False
        while True:
            if entry.szExeFile.lower() == "vrserver.exe":
                return True
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
        return False
    finally:
        kernel32.CloseHandle(snap)


class PanelDoubleBuffer:
    """Ping-pong OpenVR overlay pair so textures are never uploaded to a visible overlay."""

    def __init__(
        self,
        vr_ov: Any,
        handles: tuple[Any, Any],
        overlap_sec: float = PANEL_SWAP_OVERLAP_SEC,
    ) -> None:
        self._vr_ov = vr_ov
        self._handles = handles
        self._overlap_sec = overlap_sec
        self._active_idx = 0
        self._pending_hide_idx: Optional[int] = None
        self._pending_hide_at = 0.0
        self._visible = False

    @property
    def handles(self) -> tuple[Any, Any]:
        return self._handles

    @property
    def active_handle(self) -> Any:
        return self._handles[self._active_idx]

    @property
    def can_upload(self) -> bool:
        return self._pending_hide_idx is None

    def configure_left_hand(
        self,
        openvr_mod: Any,
        left_idx: int,
        left_offset: np.ndarray,
        width_m: float,
    ) -> None:
        mat = _numpy_to_hmd_mat(openvr_mod, left_offset)
        for handle in self._handles:
            self._vr_ov.setOverlayWidthInMeters(handle, width_m)
            self._vr_ov.setOverlayTransformTrackedDeviceRelative(handle, left_idx, mat)

    def configure_absolute(
        self,
        openvr_mod: Any,
        panel_matrix: np.ndarray,
        width_m: float,
    ) -> None:
        mat = _numpy_to_hmd_mat(openvr_mod, panel_matrix)
        for handle in self._handles:
            self._vr_ov.setOverlayWidthInMeters(handle, width_m)
            self._vr_ov.setOverlayTransformAbsolute(
                handle, openvr_mod.TrackingUniverseStanding, mat
            )

    def show_initial(self, upload_fn: Callable[[Any], None]) -> None:
        self._vr_ov.hideOverlay(self._handles[0])
        self._vr_ov.hideOverlay(self._handles[1])
        self._active_idx = 0
        self._pending_hide_idx = None
        upload_fn(self._handles[0])
        self._vr_ov.setOverlaySortOrder(self._handles[0], 2)
        self._vr_ov.setOverlaySortOrder(self._handles[1], 1)
        self._vr_ov.showOverlay(self._handles[0])
        self._visible = True

    def swap(self, upload_fn: Callable[[Any], None], now: float) -> bool:
        if self._pending_hide_idx is not None:
            return False
        back_idx = 1 - self._active_idx
        front_idx = self._active_idx
        upload_fn(self._handles[back_idx])
        self._vr_ov.setOverlaySortOrder(self._handles[back_idx], 2)
        self._vr_ov.setOverlaySortOrder(self._handles[front_idx], 1)
        self._vr_ov.showOverlay(self._handles[back_idx])
        self._pending_hide_idx = front_idx
        self._pending_hide_at = now + self._overlap_sec
        self._active_idx = back_idx
        return True

    def tick_swap(self, now: float) -> None:
        if self._pending_hide_idx is not None and now >= self._pending_hide_at:
            self._vr_ov.hideOverlay(self._handles[self._pending_hide_idx])
            self._pending_hide_idx = None

    def hide_all(self) -> None:
        for handle in self._handles:
            self._vr_ov.hideOverlay(handle)
        self._pending_hide_idx = None
        self._visible = False

    def destroy(self) -> None:
        for handle in self._handles:
            try:
                self._vr_ov.destroyOverlay(handle)
            except Exception:
                pass


class VROverlayController:
    """Background SteamVR overlay loop with zero impact when SteamVR is closed."""

    def __init__(
        self,
        on_action: Callable[[str, str], None],
        on_log: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self._on_action = on_action
        self._on_log = on_log
        self._renderer = VROverlayRenderer()
        self._detector = DoubleTapDetector()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._state: dict[str, Any] = {
            "enabled": True,
            "vr_toggle_binding": "right_a",
            "style": "adaptive_airy",
            "frame_style": "none",
            "metadata_mode": "share",
            "watermark_enabled": False,
            "watching": False,
            "processed": 0,
            "language": "en",
            "theme": "dark",
            "season": "spring",
            "last_scene_text": "",
        }
        self._dirty = True
        self._visible = False
        self._attached_to_left = False
        self._left_offset = compute_left_hand_offset()
        self._laser_offset = compute_laser_offset()
        self._panel_matrix: Optional[np.ndarray] = None
        self._prev_trigger_down = False
        self._last_hover_btn: Optional[tuple[str, str]] = None
        self._last_laser_key: Optional[tuple[str, str]] = None
        self._last_cursor_key: Optional[tuple[str, str]] = None

    def update_state(self, **kwargs: Any) -> None:
        with self._lock:
            changed = False
            for k, v in kwargs.items():
                if k in self._state and self._state[k] != v:
                    self._state[k] = v
                    changed = True
            if changed:
                self._dirty = True

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="vr-overlay", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None

    def _run_loop(self) -> None:
        try:
            import openvr  # type: ignore[import-not-found]
        except Exception:
            return

        while not self._stop_event.is_set():
            with self._lock:
                enabled = bool(self._state["enabled"])
            if not enabled or not is_steamvr_running():
                self._stop_event.wait(3.0 if enabled else 0.5)
                continue

            vr_sys = None
            vr_ov = None
            ov_a = None
            ov_b = None
            panel_buf: Optional[PanelDoubleBuffer] = None
            laser_handle = None
            cursor_handle = None
            try:
                vr_sys = openvr.init(openvr.VRApplication_Overlay)
                vr_ov = openvr.VROverlay()
                ov_a = vr_ov.createOverlay("vrc.darkroom.hud.a", "VRC-Darkroom A")
                ov_b = vr_ov.createOverlay("vrc.darkroom.hud.b", "VRC-Darkroom B")
                vr_ov.setOverlayWidthInMeters(ov_a, PANEL_WIDTH_M)
                vr_ov.setOverlayWidthInMeters(ov_b, PANEL_WIDTH_M)
                vr_ov.hideOverlay(ov_a)
                vr_ov.hideOverlay(ov_b)
                panel_buf = PanelDoubleBuffer(vr_ov, (ov_a, ov_b))
                laser_handle = vr_ov.createOverlay("vrc.darkroom.laser", "VRC-Darkroom Laser")
                vr_ov.setOverlayWidthInMeters(laser_handle, LASER_WIDTH_M)
                vr_ov.setOverlaySortOrder(laser_handle, 15)
                vr_ov.hideOverlay(laser_handle)
                cursor_handle = vr_ov.createOverlay("vrc.darkroom.cursor", "VRC-Darkroom Cursor")
                vr_ov.setOverlayWidthInMeters(cursor_handle, CURSOR_WIDTH_M)
                vr_ov.setOverlaySortOrder(cursor_handle, 20)
                vr_ov.hideOverlay(cursor_handle)
                self._visible = False
                self._attached_to_left = False
                self._last_laser_key = None
                self._last_cursor_key = None
                self._detector.reset()
                self._prev_trigger_down = False
                if self._on_log:
                    self._on_log("INFO", "SteamVR overlay connected.")
            except Exception:
                try:
                    if cursor_handle is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(cursor_handle)
                    if laser_handle is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(laser_handle)
                    if ov_b is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(ov_b)
                    if ov_a is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(ov_a)
                except Exception:
                    pass
                try:
                    openvr.shutdown()
                except Exception:
                    pass
                self._stop_event.wait(3.0)
                continue

            try:
                poses_t = openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount
                poses = poses_t()
                vr_event = openvr.VREvent_t()
                last_proc_check = time.monotonic()

                while not self._stop_event.is_set():
                    with self._lock:
                        still_enabled = bool(self._state["enabled"])
                        binding = str(self._state["vr_toggle_binding"])
                    if not still_enabled:
                        if self._visible:
                            panel_buf.hide_all()
                            if laser_handle is not None:
                                vr_ov.hideOverlay(laser_handle)
                            if cursor_handle is not None:
                                vr_ov.hideOverlay(cursor_handle)
                            self._visible = False
                        break
                    now_chk = time.monotonic()
                    if now_chk - last_proc_check >= 2.0:
                        last_proc_check = now_chk
                        if not is_steamvr_running():
                            break

                    # Drain overlay/system quit events
                    should_quit = False
                    for ov_h in panel_buf.handles:
                        while True:
                            has_ev, vr_event = vr_ov.pollNextOverlayEvent(ov_h, vr_event)
                            if not has_ev:
                                break
                            if vr_event.eventType == openvr.VREvent_Quit:
                                should_quit = True
                    if should_quit:
                        break

                    right_idx = vr_sys.getTrackedDeviceIndexForControllerRole(
                        openvr.TrackedControllerRole_RightHand
                    )
                    left_idx = vr_sys.getTrackedDeviceIndexForControllerRole(
                        openvr.TrackedControllerRole_LeftHand
                    )

                    right_mask = 0
                    left_mask = 0
                    right_trigger = False
                    left_trigger = False
                    if right_idx != openvr.k_unTrackedDeviceIndexInvalid:
                        ok, st = vr_sys.getControllerState(right_idx)
                        if ok:
                            right_mask = int(st.ulButtonPressed)
                            right_trigger = bool(right_mask & BTN_TRIGGER_MASK) or float(st.rAxis[1].x) > 0.50
                    if left_idx != openvr.k_unTrackedDeviceIndexInvalid:
                        ok, st = vr_sys.getControllerState(left_idx)
                        if ok:
                            left_mask = int(st.ulButtonPressed)
                            left_trigger = bool(left_mask & BTN_TRIGGER_MASK) or float(st.rAxis[1].x) > 0.50

                    now = time.monotonic()
                    if self._detector.update(binding, right_mask, left_mask, now):
                        if self._visible:
                            panel_buf.hide_all()
                            if laser_handle is not None:
                                vr_ov.hideOverlay(laser_handle)
                            if cursor_handle is not None:
                                vr_ov.hideOverlay(cursor_handle)
                            self._visible = False
                            if self._on_log:
                                self._on_log("INFO", "VR Overlay hidden.")
                        else:
                            vr_sys.getDeviceToAbsoluteTrackingPose(
                                openvr.TrackingUniverseStanding, 0.0, poses
                            )
                            attached_left = False
                            if (
                                left_idx != openvr.k_unTrackedDeviceIndexInvalid
                                and poses[left_idx].bPoseIsValid
                            ):
                                panel_buf.configure_left_hand(
                                    openvr, left_idx, self._left_offset, PANEL_WIDTH_M
                                )
                                left_mat = _hmd_mat_to_numpy(poses[left_idx].mDeviceToAbsoluteTracking)
                                self._panel_matrix = compose_3x4(left_mat, self._left_offset)
                                attached_left = True
                            elif poses[openvr.k_unTrackedDeviceIndex_Hmd].bPoseIsValid:
                                hmd_mat = _hmd_mat_to_numpy(
                                    poses[openvr.k_unTrackedDeviceIndex_Hmd].mDeviceToAbsoluteTracking
                                )
                                self._panel_matrix = compute_panel_transform(hmd_mat)
                                panel_buf.configure_absolute(
                                    openvr, self._panel_matrix, HMD_FALLBACK_WIDTH_M
                                )

                            if self._panel_matrix is not None:
                                self._attached_to_left = attached_left
                                self._dirty = True
                                panel_buf.show_initial(
                                    lambda h: self._upload_texture(vr_ov, h, None)
                                )
                                if (
                                    laser_handle is not None
                                    and right_idx != openvr.k_unTrackedDeviceIndexInvalid
                                ):
                                    self._upload_laser(vr_ov, laser_handle)
                                    vr_ov.setOverlayTransformTrackedDeviceRelative(
                                        laser_handle,
                                        right_idx,
                                        _numpy_to_hmd_mat(openvr, self._laser_offset),
                                    )
                                    vr_ov.showOverlay(laser_handle)
                                self._visible = True
                                self._prev_trigger_down = right_trigger or left_trigger
                                if self._on_log:
                                    mode_lbl = "left hand" if attached_left else "HMD front"
                                    self._on_log("INFO", f"VR Overlay shown ({mode_lbl}).")

                    if not self._visible:
                        self._stop_event.wait(0.05)
                        continue

                    panel_buf.tick_swap(time.monotonic())

                    vr_sys.getDeviceToAbsoluteTrackingPose(
                        openvr.TrackingUniverseStanding, 0.0, poses
                    )

                    if (
                        self._attached_to_left
                        and left_idx != openvr.k_unTrackedDeviceIndexInvalid
                        and poses[left_idx].bPoseIsValid
                    ):
                        left_mat = _hmd_mat_to_numpy(poses[left_idx].mDeviceToAbsoluteTracking)
                        self._panel_matrix = compose_3x4(left_mat, self._left_offset)
                        active_w, active_h = PANEL_WIDTH_M, PANEL_HEIGHT_M
                    else:
                        active_w = PANEL_WIDTH_M if self._attached_to_left else HMD_FALLBACK_WIDTH_M
                        active_h = PANEL_HEIGHT_M if self._attached_to_left else HMD_FALLBACK_HEIGHT_M

                    # Prefer right controller for pointing; fall back to left only if not attached to left.
                    if (
                        right_idx != openvr.k_unTrackedDeviceIndexInvalid
                        and poses[right_idx].bPoseIsValid
                    ):
                        ptr_idx = right_idx
                    elif not self._attached_to_left:
                        ptr_idx = left_idx
                    else:
                        ptr_idx = openvr.k_unTrackedDeviceIndexInvalid
                    trigger_down = right_trigger if ptr_idx == right_idx else left_trigger

                    hover_uv: Optional[tuple[float, float]] = None
                    if (
                        self._panel_matrix is not None
                        and ptr_idx != openvr.k_unTrackedDeviceIndexInvalid
                        and poses[ptr_idx].bPoseIsValid
                    ):
                        cmat = _hmd_mat_to_numpy(poses[ptr_idx].mDeviceToAbsoluteTracking)
                        ray_origin, ray_dir = compute_pointer_ray(cmat)
                        hover_uv = intersect_ray_panel(
                            ray_origin, ray_dir, self._panel_matrix, active_w, active_h
                        )

                    hover_btn = (
                        self._renderer.hit_test(hover_uv[0], hover_uv[1])
                        if hover_uv
                        else None
                    )
                    if cursor_handle is not None:
                        if hover_uv is not None:
                            self._upload_cursor(vr_ov, cursor_handle)
                            c_local = compute_cursor_in_panel(
                                hover_uv[0], hover_uv[1], active_w, active_h
                            )
                            if (
                                self._attached_to_left
                                and left_idx != openvr.k_unTrackedDeviceIndexInvalid
                            ):
                                vr_ov.setOverlayTransformTrackedDeviceRelative(
                                    cursor_handle,
                                    left_idx,
                                    _numpy_to_hmd_mat(
                                        openvr, compose_3x4(self._left_offset, c_local)
                                    ),
                                )
                            elif self._panel_matrix is not None:
                                vr_ov.setOverlayTransformAbsolute(
                                    cursor_handle,
                                    openvr.TrackingUniverseStanding,
                                    _numpy_to_hmd_mat(
                                        openvr, compose_3x4(self._panel_matrix, c_local)
                                    ),
                                )
                            vr_ov.showOverlay(cursor_handle)
                        else:
                            vr_ov.hideOverlay(cursor_handle)

                    trigger_rising = trigger_down and not self._prev_trigger_down
                    self._prev_trigger_down = trigger_down

                    if trigger_rising and hover_btn is not None:
                        action, value = hover_btn
                        try:
                            vr_sys.triggerHapticPulse(ptr_idx, 0, 900)
                        except Exception:
                            pass
                        if action == "close":
                            panel_buf.hide_all()
                            if laser_handle is not None:
                                vr_ov.hideOverlay(laser_handle)
                            if cursor_handle is not None:
                                vr_ov.hideOverlay(cursor_handle)
                            self._visible = False
                            if self._on_log:
                                self._on_log("INFO", "VR Overlay hidden.")
                            continue
                        self._on_action(action, value)
                        self._dirty = True

                    if hover_btn != self._last_hover_btn:
                        if cursor_handle is not None:
                            vr_ov.setOverlayWidthInMeters(
                                cursor_handle,
                                0.021 if hover_btn is not None else CURSOR_WIDTH_M,
                            )
                        if (
                            hover_btn is not None
                            and ptr_idx != openvr.k_unTrackedDeviceIndexInvalid
                        ):
                            try:
                                vr_sys.triggerHapticPulse(ptr_idx, 0, 250)
                            except Exception:
                                pass
                        self._last_hover_btn = hover_btn

                    if self._dirty and panel_buf.can_upload:
                        panel_buf.swap(
                            lambda h: self._upload_texture(vr_ov, h, None, hover_btn=None),
                            time.monotonic(),
                        )
                        if laser_handle is not None:
                            self._upload_laser(vr_ov, laser_handle)
                        if cursor_handle is not None:
                            self._upload_cursor(vr_ov, cursor_handle)

                    self._stop_event.wait(0.022)
            except Exception as exc:
                if self._on_log:
                    self._on_log("WARN", f"SteamVR overlay error: {exc}")
            finally:
                try:
                    if cursor_handle is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(cursor_handle)
                    if laser_handle is not None and vr_ov is not None:
                        vr_ov.destroyOverlay(laser_handle)
                    if panel_buf is not None:
                        panel_buf.destroy()
                except Exception:
                    pass
                try:
                    openvr.shutdown()
                except Exception:
                    pass
                self._visible = False
                if not self._stop_event.is_set():
                    self._stop_event.wait(2.0)

    def _upload_texture(
        self,
        vr_ov: Any,
        ov_handle: Any,
        hover_uv: Optional[tuple[float, float]],
        hover_btn: Optional[tuple[str, str]] = None,
    ) -> None:
        with self._lock:
            snap = dict(self._state)
            self._dirty = False
        img = self._renderer.render(
            style=str(snap["style"]),
            frame_style=str(snap["frame_style"]),
            metadata_mode=str(snap["metadata_mode"]),
            watermark_enabled=bool(snap["watermark_enabled"]),
            watching=bool(snap["watching"]),
            processed=int(snap["processed"]),
            language=str(snap["language"]),
            theme=str(snap["theme"]),
            season=str(snap["season"]),
            last_scene_text=str(snap["last_scene_text"]),
            vr_toggle_binding=str(snap["vr_toggle_binding"]),
            hover_uv=hover_uv,
            hover_btn=hover_btn,
        )
        raw = img.tobytes("raw", "RGBA")
        buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw)
        vr_ov.setOverlayRaw(ov_handle, buf, PANEL_WIDTH_PX, PANEL_HEIGHT_PX, 4)

    def _upload_cursor(self, vr_ov: Any, cursor_handle: Any) -> None:
        with self._lock:
            key = (str(self._state["season"]), str(self._state["theme"]))
        if key == self._last_cursor_key:
            return
        pal = PALETTES.get(key, PALETTES[("spring", "dark")])
        img = render_cursor_texture(pal.sakura)
        raw = img.tobytes("raw", "RGBA")
        buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw)
        vr_ov.setOverlayRaw(cursor_handle, buf, img.width, img.height, 4)
        self._last_cursor_key = key

    def _upload_laser(self, vr_ov: Any, laser_handle: Any) -> None:
        with self._lock:
            key = (str(self._state["season"]), str(self._state["theme"]))
        if key == self._last_laser_key:
            return
        pal = PALETTES.get(key, PALETTES[("spring", "dark")])
        img = render_laser_texture(pal.sakura)
        raw = img.tobytes("raw", "RGBA")
        buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw)
        vr_ov.setOverlayRaw(laser_handle, buf, img.width, img.height, 4)
        self._last_laser_key = key
