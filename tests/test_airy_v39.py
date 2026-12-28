import numpy as np
import pytest
from PIL import Image

from vrc_darkroom.airy import classify, grade, luminance
from vrc_darkroom.config import OptimizerConfig


@pytest.mark.parametrize("color", [(36, 35, 39), (44, 40, 45), (40, 40, 40)])
def test_film_neutral_black_retains_lift_without_strong_cyan(color):
    cfg = OptimizerConfig(style="film", auto_strength=False, bloom_scale=0, sharpness_scale=0)
    out, _ = grade(Image.new("RGB", (100, 100), color), None, cfg)
    delta = np.asarray(out.getpixel((50, 50))) - color
    assert 10 < luminance(delta) < 22
    assert 0 < delta[2] - delta[0] <= 10
    assert delta[0] > 0


def test_film_shadow_transition_is_monotone():
    ramp = np.tile(np.arange(128, dtype=np.uint8), (96, 1))
    cfg = OptimizerConfig(style="film", auto_strength=False, bloom_scale=0, sharpness_scale=0)
    out, _ = grade(Image.fromarray(ramp).convert("RGB"), None, cfg)
    steps = np.diff(np.asarray(out, dtype=int)[48], axis=0)
    assert steps.min() >= 0 and steps.max() <= 3


def test_amber_lamps_and_sky_with_identical_histograms():
    # Keep 25% of the image warm. Only the placement of the light changes.
    y, x = np.indices((192, 320))
    lamps = np.full((192, 320, 3), .14, dtype=np.float32)
    lamps[(x % 32 < 16) & (y % 32 < 16)] = (.97, .66, .32)
    sky = np.full_like(lamps, .14)
    sky[:48] = (.97, .66, .32)
    night, sunset = classify(lamps), classify(sky)
    assert night.name == "night" and night.night_weight > .9
    assert .75 < night.strength < .95
    assert sunset.name == "sunset" and sunset.strength > 1.2
    assert classify(lamps, spatial=False).name == "sunset"
    assert classify(lamps, spatial=False).strength == pytest.approx(
        classify(sky, spatial=False).strength)


def test_lamp_correction_fades_gradually_as_the_scene_brightens():
    y, x = np.indices((120, 200))
    samples = []
    # Keep the shadow fraction fixed as mean luminance crosses .33 to .41.
    for green in np.linspace(.47, .94, 61):
        image = np.full((120, 200, 3), .21, dtype=np.float32)
        image[(x % 20 < 12) & (y % 20 < 10)] = (.97, green, .32)
        scene = classify(image)
        samples.append([scene.strength, scene.lift, scene.night_weight])
    assert samples[0][2] > .9 and samples[-1][2] == 0
    assert np.abs(np.diff(samples, axis=0)).max() < .08
