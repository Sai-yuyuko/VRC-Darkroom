"""Tests for transparent PNG signature watermarking, caching, adaptive shadow, and fault tolerance."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin

from vrc_darkroom.config import OptimizerConfig
from vrc_darkroom.engine import ImageOptimizer
from vrc_darkroom.watcher import VRChatPhotoWatcher
from vrc_darkroom.watermark import (
    WATERMARK_POSITIONS,
    WatermarkConfig,
    apply_watermark,
    clear_watermark_cache,
    load_trimmed_watermark,
)


def _make_signature_png(path: Path, color=(255, 255, 255, 255), size=(400, 200)) -> Path:
    """Create an RGBA signature PNG with generous transparent margins."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([100, 60, 300, 140], fill=color)
    img.save(path, format="PNG")
    return path


def _make_vrcx_photo(path: Path, size=(2560, 1440), color=(235, 240, 246)) -> Path:
    """Create a synthetic VRChat PNG with VRCX Description metadata."""
    img = Image.new("RGB", size, color)
    info = PngImagePlugin.PngInfo()
    vrcx = {
        "application": "VRCX",
        "version": 1,
        "author": {"id": "usr_test", "displayName": "C1rnoo"},
        "world": {"name": "Silent Snow", "id": "wrld_snow"},
        "players": [{"id": "usr_friend", "displayName": "Friend"}],
    }
    info.add_itxt("Description", json.dumps(vrcx, ensure_ascii=False))
    img.save(path, format="PNG", pnginfo=info)
    return path


def test_watermark_config_roundtrip_and_clamping():
    cfg = OptimizerConfig(
        watermark_enabled=True,
        watermark_path="C:/tmp/sig.png",
        watermark_position="top-left",
        watermark_scale=0.25,
        watermark_opacity=0.90,
    )
    loaded = OptimizerConfig.from_dict(cfg.to_dict())
    assert loaded.watermark_enabled is True
    assert loaded.watermark_path == "C:/tmp/sig.png"
    assert loaded.watermark_position == "top-left"
    assert loaded.watermark_scale == 0.25
    assert loaded.watermark_opacity == 0.90

    clamped = OptimizerConfig.from_dict(
        {
            "watermark_position": "invalid-pos",
            "watermark_scale": 0.99,
            "watermark_opacity": 0.05,
        }
    )
    assert clamped.watermark_position == "bottom-right"
    assert clamped.watermark_scale == 0.35
    assert clamped.watermark_opacity == 0.30


