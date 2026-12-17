"""Programmatic icon generation and Windows system-tray controller."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Optional

import pystray
from PIL import Image, ImageDraw

from .i18n import t


def create_app_icon(size: int = 64) -> Image.Image:
    """Draw a Hakugyokurou sakura-aperture icon programmatically using Pillow."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=size // 4,
        fill=(18, 16, 32, 255),
        outline=(245, 169, 199, 210),
        width=max(1, size // 32),
    )

    cx = cy = size / 2.0
    petal_outer = size * 0.36
    petal_mid = size * 0.24
    petal_inner = size * 0.08
    petal_notch = size * 0.29

    for idx in range(5):
        base_angle = math.radians(idx * 72.0 - 90.0)
        left_angle = base_angle - math.radians(22.0)
        right_angle = base_angle + math.radians(22.0)
        tip_l_angle = base_angle - math.radians(9.0)
        tip_r_angle = base_angle + math.radians(9.0)

        pts = [
            (cx + petal_inner * math.cos(base_angle), cy + petal_inner * math.sin(base_angle)),
            (cx + petal_mid * math.cos(left_angle), cy + petal_mid * math.sin(left_angle)),
            (cx + petal_outer * math.cos(tip_l_angle), cy + petal_outer * math.sin(tip_l_angle)),
            (cx + petal_notch * math.cos(base_angle), cy + petal_notch * math.sin(base_angle)),
            (cx + petal_outer * math.cos(tip_r_angle), cy + petal_outer * math.sin(tip_r_angle)),
            (cx + petal_mid * math.cos(right_angle), cy + petal_mid * math.sin(right_angle)),
        ]
        draw.polygon(pts, fill=(236, 124, 173, 255), outline=(255, 184, 213, 255))

    r_ivory = max(3, int(size * 0.11))
    r_core = max(2, int(size * 0.06))
    draw.ellipse(
        [cx - r_ivory, cy - r_ivory, cx + r_ivory, cy + r_ivory],
        fill=(255, 247, 250, 255),
    )
    draw.ellipse(
        [cx - r_core, cy - r_core, cx + r_core, cy + r_core],
        fill=(141, 189, 247, 255),
    )
    return img


def save_ico_file(dest: Path) -> Path:
    """Generate and save a multi-resolution .ico file for PyInstaller."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    base = create_app_icon(256)
    base.save(
        dest,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return dest


class TrayController:
    """System-tray controller wrapping pystray.Icon."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_toggle_watch: Callable[[], None],
        on_open_output: Callable[[], None],
        on_quit: Callable[[], None],
        is_watching_fn: Callable[[], bool],
        get_lang_fn: Callable[[], str],
    ):
        self._on_show = on_show
        self._on_toggle_watch = on_toggle_watch
        self._on_open_output = on_open_output
        self._on_quit = on_quit
        self._is_watching = is_watching_fn
        self._get_lang = get_lang_fn
        self._icon: Optional[pystray.Icon] = None

    def start(self) -> None:
        if self._icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem(
                lambda _item: t(self._get_lang(), "tray_show"),
                lambda _icon, _item: self._on_show(),
                default=True,
            ),
            pystray.MenuItem(
                lambda _item: t(
                    self._get_lang(),
                    "tray_toggle_stop" if self._is_watching() else "tray_toggle_start",
                ),
                lambda _icon, _item: self._on_toggle_watch(),
            ),
            pystray.MenuItem(
                lambda _item: t(self._get_lang(), "tray_open_output"),
                lambda _icon, _item: self._on_open_output(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda _item: t(self._get_lang(), "tray_quit"),
                lambda _icon, _item: self._on_quit(),
            ),
        )
        self._icon = pystray.Icon(
            "VRC-Darkroom",
            create_app_icon(64),
            "VRC-Darkroom",
            menu,
        )
        self._icon.run_detached()

    def refresh_menu(self) -> None:
        if self._icon is not None:
            self._icon.update_menu()

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
