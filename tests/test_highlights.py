import numpy as np
import pytest
from PIL import Image

from app import parse_cli_args
from vrc_darkroom.airy import classify, grade, luminance, _limit_highlight_gain
from vrc_darkroom.config import OptimizerConfig


def test_highlight_settings():
    assert OptimizerConfig.from_dict({}).highlight_protection
    cfg = OptimizerConfig(highlight_protection=False)
    assert not OptimizerConfig.from_dict(cfg.to_dict()).highlight_protection
    assert parse_cli_args(["--cli", "--no-highlight-protection"]).no_highlight_protection


@pytest.mark.parametrize("style", ["adaptive_airy", "film", "dream", "natural"])
def test_bright_detail_and_compatibility(style):
    img = Image.new("RGB", (320, 401), (254, 254, 254))
    img.paste((230, 230, 230), (155, 0, 165, 401))
    cfg = OptimizerConfig(style=style)
    protected, scene = grade(img, None, cfg)
    assert scene.protection(cfg) == (0 if style == "natural" else 1)
    cfg.highlight_protection = False
    old, _ = grade(img, None, cfg)
    if style == "natural":
        assert protected.tobytes() == old.tobytes()
        return
    y = luminance(np.asarray(protected, dtype=float))
    baseline = luminance(np.asarray(old, dtype=float))
    assert np.array_equal(y[191], y[192])
    assert y[192, 40] > 245
    assert y[192, 40] - y[192, 160] > baseline[192, 40] - baseline[192, 160]


def test_small_lights_and_alpha_unchanged():
    img = Image.new("RGB", (320, 220), "black")
    img.paste("white", (120, 80, 160, 120))
    for alpha in (None, Image.new("L", img.size, 180)):
        if alpha is not None:
            img.paste("white", (0, 0, 320, 220))
        cfg = OptimizerConfig()
        protected, scene = grade(img, alpha, cfg)
        assert scene.protection(cfg) == 0
        cfg.highlight_protection = False
        assert protected.tobytes() == grade(img, alpha, cfg)[0].tobytes()


def test_sky_needs_blue_and_darkness_and_warm_light_below():
    rgb = np.full((100, 120, 3), .17, dtype=np.float32)
    rgb[:28] = (.12, .20, .36)
    assert classify(rgb).illuminated_weight == 0
    rgb[50:80] = (.98, .68, .34)
    assert classify(rgb).name == "illuminated_night"
    for ceiling in ((.05, .05, .05), (.06, .06, .08), (.51, .71, .95)):
        rgb[:28] = ceiling
        assert classify(rgb).illuminated_weight == 0


@pytest.mark.parametrize("style", ["adaptive_airy", "film", "dream"])
def test_illuminated_night_preserves_sky_and_bright_skin(style):
    im = Image.new("RGB", (384, 300), (42, 42, 42))
    im.paste((32, 52, 95), (0, 0, 384, 84))
    im.paste((246, 163, 65), (0, 120, 384, 209))
    im.paste((252, 207, 195), (160, 215, 220, 275))
    cfg = OptimizerConfig(style=style)
    result, scene = grade(im, None, cfg)
    assert scene.name == "illuminated_night"
    assert .75 <= scene.strength <= .85
    assert scene.highlight_pressure == 0
    assert result.getpixel((190, 245))[0] < 255
    assert luminance(np.array(result.getpixel((50, 40)))) < 62
    _, natural = grade(im, None, OptimizerConfig(style="natural"))
    assert natural.illuminated_weight == 0


def test_soft_knee_does_not_harden_near_white_or_dim_unmodified_channels():
    src = np.array([[[.80, .68, .55], [.98, .85, .82]]], dtype=np.float32)
    out = src + np.array([.24, 0, -.01], dtype=np.float32)
    _limit_highlight_gain(out, src, src.max(axis=-1))
    assert .85 < out[0, 0, 0] < 1
    assert out[0, 1, 0] == src[0, 1, 0]
    np.testing.assert_allclose(out[..., 1], src[..., 1])
    np.testing.assert_allclose(out[..., 2], src[..., 2] - .01)
