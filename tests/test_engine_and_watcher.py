"""Automated tests for VRC-Darkroom engine, metadata, RGBA, watcher, and paths."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, PngImagePlugin

from vrc_darkroom.config import OptimizerConfig
from vrc_darkroom.engine import AVAILABLE_STYLES, ImageOptimizer, compute_auto_strength
from vrc_darkroom.paths import FOLDERID_Pictures, detect_vrchat_photo_dir, get_known_folder_path
from vrc_darkroom.tray import create_app_icon
from vrc_darkroom.watcher import VRChatPhotoWatcher, wait_until_file_ready


def _make_sample_image(width: int, height: int, mode: str = "RGB") -> Image.Image:
    arr = np.zeros((height, width, 4 if mode == "RGBA" else 3), dtype=np.uint8)
    arr[..., 0] = 90
    arr[..., 1] = 130
    arr[..., 2] = 170
    if mode == "RGBA":
        # Left half transparent, right half opaque
        arr[:, : width // 2, 3] = 0
        arr[:, width // 2 :, 3] = 255
    return Image.fromarray(arr, mode=mode)


def test_landscape_all_styles(tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    out = tmp_path / "out"
    watch.mkdir()
    src = watch / "2026-12" / "snap_landscape.png"
    src.parent.mkdir(parents=True)
    _make_sample_image(2560, 1440).save(src)

    for style in AVAILABLE_STYLES:
        if style == "none":
            continue
        cfg = OptimizerConfig(
            watch_dir=watch,
            output_dir=out / style,
            style=style,
            output_format="PNG",
        )
        outputs = ImageOptimizer(cfg).process_file(src)
        assert outputs is not None and len(outputs) == 1
        with Image.open(outputs[0]) as res:
            assert res.size == (2560, 1440)


def test_portrait_matching_toggle(tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    out = tmp_path / "out"
    watch.mkdir()
    src = watch / "snap_portrait.png"
    _make_sample_image(1440, 2560).save(src)

    cfg_allow = OptimizerConfig(
        watch_dir=watch, output_dir=out, target_size=(2560, 1440), allow_portrait=True
    )
    outputs = ImageOptimizer(cfg_allow).process_file(src)
    assert outputs is not None and len(outputs) == 1

    cfg_reject = OptimizerConfig(
        watch_dir=watch, output_dir=out, target_size=(2560, 1440), allow_portrait=False
    )
    assert ImageOptimizer(cfg_reject).process_file(src) is None


def test_rgba_transparent_cutout_preserves_alpha_and_saves_both(tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    out = tmp_path / "out"
    watch.mkdir()
    src = watch / "cutout.png"
    _make_sample_image(128, 128, mode="RGBA").save(src)

    for style in AVAILABLE_STYLES:
        if style == "none":
            continue
        cfg = OptimizerConfig(
            watch_dir=watch,
            output_dir=out / style,
            target_size=None,
            style=style,
            output_format="BOTH",
        )
        outputs = ImageOptimizer(cfg).process_file(src)
        assert outputs is not None and len(outputs) == 2

        png_out, jpg_out = outputs[0], outputs[1]
        with Image.open(png_out) as png_img:
            assert png_img.mode == "RGBA"
            alpha = np.asarray(png_img.getchannel("A"))
            assert np.all(alpha[:, :64] == 0)
            assert np.all(alpha[:, 64:] == 255)
        with Image.open(jpg_out) as jpg_img:
            assert jpg_img.mode == "RGB"


def test_png_metadata_and_timestamps_preserved(tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    out = tmp_path / "out"
    watch.mkdir()
    src = watch / "vrcx_photo.png"

    img = _make_sample_image(160, 90)
    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_itxt("Description", "World: 日本の夜景 | Players: Alice, ボブ")
    pnginfo.add_text("Software", "VRChat")
    img.save(src, format="PNG", pnginfo=pnginfo, dpi=(96, 96), icc_profile=b"fakeicc")

    past_ts = time.time() - 3600.0
    os.utime(src, (past_ts, past_ts))

    cfg = OptimizerConfig(
        watch_dir=watch,
        output_dir=out,
        target_size=None,
        preserve_metadata=True,
        preserve_timestamps=True,
    )
    outputs = ImageOptimizer(cfg).process_file(src)
    assert outputs is not None and len(outputs) == 1

    out_png = outputs[0]
    with Image.open(out_png) as res:
        assert res.info.get("Description") == "World: 日本の夜景 | Players: Alice, ボブ"
        assert res.info.get("Software") == "VRChat"
        assert res.info.get("icc_profile") == b"fakeicc"

    assert abs(out_png.stat().st_mtime - past_ts) < 2.0


def test_wait_until_file_ready_resets_on_vrcx_append(tmp_path: Path) -> None:
    target = tmp_path / "vrcx_delayed.png"
    _make_sample_image(64, 64).save(target)

    def append_metadata_later() -> None:
        time.sleep(0.35)
        with Image.open(target) as im:
            info = PngImagePlugin.PngInfo()
            info.add_itxt("Description", "Added by VRCX")
            im.save(target, format="PNG", pnginfo=info)

    t0 = time.monotonic()
    thread = threading.Thread(target=append_metadata_later, daemon=True)
    thread.start()
    ready = wait_until_file_ready(target, timeout=6.0, settle_seconds=0.8)
    elapsed = time.monotonic() - t0
    thread.join(timeout=2.0)

    assert ready is True
    # Must wait at least the append delay (~0.35s) + settle window (0.8s)
    assert elapsed >= 1.0


def test_watcher_end_to_end_and_anti_loop(tmp_path: Path) -> None:
    watch = tmp_path / "VRChat"
    out = watch / "VRChat_Optimized"  # Intentionally nested inside watch_dir
    month_dir = watch / "2026-12"
    month_dir.mkdir(parents=True)

    events: list[tuple[str, str]] = []
    cfg = OptimizerConfig(
        watch_dir=watch,
        output_dir=out,
        target_size=(2560, 1440),
        allow_portrait=True,
        settle_seconds=0.3,
        file_ready_timeout=5.0,
    )
    watcher = VRChatPhotoWatcher(cfg, on_event=lambda lvl, msg: events.append((lvl, msg)))
    watcher.start()
    try:
        new_photo = month_dir / "VRChat_2026-12-17.png"
        _make_sample_image(256, 144).save(tmp_path / "tmp_small.png")
        # Resize/save real 2560x1440
        _make_sample_image(2560, 1440).save(new_photo)

        deadline = time.monotonic() + 8.0
        expected_out = out / "2026-12" / "VRChat_2026-12-17.png"
        while time.monotonic() < deadline and not expected_out.exists():
            time.sleep(0.15)

        assert expected_out.exists()
        # Give watcher a moment to confirm no recursive loop occurs on expected_out
        time.sleep(0.6)
        assert watcher.processed_count == 1
    finally:
        watcher.stop()


def test_windows_paths_smoke() -> None:
    pictures = get_known_folder_path(FOLDERID_Pictures)
    if os.name == "nt":
        assert pictures is not None
    detected = detect_vrchat_photo_dir()
    assert isinstance(detected, Path)


def test_config_theme_round_trip_and_sakura_icon() -> None:
    cfg = OptimizerConfig(theme="light", season="autumn")
    restored = OptimizerConfig.from_dict(cfg.to_dict())
    assert restored.theme == "light"
    assert restored.season == "autumn"

    fallback = OptimizerConfig.from_dict({"theme": "invalid_mode", "season": "unknown"})
    assert fallback.theme == "dark"
    assert fallback.season == "spring"

    web_index = Path(__file__).resolve().parent.parent / "vrc_darkroom" / "web" / "index.html"
    assert web_index.is_file()

    icon = create_app_icon(64)
    assert icon.mode == "RGBA"
    assert icon.size == (64, 64)


def test_darkroom_bridge_has_no_public_non_callable_attrs() -> None:
    from vrc_darkroom.gui import DarkroomBridge

    bridge = DarkroomBridge()
    for name in dir(bridge):
        if name.startswith("_"):
            continue
        assert callable(getattr(bridge, name)), f"Public non-callable attr: {name}"


def test_compute_auto_strength_and_config_round_trip() -> None:
    # Backlit scene: bright top (sky), dark bottom (foreground)
    backlit = np.zeros((100, 100, 3), dtype=np.float32)
    backlit[:30, :, :] = 0.92
    backlit[30:, :, :] = 0.14
    s_backlit = compute_auto_strength(backlit)

    # High-saturation neon scene
    neon = np.zeros((100, 100, 3), dtype=np.float32)
    neon[..., 0] = 0.95
    neon[..., 2] = 0.85
    s_neon = compute_auto_strength(neon)

    assert 1.0 <= s_backlit <= 1.4
    assert 0.3 <= s_neon < 1.0
    assert s_backlit > s_neon

    cfg = OptimizerConfig(strength_scale=1.35, auto_strength=False)
    restored = OptimizerConfig.from_dict(cfg.to_dict())
    assert restored.strength_scale == 1.35
    assert restored.auto_strength is False


def test_single_instance_guard_blocks_second_and_notifies(tmp_path: Path) -> None:
    from vrc_darkroom.single_instance import SingleInstanceGuard

    mutex_name = f"Local\\VRC-Darkroom-Test-{os.getpid()}-{time.monotonic_ns()}"
    port_file = tmp_path / ".instance_port"

    first = SingleInstanceGuard(mutex_name=mutex_name, port_file=port_file)
    second = SingleInstanceGuard(mutex_name=mutex_name, port_file=port_file)
    third = SingleInstanceGuard(mutex_name=mutex_name, port_file=port_file)

    woke = threading.Event()
    assert first.acquire() is True
    first.start_listener(woke.set)
    try:
        assert second.acquire() is False
        assert second.notify_existing() is True
        assert woke.wait(timeout=2.0) is True
    finally:
        first.release()

    assert third.acquire() is True
    third.release()


def test_vrcx_photo_frame_and_trilingual_i18n(tmp_path: Path) -> None:
    import json
    from vrc_darkroom.frame import extract_vrcx_metadata
    from vrc_darkroom.i18n import t

    watch = tmp_path / "watch"
    out = tmp_path / "out"
    watch.mkdir()
    src = watch / "VRChat_2026-12-17_16-08-25.019_2560x1440.png"

    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_itxt(
        "Description",
        json.dumps(
            {
                "world": {"name": "白玉楼の桜庭園 ·Hakugyokurou"},
                "author": {"displayName": "Yuyuko"},
                "players": [{"displayName": "SecretFriend"}],
            }
        ),
    )
    _make_sample_image(320, 180).save(src, format="PNG", pnginfo=pnginfo)

    with Image.open(src) as im:
        meta = extract_vrcx_metadata(im, src)
        assert meta.world_name == "白玉楼の桜庭園 ·Hakugyokurou"
        assert meta.author_name == "Yuyuko"
        assert meta.taken_at == "2026.12.17  16:08"
        assert meta.resolution == "320 × 180"

    for style in ("classic_white", "darkroom_black", "blurred_glass"):
        cfg = OptimizerConfig(
            watch_dir=watch,
            output_dir=out / style,
            target_size=None,
            frame_style=style,
            show_frame_author=True,
        )
        outputs = ImageOptimizer(cfg).process_file(src)
        assert outputs is not None and len(outputs) == 1
        with Image.open(outputs[0]) as framed:
            assert framed.width > 320 and framed.height > 180

    # RGBA transparent cutout must skip framing and preserve RGBA
    rgba_src = watch / "cutout_rgba.png"
    _make_sample_image(128, 128, mode="RGBA").save(rgba_src)
    cfg_rgba = OptimizerConfig(
        watch_dir=watch,
        output_dir=out / "rgba",
        target_size=None,
        frame_style="classic_white",
    )
    rgba_out = ImageOptimizer(cfg_rgba).process_file(rgba_src)
    assert rgba_out is not None
    with Image.open(rgba_out[0]) as res_rgba:
        assert res_rgba.mode == "RGBA"
        assert res_rgba.size == (128, 128)

    # Trilingual config & tray i18n
    cfg_ja = OptimizerConfig(
        language="ja", frame_style="blurred_glass", show_frame_author=True
    )
    restored = OptimizerConfig.from_dict(cfg_ja.to_dict())
    assert restored.language == "ja"
    assert restored.frame_style == "blurred_glass"
    assert restored.show_frame_author is True
    assert t("ja", "tray_quit") == "終了"
