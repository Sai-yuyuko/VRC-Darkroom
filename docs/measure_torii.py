"""Run from the repository root with python -m docs.measure_torii."""

from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from vrc_darkroom import airy
from vrc_darkroom.config import OptimizerConfig


def report(label, image):
    rgb = np.asarray(image)
    y = airy.luminance(rgb.astype(np.float32))
    red = rgb[1110:1160, 1130:1190, 0]
    print(f"{label:34} {y.mean():7.2f} {y[50:320, 70:700].mean():7.2f}"
          f" {y[1110:1160, 1130:1190].mean():7.2f} {y[1025:1090, 1085:1165].mean():7.2f}"
          f" {y[900:1010, 190:460].mean():7.2f} {100 * (red == 255).mean():8.2f}%"
          f" {100 * (rgb[..., 0] == 255).mean():8.2f}%")


def main():
    folder = Path(__file__).parent / "images" / "torii"
    source = Image.open(folder / "original.webp").convert("RGB")
    expected = Image.open(folder / "v3.7.webp").convert("RGB")
    print(f"{'Image':34}   Frame     Sky   Cheek     Eye    Deck  Cheek R%  Frame R%")
    report("Camera", source)
    legacy = Image.open(folder / "v3.5.webp").convert("RGB")
    report("Archived v3.5", legacy)
    report("Archived v3.7", expected)

    preview = source.resize((384, 216), Image.Resampling.BOX)
    rgb = np.asarray(preview, dtype=np.float32) / 255
    y = airy.luminance(rgb)
    rb = rgb[..., 0] - rgb[..., 2]
    h = round(.28 * len(y))
    amber = airy._smooth(.10, .24, rb) * airy._smooth(.38, .62, y)
    print("Upper blue, upper amber, lower amber:",
          airy._blue_dark(y[:h], -rb[:h]).mean(), amber[:h].mean(), amber[h:].mean())
    for label, sample in (("Upright", rgb), ("Flipped", rgb[::-1])):
        scene = airy.classify(sample, None, spatial=True)
        print(label, scene.name, scene.illuminated_weight)

    detector = airy._illuminated_night
    for enabled in (False, True):
        with patch.object(airy, "_illuminated_night", detector if enabled else lambda *_: 0.):
            for guard in (False, True):
                config = OptimizerConfig(highlight_protection=guard)
                output, scene = airy.grade(source, None, config)
                report(f"{scene.name}, protection={guard}", output)
                if not enabled and not guard:
                    diff = np.abs(np.asarray(output, dtype=np.int16) - np.asarray(legacy))
                    print("Both off vs archived v3.5: differing pixels, total pixels, max channel error:",
                          np.count_nonzero(diff.any(axis=2)), diff.shape[0] * diff.shape[1], diff.max())
                if enabled and guard:
                    print("Current output matches archived v3.7:", np.array_equal(output, expected))


if __name__ == "__main__":
    main()
