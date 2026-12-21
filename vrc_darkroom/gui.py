"""Edge WebView2 (pywebview) desktop host and JS-to-Python bridge for VRC-Darkroom."""

from __future__ import annotations

import json
import os
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

import webview

from .config import (
    WATERMARK_POSITIONS,
    OptimizerConfig,
    is_windows_startup_enabled,
    load_config,
    save_config,
    set_windows_startup,
)
from .paths import default_output_dir, detect_vrchat_photo_dir
from .single_instance import SingleInstanceGuard
from .tray import TrayController
from .vr_overlay import VR_BINDINGS, VROverlayController
from .watcher import VRChatPhotoWatcher


def _web_index_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS")) / "vrc_darkroom" / "web"
    else:
        base = Path(__file__).resolve().parent / "web"
    return base / "index.html"


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    app_py = Path(__file__).resolve().parent.parent / "app.py"
    return f'"{sys.executable}" "{app_py}"'


def _dialog_mode(name: str) -> Any:
    enum_cls = getattr(webview, "FileDialog", None)
    if enum_cls is not None and hasattr(enum_cls, name):
        return getattr(enum_cls, name)
    legacy = "FOLDER_DIALOG" if name == "FOLDER" else "OPEN_DIALOG"
    return getattr(webview, legacy)


