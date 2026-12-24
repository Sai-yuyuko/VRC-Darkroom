import numpy as np
from PIL import Image

from vrc_darkroom.airy import classify, grade
from vrc_darkroom.config import OptimizerConfig


def test_film_preserves_blue_whites_and_limits_cyan_in_cool_shadows():
    cfg = OptimizerConfig(style="film", auto_strength=False, bloom_scale=0, sharpness_scale=0)

    def color(rgb):
        result, _ = grade(Image.new("RGB", (100, 100), rgb), None, cfg)
        return result.getpixel((50, 50))

    r, g, b = color((180, 195, 210))
    assert b > g + 6 and g > r + 6
    r, g, b = color((55, 56, 74))
    assert 15 < b - r < 36 and g - r < 16
    r, g, b = color((210, 180, 140))
    assert r - b > 70 and r > g > b


def test_backlight_changes_gradually_as_more_bright_ground_enters_frame():
    # Keep the luma spread above the haze transition throughout the sweep.
    rgb = np.full((100, 100, 3), .55, dtype=np.float32)
    rgb[:32] = .10
    scenes = []
    for coverage in range(1, 26):
        rgb[-coverage:] = .9
        scenes.append(classify(rgb))
    assert scenes[0].name == "daylight"
    assert scenes[-1].name == "backlit"
    assert scenes[-1].strength > 1
    for attr in ("strength", "lift"):
        steps = np.diff([getattr(scene, attr) for scene in scenes])
        assert steps.min() >= -1e-6 and steps.max() < .045
