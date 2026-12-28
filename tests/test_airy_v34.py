import numpy as np
import pytest
from PIL import Image

from vrc_darkroom.config import OptimizerConfig
from vrc_darkroom.engine import AVAILABLE_STYLES, ImageOptimizer


MODES = ("natural", "adaptive_airy", "film", "dream")


@pytest.mark.parametrize("style", MODES)
def test_mode_controls_and_cutout(style):
    cfg = OptimizerConfig(style=style, strength_scale=0)
    assert OptimizerConfig.from_dict(cfg.to_dict()).style == style
    opt = ImageOptimizer(cfg)
    image = Image.new("RGB", (320, 401), (60, 50, 45))
    image.paste((240, 170, 100), (100, 0, 130, 401))
    assert opt.apply(image).tobytes() == image.tobytes()
    cfg.strength_scale = 1
    result = np.asarray(opt.apply(image))
    assert np.array_equal(result[191], result[192])
    cfg.bloom_scale = 0
    assert np.any(result != np.asarray(opt.apply(image)))
    rgba = image.convert("RGBA")
    rgba.paste((0, 0, 0, 0), (0, 0, 100, 401))
    cutout = opt.apply(rgba)
    assert cutout.getchannel("A").tobytes() == rgba.getchannel("A").tobytes()
    cfg.bloom_scale = 2
    assert opt.apply(rgba).tobytes() == cutout.tobytes()


def test_distinct_color_directions_and_airy_anchors():
    assert OptimizerConfig().style == "adaptive_airy"
    gradient = Image.fromarray(np.tile(np.arange(256, dtype="uint8"), (96, 1))).convert("RGB")
    rows = {}
    for style in MODES:
        cfg = OptimizerConfig(style=style, auto_strength=False, bloom_scale=0, sharpness_scale=0)
        rows[style] = np.asarray(ImageOptimizer(cfg).apply(gradient), dtype=int)[48]
    airy = rows["adaptive_airy"]
    assert airy[0].max() == 0 and airy[-1].min() == 255
    assert airy[90].mean() > rows["natural"][90].mean() + 5
    # Film v3.9 keeps the cool split tone above the protected blacks.
    assert 0 < rows["film"][50, 2] - rows["film"][50, 0] <= 12
    assert rows["film"][80, 2] > rows["film"][80, 0] + 15
    assert rows["film"][190, 0] > rows["film"][190, 2] + 15
    assert rows["dream"][50, 2] > rows["dream"][50, 1] + 10
    assert rows["dream"][0].mean() > rows["film"][0].mean()


def test_airy_bloom_reaches_moderate_emitters():
    img = Image.new("RGB", (384, 216), (25, 25, 25))
    img.paste((174, 163, 139), (110, 50, 240, 160))
    for style in ("natural", "adaptive_airy"):
        cfg = OptimizerConfig(style=style, sharpness_scale=0, bloom_scale=0)
        opt = ImageOptimizer(cfg)
        base = opt.apply(img)
        cfg.bloom_scale = 1
        lit = opt.apply(img)
        if style == "natural":
            assert base.tobytes() == lit.tobytes()
        else:
            assert lit.getpixel((241, 100))[0] > base.getpixel((241, 100))[0]


def test_retired_presets_migrate_to_current_modes():
    assert set(AVAILABLE_STYLES) - {"none"} == set(MODES)
    for old, current in (("dreamy_film", "dream"), ("cinematic_vivid", "film")):
        cfg = OptimizerConfig.from_dict({"style": old, "strength_scale": 1.2})
        assert cfg.to_dict()["style"] == current
        assert cfg.strength_scale == 1.2
