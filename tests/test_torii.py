"""Regression checks for the upright Tsukuyomi camera frame in docs/torii-sunset.md."""

from pathlib import Path

import numpy as np
from PIL import Image

from vrc_darkroom.airy import classify, grade, luminance
from vrc_darkroom.config import OptimizerConfig


SOURCE = Path(__file__).resolve().parents[1] / "docs/images/torii/original.webp"


def test_torii_orientation():
    with Image.open(SOURCE) as image:
        preview = image.convert("RGB").resize((384, 216), Image.Resampling.BOX)
    rgb = np.asarray(preview, dtype=np.float32) / 255
    assert classify(rgb, None, spatial=True).name == "illuminated_night"
    assert classify(rgb[::-1], None, spatial=True).name == "sunset"


def test_torii_sky_and_cheek():
    with Image.open(SOURCE) as image:
        source = image.convert("RGB")
    assert source.size == (2560, 1440)
    output, scene = grade(source, None, OptimizerConfig())
    assert scene.name == "illuminated_night"
    before, after = np.asarray(source), np.asarray(output)
    sky = np.s_[50:320, 70:700]
    cheek_red = np.s_[1110:1160, 1130:1190, 0]
    # Allow small rendering differences, while catching the old +25 level lift.
    assert abs(luminance(after[sky]).mean() - luminance(before[sky]).mean()) <= 3
    assert before[cheek_red].max() < 255
    assert after[cheek_red].max() < 255