def test_trimmed_watermark_cache_and_mtime_invalidation(tmp_path: Path):
    clear_watermark_cache()
    wm_path = _make_signature_png(tmp_path / "sig.png", size=(400, 200))

    trimmed = load_trimmed_watermark(str(wm_path))
    # Margins (0..99, 301..399, etc.) must be trimmed to the 201x81 opaque block.
    assert trimmed.size == (201, 81)

    cached_again = load_trimmed_watermark(str(wm_path))
    assert cached_again.size == (201, 81)

    # Update image content and bump mtime_ns -> cache should refresh.
    _make_signature_png(wm_path, color=(255, 220, 220, 255), size=(420, 220))
    st = wm_path.stat()
    os.utime(wm_path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    refreshed = load_trimmed_watermark(str(wm_path))
    assert refreshed.getpixel((10, 10))[:3] == (255, 220, 220)


def test_adaptive_shadow_on_bright_snow_vs_dark_background(tmp_path: Path):
    clear_watermark_cache()
    wm_path = _make_signature_png(tmp_path / "white_sig.png", color=(255, 255, 255, 255))
    cfg = WatermarkConfig(
        enabled=True,
        path=str(wm_path),
        position="bottom-right",
        scale=0.20,
        opacity=0.85,
    )

    snow = Image.new("RGB", (1920, 1080), (242, 245, 250))
    snow_out, warn_snow = apply_watermark(snow, cfg)
    assert warn_snow is None

    dark = Image.new("RGB", (1920, 1080), (25, 28, 35))
    dark_out, warn_dark = apply_watermark(dark, cfg)
    assert warn_dark is None

    snow_arr = np.asarray(snow_out, dtype=np.int16)
    dark_arr = np.asarray(dark_out, dtype=np.int16)
    # On bright snow, adaptive shadow must darken pixels around the white signature
    # so it stays readable; on dark background, white signature raises luminance.
    assert snow_arr.min() < 215
    assert snow_arr.max() >= 245
    assert dark_arr.max() > 180


def test_proportional_scaling_across_resolutions_and_all_corners(tmp_path: Path):
    clear_watermark_cache()
    wm_path = _make_signature_png(tmp_path / "sig.png", color=(255, 255, 255, 255))

    for size in [(1920, 1080), (2560, 1440), (3840, 2160)]:
        for pos in WATERMARK_POSITIONS:
            base = Image.new("RGB", size, (30, 35, 45))
            out, warn = apply_watermark(
                base,
                WatermarkConfig(
                    enabled=True,
                    path=str(wm_path),
                    position=pos,
                    scale=0.20,
                    opacity=0.90,
                ),
            )
            assert warn is None
            assert out.size == size
            arr = np.asarray(out)
            h, w = size[1], size[0]
            quad = {
                "top-left": arr[: h // 2, : w // 2],
                "top-right": arr[: h // 2, w // 2 :],
                "bottom-left": arr[h // 2 :, : w // 2],
                "bottom-right": arr[h // 2 :, w // 2 :],
            }[pos]
            assert quad.max() > 200


def test_watermark_only_and_with_frame_preserve_vrcx_metadata(tmp_path: Path):
    clear_watermark_cache()
    wm_path = _make_signature_png(tmp_path / "sig.png")
    watch_dir = tmp_path / "watch"
    watch_dir.mkdir()
    src = _make_vrcx_photo(watch_dir / "shot.png")

    # 1) Watermark only
    out_wm_only = tmp_path / "out_wm_only"
    cfg_only = OptimizerConfig(
        watch_dir=watch_dir,
        output_dir=out_wm_only,
        metadata_mode="share",
        frame_style="none",
        watermark_enabled=True,
        watermark_path=str(wm_path),
    )
    saved_only = ImageOptimizer(cfg_only).process_file(src)
    assert saved_only and len(saved_only) == 1
    with Image.open(saved_only[0]) as res_only:
        assert res_only.size == (2560, 1440)
        desc = json.loads(res_only.info["Description"])
        assert desc["world"]["name"] == "Silent Snow"
        assert desc["author"]["displayName"] == "C1rnoo"
        assert "players" not in desc

    # 2) Watermark + Classic White frame
    out_framed = tmp_path / "out_framed"
    cfg_framed = OptimizerConfig(
        watch_dir=watch_dir,
        output_dir=out_framed,
        metadata_mode="share",
        frame_style="classic_white",
        show_frame_author=True,
        watermark_enabled=True,
        watermark_path=str(wm_path),
    )
    saved_framed = ImageOptimizer(cfg_framed).process_file(src)
    assert saved_framed and len(saved_framed) == 1
    with Image.open(saved_framed[0]) as res_framed:
        assert res_framed.width > 2560 and res_framed.height > 1440
        desc = json.loads(res_framed.info["Description"])
        assert desc["world"]["name"] == "Silent Snow"
        assert desc["author"]["displayName"] == "C1rnoo"
        # Bottom-right frame footer remains clean white background, not overwritten by watermark.
        arr = np.asarray(res_framed.convert("RGB"))
        assert arr[-8, -8].mean() > 240


def test_missing_or_corrupt_watermark_does_not_abort_export(tmp_path: Path):
    clear_watermark_cache()
    watch_dir = tmp_path / "watch"
    out_dir = tmp_path / "out"
    watch_dir.mkdir()
    src = _make_vrcx_photo(watch_dir / "shot.png")

    wm_path = _make_signature_png(tmp_path / "deleted_sig.png")
    wm_path.unlink()

    events: list[tuple[str, str]] = []
    cfg = OptimizerConfig(
        watch_dir=watch_dir,
        output_dir=out_dir,
        metadata_mode="share",
        watermark_enabled=True,
        watermark_path=str(wm_path),
    )
    watcher = VRChatPhotoWatcher(cfg, on_event=lambda lvl, msg: events.append((lvl, msg)))
    outputs = watcher.process_single_file(src)

    assert outputs is not None and len(outputs) == 1 and outputs[0].exists()
    assert any(lvl == "WARN" and "Watermark skipped" in msg for lvl, msg in events)


def test_original_none_style_suffixes_and_noop_skip(tmp_path: Path):
    clear_watermark_cache()
    wm_path = _make_signature_png(tmp_path / "sig.png")
    watch_dir = tmp_path / "watch"
    watch_dir.mkdir()
    src = _make_vrcx_photo(watch_dir / "VRChat_shot.png", color=(40, 80, 120))

    # 1) Original + watermark only -> _Signed suffix, ungraded pixels preserved
    out1 = tmp_path / "out1"
    saved1 = ImageOptimizer(
        OptimizerConfig(
            watch_dir=watch_dir,
            output_dir=out1,
            style="none",
            metadata_mode="share",
            watermark_enabled=True,
            watermark_path=str(wm_path),
        )
    ).process_file(src)
    assert saved1 and saved1[0].name == "VRChat_shot_Signed.png"
    with Image.open(saved1[0]) as res1:
        # Top-left pixel (outside bottom-right watermark) must be untouched original color.
        assert res1.getpixel((10, 10)) == (40, 80, 120)
        assert json.loads(res1.info["Description"])["world"]["name"] == "Silent Snow"

    # 2) Original + frame only -> _Framed suffix
    out2 = tmp_path / "out2"
    saved2 = ImageOptimizer(
        OptimizerConfig(
            watch_dir=watch_dir,
            output_dir=out2,
            style="none",
            metadata_mode="share",
            frame_style="classic_white",
        )
    ).process_file(src)
    assert saved2 and saved2[0].name == "VRChat_shot_Framed.png"

    # 3) Original + watermark + frame -> _Signed_Framed suffix
    out3 = tmp_path / "out3"
    saved3 = ImageOptimizer(
        OptimizerConfig(
            watch_dir=watch_dir,
            output_dir=out3,
            style="none",
            metadata_mode="share",
            frame_style="classic_white",
            watermark_enabled=True,
            watermark_path=str(wm_path),
        )
    ).process_file(src)
    assert saved3 and saved3[0].name == "VRChat_shot_Signed_Framed.png"

    # 4) Original + neither watermark nor frame -> skip writing & emit Chinese hint
    out4 = tmp_path / "out4"
    events: list[tuple[str, str]] = []
    watcher = VRChatPhotoWatcher(
        OptimizerConfig(
            watch_dir=watch_dir,
            output_dir=out4,
            style="none",
            frame_style="none",
            watermark_enabled=False,
            language="zh",
        ),
        on_event=lambda lvl, msg: events.append((lvl, msg)),
    )
    assert watcher.process_single_file(src) is None
    assert not out4.exists() or list(out4.iterdir()) == []
    assert any(lvl == "SKIP" and "未启用任何处理项" in msg for lvl, msg in events)
