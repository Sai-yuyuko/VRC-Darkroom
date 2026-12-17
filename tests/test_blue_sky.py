import numpy as np
import pytest
from PIL import Image

from vrc_darkroom.airy import classify, grade, luminance
from vrc_darkroom.config import OptimizerConfig


def city():
    pixels = np.zeros((216, 384, 3), dtype=np.uint8)
    pixels[:70] = (0, 77, 199)
    pixels[70:160] = (3, 16, 62)
    return pixels


def test_smooth_sky_and_blue_lights_with_same_histogram():
    pixels = city()
    pixels[:70, :, 2] += np.arange(70, dtype=np.uint8)[:, None] // 4
    sample = pixels.astype(np.float32) / 255
    assert classify(sample).name == "night"
    assert classify(sample, spatial=False).name == "neon"
    # Interleave the same colors in narrow horizontal light strips.
    strips = sample.copy()
    strips[:140:2] = sample[:70]
    strips[1:140:2] = sample[70:140]
    assert classify(strips).name == "neon"


def test_sky_does_not_hide_neon_below():
    pixels = city()
    pixels[86:160, :] = (248, 0, 211)
    assert classify(pixels.astype(np.float32) / 255).name == "neon"


@pytest.mark.parametrize("style", ["adaptive_airy", "film", "dream", "natural"])
def test_blue_city_modes(style):
    pixels = city()
    image = Image.fromarray(pixels)
    out, scene = grade(image, None, OptimizerConfig(style=style))
    assert out.size == image.size
    if style == "natural":
        assert scene.sky_weight == 0
        return
    assert scene.name == "night"
    if style == "adaptive_airy":
        delta = luminance(np.asarray(out, dtype=float)) - luminance(pixels)
        assert abs(delta[30, 180]) < 3
        assert 5 < delta[120, 180] < 15
        assert out.getpixel((180, 200)) == (0, 0, 0)


def test_dark_ceiling_and_blue_floor_are_not_sky():
    sample = city()[::-1].astype(np.float32) / 255
    assert classify(sample).sky_weight == 0
    wall = sample.copy()
    wall[:, :192] = (0, .28, .82)
    wall[:, 192:] = .06
    assert classify(wall).sky_weight == 0
