"""Configuration dataclass, JSON persistence, and Windows startup helper."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Tuple

from .paths import default_output_dir, detect_vrchat_photo_dir, get_app_config_path
from .watermark import WATERMARK_POSITIONS

STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_VALUE_NAME = "VRC-Darkroom"


def _default_watch_dir() -> Path:
    return detect_vrchat_photo_dir()


def _default_output_dir() -> Path:
    return default_output_dir()


@dataclass
class OptimizerConfig:
    """Configuration for image optimization, folder watching, and desktop UI."""

    watch_dir: Path = field(default_factory=_default_watch_dir)
    output_dir: Path = field(default_factory=_default_output_dir)
    target_size: Optional[Tuple[int, int]] = (2560, 1440)
    allow_portrait: bool = True
    style: str = "adaptive_airy"
    output_format: str = "PNG"
    png_compress_level: int = 6
    jpeg_quality: int = 92
    preserve_subfolders: bool = True
    preserve_metadata: bool = True
    preserve_timestamps: bool = True
    bloom_scale: float = 1.0
    sharpness_scale: float = 1.0
    strength_scale: float = 1.0
    auto_strength: bool = True
    frame_style: str = "none"
    show_frame_author: bool = False
    file_ready_timeout: float = 15.0
    settle_seconds: float = 1.2
    minimize_to_tray: bool = True
    auto_start_watching: bool = False
    language: str = "en"
    theme: str = "dark"
    season: str = "spring"
    metadata_mode: str = "archive"
    vr_overlay_enabled: bool = True
    vr_toggle_binding: str = "right_a"
    highlight_protection: bool = True
    watermark_enabled: bool = False
    watermark_path: str = ""
    watermark_position: str = "bottom-right"
    watermark_scale: float = 0.20
    watermark_opacity: float = 0.85

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-compatible dictionary."""
        return {
            "watch_dir": str(self.watch_dir),
            "output_dir": str(self.output_dir),
            "target_size": list(self.target_size) if self.target_size else None,
            "allow_portrait": self.allow_portrait,
            "style": self.style,
            "output_format": self.output_format,
            "png_compress_level": self.png_compress_level,
            "jpeg_quality": self.jpeg_quality,
            "preserve_subfolders": self.preserve_subfolders,
            "metadata_mode": self.metadata_mode,
            "preserve_metadata": self.preserve_metadata,
            "preserve_timestamps": self.preserve_timestamps,
            "bloom_scale": self.bloom_scale,
            "sharpness_scale": self.sharpness_scale,
            "strength_scale": self.strength_scale,
            "auto_strength": self.auto_strength,
            "highlight_protection": self.highlight_protection,
            "frame_style": self.frame_style,
            "show_frame_author": self.show_frame_author,
            "file_ready_timeout": self.file_ready_timeout,
            "settle_seconds": self.settle_seconds,
            "minimize_to_tray": self.minimize_to_tray,
            "auto_start_watching": self.auto_start_watching,
            "language": self.language,
            "theme": self.theme,
            "season": self.season,
            "vr_overlay_enabled": self.vr_overlay_enabled,
            "vr_toggle_binding": self.vr_toggle_binding,
            "watermark_enabled": self.watermark_enabled,
            "watermark_path": self.watermark_path,
            "watermark_position": self.watermark_position,
            "watermark_scale": self.watermark_scale,
            "watermark_opacity": self.watermark_opacity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OptimizerConfig":
        """Deserialize configuration from a dictionary, applying safe defaults."""
        defaults = cls()
        style = str(data.get("style", defaults.style))
        style = {"dreamy_film": "dream", "cinematic_vivid": "film"}.get(style, style)
        raw_size = data.get("target_size", defaults.target_size)
        target_size: Optional[Tuple[int, int]]
        if raw_size is None:
            target_size = None
        elif isinstance(raw_size, (list, tuple)) and len(raw_size) == 2:
            target_size = (int(raw_size[0]), int(raw_size[1]))
        else:
            target_size = defaults.target_size

        return cls(
            watch_dir=Path(data.get("watch_dir", defaults.watch_dir)),
            output_dir=Path(data.get("output_dir", defaults.output_dir)),
            target_size=target_size,
            allow_portrait=bool(data.get("allow_portrait", defaults.allow_portrait)),
            style=style,
            output_format=str(data.get("output_format", defaults.output_format)).upper(),
            png_compress_level=max(
                0, min(9, int(data.get("png_compress_level", defaults.png_compress_level)))
            ),
            jpeg_quality=max(
                10, min(100, int(data.get("jpeg_quality", defaults.jpeg_quality)))
            ),
            preserve_subfolders=bool(
                data.get("preserve_subfolders", defaults.preserve_subfolders)
            ),
            metadata_mode=data.get("metadata_mode", "archive"),
            preserve_metadata=bool(
                data.get("preserve_metadata", defaults.preserve_metadata)
            ),
            preserve_timestamps=bool(
                data.get("preserve_timestamps", defaults.preserve_timestamps)
            ),
            bloom_scale=float(data.get("bloom_scale", defaults.bloom_scale)),
            sharpness_scale=float(
                data.get("sharpness_scale", defaults.sharpness_scale)
            ),
            strength_scale=max(
                0.5,
                min(1.8, float(data.get("strength_scale", defaults.strength_scale))),
            ),
            auto_strength=bool(data.get("auto_strength", defaults.auto_strength)),
            highlight_protection=bool(data.get("highlight_protection", True)),
            frame_style=(
                str(data.get("frame_style", defaults.frame_style)).lower()
                if str(data.get("frame_style", defaults.frame_style)).lower()
                in ("none", "classic_white", "darkroom_black", "blurred_glass")
                else defaults.frame_style
            ),
            show_frame_author=bool(
                data.get("show_frame_author", defaults.show_frame_author)
            ),
            file_ready_timeout=float(
                data.get("file_ready_timeout", defaults.file_ready_timeout)
            ),
            settle_seconds=float(data.get("settle_seconds", defaults.settle_seconds)),
            minimize_to_tray=bool(
                data.get("minimize_to_tray", defaults.minimize_to_tray)
            ),
            auto_start_watching=bool(
                data.get("auto_start_watching", defaults.auto_start_watching)
            ),
            language=(
                str(data.get("language", defaults.language)).lower()
                if str(data.get("language", defaults.language)).lower()
                in ("en", "zh", "ja")
                else defaults.language
            ),
            theme=(
                str(data.get("theme", defaults.theme)).lower()
                if str(data.get("theme", defaults.theme)).lower() in ("dark", "light")
                else defaults.theme
            ),
            season=(
                str(data.get("season", defaults.season)).lower()
                if str(data.get("season", defaults.season)).lower()
                in ("spring", "summer", "autumn", "winter")
                else defaults.season
            ),
            vr_overlay_enabled=bool(
                data.get("vr_overlay_enabled", defaults.vr_overlay_enabled)
            ),
            vr_toggle_binding=(
                str(data.get("vr_toggle_binding", defaults.vr_toggle_binding)).lower()
                if str(data.get("vr_toggle_binding", defaults.vr_toggle_binding)).lower()
                in ("right_a", "right_b", "left_x", "left_y", "grip_a")
                else defaults.vr_toggle_binding
            ),
            watermark_enabled=bool(
                data.get("watermark_enabled", defaults.watermark_enabled)
            ),
            watermark_path=str(data.get("watermark_path", defaults.watermark_path)).strip(),
            watermark_position=(
                str(data.get("watermark_position", defaults.watermark_position)).lower()
                if str(data.get("watermark_position", defaults.watermark_position)).lower()
                in WATERMARK_POSITIONS
                else defaults.watermark_position
            ),
            watermark_scale=max(
                0.10,
                min(0.35, float(data.get("watermark_scale", defaults.watermark_scale))),
            ),
            watermark_opacity=max(
                0.30,
                min(1.00, float(data.get("watermark_opacity", defaults.watermark_opacity))),
            ),
        )


def save_config(config: OptimizerConfig, path: Optional[Path] = None) -> Path:
    """Persist configuration to JSON and return the written path."""
    target = path or get_app_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(config.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def load_config(path: Optional[Path] = None) -> OptimizerConfig:
    """Load configuration from JSON, falling back to auto-detected defaults."""
    target = path or get_app_config_path()
    if not target.is_file():
        return OptimizerConfig(metadata_mode="share")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return OptimizerConfig.from_dict(data)
    except Exception:
        pass
    return OptimizerConfig(metadata_mode="share")


def is_windows_startup_enabled() -> bool:
    """Return True if VRC-Darkroom is registered in HKCU Run."""
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ
        ) as key:
            val, _ = winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
            return bool(val)
    except OSError:
        return False


def set_windows_startup(enabled: bool, executable_cmd: str) -> None:
    """Enable or disable VRC-Darkroom launch on Windows startup."""
    if os.name != "nt":
        return
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        if enabled:
            winreg.SetValueEx(
                key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, executable_cmd
            )
        else:
            try:
                winreg.DeleteValue(key, STARTUP_VALUE_NAME)
            except FileNotFoundError:
                pass