class DarkroomBridge:
    """JavaScript-callable API exposed to the WebView2 frontend.

    All internal state and Python-only lifecycle helpers MUST be prefixed with
    ``_`` so ``pywebview.util.inject_pywebview`` does not recursively traverse
    WinForms/Window objects during page load.
    """

    def __init__(self) -> None:
        self._config: OptimizerConfig = load_config()
        self._watcher: Optional[VRChatPhotoWatcher] = None
        self._window: Optional[webview.Window] = None
        self._tray: Optional[TrayController] = None
        self._processed_total = 0
        self._quitting = False
        self._vr_overlay = VROverlayController(
            on_action=self._on_vr_action,
            on_log=self._push_log,
        )
        self._sync_vr_overlay()

    def _attach_window(self, window: webview.Window) -> None:
        self._window = window

    def _attach_tray(self, tray: TrayController) -> None:
        self._tray = tray

    def _is_watching(self) -> bool:
        return bool(self._watcher and self._watcher.is_running)

    def _get_language(self) -> str:
        return self._config.language

    def _eval_js(self, script: str) -> None:
        if self._window is None or self._quitting:
            return
        try:
            self._window.evaluate_js(script)
        except Exception:
            pass

    def _sync_vr_overlay(self) -> None:
        cfg = self._config
        self._vr_overlay.update_state(
            enabled=cfg.vr_overlay_enabled,
            vr_toggle_binding=cfg.vr_toggle_binding,
            style=cfg.style,
            frame_style=cfg.frame_style,
            metadata_mode=cfg.metadata_mode if cfg.preserve_metadata else "private",
            watermark_enabled=cfg.watermark_enabled,
            watching=self._is_watching(),
            processed=self._processed_total,
            language=cfg.language,
            theme=cfg.theme,
            season=cfg.season,
        )

    def _on_vr_action(self, action_type: str, value: str) -> None:
        if action_type == "style" and value:
            self._config.style = value
            if self._is_watching() and self._watcher is not None:
                self._watcher.config = replace(self._watcher.config, style=value)
            save_config(self._config)
            self._sync_vr_overlay()
            self._push_state()
            self._push_log("INFO", f"VR Overlay -> Preset: {value}")
        elif action_type == "frame" and value:
            self._config.frame_style = value
            if self._is_watching() and self._watcher is not None:
                self._watcher.config = replace(self._watcher.config, frame_style=value)
            save_config(self._config)
            self._sync_vr_overlay()
            self._push_state()
            self._push_log("INFO", f"VR Overlay -> Frame: {value}")
        elif action_type == "toggle_watermark":
            new_val = not self._config.watermark_enabled
            self._config.watermark_enabled = new_val
            if self._is_watching() and self._watcher is not None:
                self._watcher.config = replace(self._watcher.config, watermark_enabled=new_val)
            save_config(self._config)
            self._sync_vr_overlay()
            self._push_state()
            self._push_log("INFO", f"VR Overlay -> Watermark: {'ON' if new_val else 'OFF'}")
        elif action_type == "toggle_watch":
            self.toggle_watching()

    def _push_log(self, level: str, message: str) -> None:
        self._eval_js(
            f"window.__vrcPushLog({json.dumps(level)}, {json.dumps(message)});"
        )

    def _push_state(self) -> None:
        payload = {
            "watching": self._is_watching(),
            "processed": self._processed_total,
            "style": self._config.style,
            "frame_style": self._config.frame_style,
            "watermark_enabled": self._config.watermark_enabled,
        }
        self._eval_js(f"window.__vrcPushState({json.dumps(payload)});")

    def _on_watcher_event(self, level: str, message: str) -> None:
        if message.startswith("Airy v3"):
            self._vr_overlay.update_state(last_scene_text=message)
        self._push_log(level, message)

    def _on_watcher_processed(self, count: int) -> None:
        self._processed_total = count
        self._vr_overlay.update_state(processed=count)
        self._push_state()

    def _apply_payload(self, payload: dict[str, Any]) -> Optional[OptimizerConfig]:
        mode = str(payload.get("res_mode", "2560x1440"))
        target_size: Optional[tuple[int, int]]
        if mode == "all":
            target_size = None
        elif mode == "2560x1440":
            target_size = (2560, 1440)
        else:
            raw = str(payload.get("custom_res", "")).lower().strip()
            try:
                w_str, h_str = raw.split("x")
                target_size = (int(w_str), int(h_str))
                if target_size[0] <= 0 or target_size[1] <= 0:
                    raise ValueError
            except Exception:
                self._push_log(
                    "ERROR",
                    "Custom resolution must be formatted as WIDTHxHEIGHT (e.g. 1920x1080).",
                )
                return None

        mode = payload.get("metadata_mode", self._config.metadata_mode)
        if mode not in ("archive", "share", "private") or not payload.get("preserve_metadata", True):
            mode = "private"
        meta_on = mode != "private"
        cfg = OptimizerConfig(
            watch_dir=Path(str(payload.get("watch_dir", "")).strip()),
            output_dir=Path(str(payload.get("output_dir", "")).strip()),
            target_size=target_size,
            allow_portrait=bool(payload.get("allow_portrait", True)),
            style=str(payload.get("style", "adaptive_airy")),
            output_format=str(payload.get("output_format", "PNG")).upper(),
            png_compress_level=self._config.png_compress_level,
            jpeg_quality=int(payload.get("jpeg_quality", 92)),
            preserve_subfolders=bool(payload.get("preserve_subfolders", True)),
            metadata_mode=mode,
            preserve_metadata=meta_on,
            preserve_timestamps=meta_on,
            bloom_scale=round(float(payload.get("bloom_scale", 1.0)), 2),
            sharpness_scale=round(float(payload.get("sharpness_scale", 1.0)), 2),
            strength_scale=round(float(payload.get("strength_scale", 1.0)), 2),
            auto_strength=bool(payload.get("auto_strength", True)),
            highlight_protection=bool(payload.get("highlight_protection", True)),
            frame_style=str(payload.get("frame_style", "none")).lower(),
            show_frame_author=bool(payload.get("show_frame_author", False)),
            file_ready_timeout=self._config.file_ready_timeout,
            settle_seconds=round(float(payload.get("settle_seconds", 1.2)), 2),
            minimize_to_tray=bool(payload.get("minimize_to_tray", True)),
            auto_start_watching=bool(payload.get("auto_start_watching", False)),
            language=str(payload.get("language", self._config.language)),
            theme=str(payload.get("theme", self._config.theme)),
            season=str(payload.get("season", self._config.season)),
            vr_overlay_enabled=bool(
                payload.get("vr_overlay_enabled", self._config.vr_overlay_enabled)
            ),
            vr_toggle_binding=(
                str(payload.get("vr_toggle_binding", self._config.vr_toggle_binding)).lower()
                if str(payload.get("vr_toggle_binding", self._config.vr_toggle_binding)).lower()
                in VR_BINDINGS
                else self._config.vr_toggle_binding
            ),
            watermark_enabled=bool(
                payload.get("watermark_enabled", self._config.watermark_enabled)
            ),
            watermark_path=str(
                payload.get("watermark_path", self._config.watermark_path)
            ).strip(),
            watermark_position=(
                str(payload.get("watermark_position", self._config.watermark_position)).lower()
                if str(payload.get("watermark_position", self._config.watermark_position)).lower()
                in WATERMARK_POSITIONS
                else self._config.watermark_position
            ),
            watermark_scale=max(
                0.10,
                min(0.35, round(float(payload.get("watermark_scale", self._config.watermark_scale)), 2)),
            ),
            watermark_opacity=max(
                0.30,
                min(1.00, round(float(payload.get("watermark_opacity", self._config.watermark_opacity)), 2)),
            ),
        )
        if self._is_watching():
            # New exports must respect a privacy change immediately.
            current = self._watcher.config
            self._watcher.config = replace(cfg, watch_dir=current.watch_dir,
                                           output_dir=current.output_dir)
        self._config = cfg
        save_config(cfg)
        self._sync_vr_overlay()
        return cfg

    def _pick_folder(self, initial: Path) -> Optional[str]:
        if self._window is None:
            return None
        directory = str(initial) if initial.exists() else ""
        result = self._window.create_file_dialog(
            _dialog_mode("FOLDER"), directory=directory
        )
        if result and len(result) > 0:
            return str(result[0])
        return None

    def _start_watching(self, payload: Optional[dict[str, Any]] = None) -> bool:
        if self._is_watching():
            return True
        cfg = self._apply_payload(payload) if payload is not None else self._config
        if cfg is None:
            return False
        if not cfg.watch_dir.exists():
            self._push_log("ERROR", f"Watch directory does not exist: {cfg.watch_dir}")
            return False
        self._watcher = VRChatPhotoWatcher(
            cfg,
            on_event=self._on_watcher_event,
            on_processed=self._on_watcher_processed,
        )
        self._watcher.processed_count = self._processed_total
        try:
            self._watcher.start()
        except (ValueError, OSError) as exc:
            self._watcher = None
            self._push_log("ERROR", str(exc))
            return False
        self._sync_vr_overlay()
        self._push_state()
        if self._tray is not None:
            self._tray.refresh_menu()
        return True

    def _stop_watching(self) -> None:
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        self._sync_vr_overlay()
        self._push_state()
        if self._tray is not None:
            self._tray.refresh_menu()

    def _show_window(self) -> None:
        if self._window is not None:
            self._window.show()
            self._window.restore()

    def _handle_closing(self) -> bool:
        if self._quitting:
            return True
        if self._config.minimize_to_tray and self._window is not None:
            self._window.hide()
            return False
        self._quit_app()
        return True

    def _quit_app(self) -> None:
        self._quitting = True
        save_config(self._config)
        self._vr_overlay.stop()
        if self._watcher and self._watcher.is_running:
            self._watcher.stop()
        if self._tray is not None:
            self._tray.stop()
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    def _auto_start_if_enabled(self) -> None:
        if self._config.auto_start_watching:
            self._start_watching()

    # === Public JS-callable API ===

    def get_state(self) -> dict[str, Any]:
        cfg = self._config
        if cfg.target_size is None:
            res_mode = "all"
            custom_res = "1920x1080"
        elif cfg.target_size == (2560, 1440):
            res_mode = "2560x1440"
            custom_res = "2560x1440"
        else:
            res_mode = "custom"
            custom_res = f"{cfg.target_size[0]}x{cfg.target_size[1]}"

        return {
            "watch_dir": str(cfg.watch_dir),
            "output_dir": str(cfg.output_dir),
            "preserve_subfolders": cfg.preserve_subfolders,
            "style": cfg.style,
            "output_format": cfg.output_format,
            "res_mode": res_mode,
            "custom_res": custom_res,
            "allow_portrait": cfg.allow_portrait,
            "jpeg_quality": cfg.jpeg_quality,
            "bloom_scale": cfg.bloom_scale,
            "sharpness_scale": cfg.sharpness_scale,
            "strength_scale": cfg.strength_scale,
            "auto_strength": cfg.auto_strength,
            "highlight_protection": cfg.highlight_protection,
            "frame_style": cfg.frame_style,
            "show_frame_author": cfg.show_frame_author,
            "metadata_mode": cfg.metadata_mode if cfg.preserve_metadata else "private",
            "minimize_to_tray": cfg.minimize_to_tray,
            "auto_start_watching": cfg.auto_start_watching,
            "win_startup": is_windows_startup_enabled(),
            "settle_seconds": cfg.settle_seconds,
            "language": cfg.language,
            "theme": cfg.theme,
            "season": cfg.season,
            "vr_overlay_enabled": cfg.vr_overlay_enabled,
            "vr_toggle_binding": cfg.vr_toggle_binding,
            "watermark_enabled": cfg.watermark_enabled,
            "watermark_path": cfg.watermark_path,
            "watermark_position": cfg.watermark_position,
            "watermark_scale": cfg.watermark_scale,
            "watermark_opacity": cfg.watermark_opacity,
            "watching": self._is_watching(),
            "processed": self._processed_total,
        }

    def save_settings(self, payload: dict[str, Any]) -> bool:
        return self._apply_payload(payload) is not None

    def set_appearance(self, theme_name: str, season_name: str) -> None:
        if theme_name in ("dark", "light"):
            self._config.theme = theme_name
        if season_name in ("spring", "summer", "autumn", "winter"):
            self._config.season = season_name
        save_config(self._config)
        self._sync_vr_overlay()

    def set_language(self, language: str) -> None:
        self._config.language = language if language in ("en", "zh", "ja") else "en"
        save_config(self._config)
        self._sync_vr_overlay()
        if self._tray is not None:
            self._tray.refresh_menu()

    def set_win_startup(self, enabled: bool) -> None:
        try:
            set_windows_startup(bool(enabled), _startup_command())
        except Exception as exc:
            self._push_log("ERROR", f"Failed to update Windows startup: {exc}")

    def browse_watch_dir(self) -> Optional[str]:
        return self._pick_folder(self._config.watch_dir)

    def browse_output_dir(self) -> Optional[str]:
        return self._pick_folder(self._config.output_dir)

    def browse_watermark_png(self) -> Optional[str]:
        if self._window is None:
            return None
        current = (
            Path(self._config.watermark_path)
            if self._config.watermark_path
            else self._config.watch_dir
        )
        directory = str(current.parent if current.is_file() else current)
        if not Path(directory).exists():
            directory = ""
        result = self._window.create_file_dialog(
            _dialog_mode("OPEN"),
            directory=directory,
            file_types=("PNG images (*.png)",),
        )
        if result and len(result) > 0:
            return str(result[0])
        return None

    def auto_detect_watch_dir(self) -> dict[str, str]:
        detected = detect_vrchat_photo_dir()
        out = default_output_dir(detected)
        self._push_log("INFO", f"Auto-detected VRChat folder: {detected}")
        return {"watch_dir": str(detected), "output_dir": str(out)}

    def open_output_dir(self, path_str: str = "") -> None:
        target = Path(path_str.strip()) if path_str.strip() else self._config.output_dir
        target.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]

    def toggle_watching(self, payload: Optional[dict[str, Any]] = None) -> dict[str, bool]:
        if self._is_watching():
            self._stop_watching()
        else:
            self._start_watching(payload)
        return {"watching": self._is_watching()}

    def test_single_photo(self, payload: dict[str, Any]) -> None:
        cfg = self._apply_payload(payload)
        if cfg is None or self._window is None:
            return
        result = self._window.create_file_dialog(
            _dialog_mode("OPEN"),
            file_types=("Image files (*.png;*.jpg;*.jpeg;*.webp)",),
        )
        if not result or len(result) == 0:
            return
        helper = VRChatPhotoWatcher(
            cfg,
            on_event=self._on_watcher_event,
            on_processed=self._on_watcher_processed,
        )
        helper.processed_count = self._processed_total
        threading.Thread(
            target=helper.process_single_file, args=(Path(result[0]),), daemon=True
        ).start()

    def batch_process_folder(self, payload: dict[str, Any]) -> None:
        cfg = self._apply_payload(payload)
        if cfg is None:
            return
        chosen = self._pick_folder(cfg.watch_dir)
        if not chosen:
            return
        folder = Path(chosen)
        self._push_log("INFO", f"Starting batch optimization in: {folder}")
        helper = VRChatPhotoWatcher(
            cfg,
            on_event=self._on_watcher_event,
            on_processed=self._on_watcher_processed,
        )
        helper.processed_count = self._processed_total
        threading.Thread(
            target=helper.batch_process_folder, args=(folder,), daemon=True
        ).start()


def run_gui() -> None:
    """Launch the VRC-Darkroom Edge WebView2 desktop GUI."""
    guard = SingleInstanceGuard()
    if not guard.acquire():
        guard.notify_existing()
        return

    bridge = DarkroomBridge()
    index_html = _web_index_path()

    window = webview.create_window(
        "VRC-Darkroom",
        url=str(index_html),
        js_api=bridge,
        width=860,
        height=900,
        min_size=(760, 760),
        background_color="#121020",
    )
    bridge._attach_window(window)
    window.events.closing += bridge._handle_closing

    tray = TrayController(
        on_show=bridge._show_window,
        on_toggle_watch=lambda: bridge.toggle_watching(),
        on_open_output=lambda: bridge.open_output_dir(),
        on_quit=bridge._quit_app,
        is_watching_fn=bridge._is_watching,
        get_lang_fn=bridge._get_language,
    )
    bridge._attach_tray(tray)
    tray.start()
    bridge._vr_overlay.start()
    guard.start_listener(bridge._show_window)

    window.events.loaded += bridge._auto_start_if_enabled
    try:
        webview.start(debug=False)
    finally:
        guard.release()
