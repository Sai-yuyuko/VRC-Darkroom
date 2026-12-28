"""Adaptive Airy v3.9. Scene statistics on a small preview, tone mapping in strips."""

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

from .config import OptimizerConfig


@dataclass(frozen=True)
class Scene:
    name: str
    strength: float
    lift: float
    contrast: float
    vibrance: float
    glow: float
    shadows: float
    highlights: float
    night_weight: float = 0.
    warm_light: float = 0.
    highlight_pressure: float = 0.
    illuminated_weight: float = 0.
    sky_weight: float = 0.

    def protection(self, config: OptimizerConfig) -> float:
        if not config.highlight_protection or config.style == "natural":
            return 0.
        return self.highlight_pressure * min(1., config.strength_scale)


def luminance(rgb: np.ndarray) -> np.ndarray:
    return .2126 * rgb[..., 0] + .7152 * rgb[..., 1] + .0722 * rgb[..., 2]


def _smooth(lo, hi, value):
    t = np.clip((value - lo) / (hi - lo), 0., 1.)
    return t * t * (3 - 2 * t)


def _blue_dark(y, blue_minus_red):
    return _smooth(.03, .10, blue_minus_red) * (1 - _smooth(.29, .47, y))


def _illuminated_night(y, rb):
    """Compare the upper 28% with the light below it. Never infer sky from darkness alone."""
    if len(y) < 2:
        return 0.
    h = max(1, round(.28 * len(y)))
    sky = _blue_dark(y[:h], -rb[:h]).mean()
    amber = _smooth(.10, .24, rb) * _smooth(.38, .62, y)
    lower = amber[h:].mean()
    return float(_smooth(.28, .66, sky) * _smooth(.05, .17, lower)
                 * _smooth(.015, .12, lower - amber[:h].mean()))


def _warm_lamps(y, warm):
    """Look for local light/dark structure in the warm pixels of a dim scene."""
    if min(y.shape) < 8:
        return 0.
    # Windows and lanterns break up the light, even with a blurred background.
    # A broad sky gradient has little residual away from the horizon.
    blur = ImageFilter.BoxBlur(max(1., min(y.shape) * .035))
    gray = Image.fromarray(np.rint(y * 255).astype("uint8"))
    residual = ImageChops.difference(gray, gray.filter(blur))
    texture = np.asarray(residual.filter(blur), dtype=np.float32) / 255
    structured = (warm * _smooth(.018, .085, texture)).sum() / max(warm.sum(), 1e-5)
    return float(_smooth(.39, .64, structured))


def _smooth_blue_sky(rgb, y, vivid_pixels):
    """Discount broad blue gradients, retaining fine lights and colorful edges."""
    h, w = y.shape
    if min(h, w) < 8:
        return 0., 0.
    # Measure color variation, including boundaries of equal-luminance hues.
    radius = max(1., max(h, w) * .012)
    preview = Image.fromarray(np.rint(rgb * 255).astype("uint8"))
    residual = ImageChops.difference(preview, preview.filter(ImageFilter.GaussianBlur(radius)))
    texture = np.asarray(residual.filter(ImageFilter.BoxBlur(radius))).max(axis=-1) / 255.
    blue = _smooth(.08, .24, rgb[..., 2] - np.maximum(rgb[..., 0], rgb[..., 1]))
    flat = blue * (1 - _smooth(.015, .065, texture)) * (1 - _smooth(.34, .52, y))
    upper = 1 - _smooth(.30, .50, (np.arange(h) + .5) / h)
    # Only discount pixels that actually contributed to the neon score.
    # A blue wall spanning the whole frame lacks the sky/ground transition.
    candidate = flat * vivid_pixels
    coverage = float((candidate * upper[:, None]).mean())
    separation = coverage / upper.mean() - candidate[h // 2:].mean()
    confidence = _smooth(.10, .24, coverage) * _smooth(.08, .35, separation)
    return float(confidence), float(confidence * coverage)


def classify(rgb: np.ndarray, alpha: np.ndarray | None = None, *,
             spatial: bool = True) -> Scene:
    """Inputs in [0, 1]. Weight partially covered pixels by their opacity."""
    y = luminance(rgb)
    weights = np.ones_like(y) if alpha is None else alpha
    total = float(weights.sum())
    if not total:
        return Scene("cutout", .3, 0, 0, 0, 0, 0, 0)

    def mean(values):
        return float((values * weights).sum()) / total

    low = mean(1 - _smooth(.22, .32, y))
    high = mean(_smooth(.69, .79, y))
    avg = mean(y)
    spread = mean((y - avg) ** 2) ** .5
    peak = rgb.max(axis=-1)
    chroma = peak - rgb.min(axis=-1)
    vivid_pixels = _smooth(.26, .42, chroma) * _smooth(.48, .62, peak)
    vivid = mean(vivid_pixels)

    if alpha is not None:
        return Scene("cutout", .55 + .6 * low, .38, .035, .07, 0, low, high)

    foreground = _smooth(.16, .32, low)
    # Mixed twilight needs both warm light and visible cool midtones.
    # A few lamps or nearly black blue shadows alone are insufficient.
    rb = rgb[..., 0] - rgb[..., 2]
    warm_pixels = _smooth(.11, .23, rb) * _smooth(.4, .5, y)
    warm = mean(warm_pixels)
    illuminated = _illuminated_night(y, rb) if spatial else 0.
    peach = mean(_smooth(.06, .20, rb) * _smooth(.38, .60, y))
    blue = mean(_smooth(.10, .25, -rb) * _smooth(.08, .20, y))
    dusk = (foreground * _smooth(.04, .13, peach) * _smooth(.04, .16, blue)
            * (1 - _smooth(.12, .30, vivid)) * (1 - _smooth(.37, .50, avg)))
    sunset = foreground * _smooth(.09, .21, warm) * _smooth(-.06, .06, warm - .6 * vivid)
    dark = 1 - _smooth(.26, .46, avg)
    sky, discount = _smooth_blue_sky(rgb, y, vivid_pixels) if spatial else (0., 0.)
    neon = _smooth(.24 - .12 * dark, .44 - .16 * dark, max(0., vivid - discount))
    night = max(1 - _smooth(.21, .31, avg), _smooth(.58, .78, low))
    high_key = _smooth(.66, .78, avg) * (1 - _smooth(.04, .12, low))

    # Allocate the remaining weight in priority order. Only the log label
    # switches discretely. Processing does not depend on file arrival order.
    # A small pan can double the area of bright sky or pavement. Blend
    # backlight over a wider range so strength and shadow lift move together.
    backlit = foreground * _smooth(.03, .23, high)
    profiles = [
        ("illuminated_night", illuminated, .80, .18, .075, .045, .045),
        ("dusk", dusk, .88, .32, .06, .065, .085),
        ("sunset", sunset, 1 + .56 * low, .68, .045, .025, .055),
        ("neon", neon, .65 - .35 * vivid, .075, .04, -.09, .025),
        ("backlit", backlit, 1 + .65 * low, .72, .055, .055, .06),
        ("night", night, .73 + .4 * avg, .32, .075, .08, .12),
        ("high_key", high_key, .3 + .3 * (1 - high), .06, -.035, .04, .12),
        ("haze", 1 - _smooth(.11, .19, spread), 1.35 - 2 * spread, .18, .26, .13, .015),
        ("daylight", 1., .45 + .75 * low, .34, .06, .10, .09),
    ]
    remaining = 1.
    scores = {}
    for name, confidence, *_ in profiles:
        score = remaining * confidence
        scores[name] = score
        remaining -= score
    # Reassign only the sunset share. Releasing it to the priority chain
    # would route saturated amber lamps into the neon or backlit profile.
    dim = 1 - _smooth(.33, .41, avg)
    if spatial and dim and scores["sunset"]:
        lamps = scores["sunset"] * dim * _warm_lamps(y, warm_pixels)
        scores["sunset"] -= lamps
        scores["night"] += lamps
    params = sum(scores[name] * np.asarray(values) for name, _, *values in profiles)
    params[0] = np.clip(params[0], .3, 1.4)
    # Bright amber lights can occupy a tiny fraction of a night shot.
    # Require green as well as red to avoid counting dark red foliage.
    amber = mean(_smooth(.53, .72, y) * _smooth(.08, .24, rgb[..., 0] - rgb[..., 2])
                 * _smooth(.02, .14, rgb[..., 1] - rgb[..., 2]))
    # Isolated lamps and specular points should keep their glow. Require a
    # sizeable near-white tail and substantial bright coverage together.
    near_white = mean(_smooth(.88, .98, y))
    pressure = _smooth(.04, .22, near_white) * _smooth(.15, .46, high)
    return Scene(max(scores, key=scores.get), *params.tolist(), low, high,
                 float(scores["night"]), float(_smooth(.0002, .002, amber)),
                 float(pressure), float(scores["illuminated_night"]),
                 float(sky * scores["night"] * (1 - _smooth(.14, .24, avg))))


def _focus_map(gray: Image.Image) -> tuple[Image.Image | None, float]:
    """Estimate selective focus from clustered detail, without assuming a centered face."""
    radius = max(gray.size)
    if min(gray.size) < 3:
        return None, 0.
    # A lone horizon or architectural edge is not evidence of shallow focus.
    gy, gx = np.gradient(np.asarray(gray, dtype=np.float32))
    two_axes = min(np.abs(gx).mean(), np.abs(gy).mean())
    residual = ImageChops.difference(gray, gray.filter(ImageFilter.GaussianBlur(1)))
    detail = residual.point(lambda x: min(255, 8 * x)).filter(
        ImageFilter.GaussianBlur(max(5, radius * .016)))
    field = np.asarray(detail, dtype=np.float32)
    median, high = np.percentile(field, [50, 95])
    # Ignore flat scenes, sparse isolated edges and uniformly detailed landscapes.
    confidence = float(_smooth(.12, .75, two_axes) * _smooth(32, 65, high)
                       * (1 - _smooth(.09, .26, median / max(high, 1))))
    if not confidence:
        return None, 0.
    mask = _smooth(.18 * high, .65 * high, field)
    soft = Image.fromarray(np.rint(mask * 255).astype('uint8')).filter(
        ImageFilter.GaussianBlur(radius * .023))
    return soft, confidence


def _sharpen(img: Image.Image, amount: float) -> Image.Image:
    """Suppress added sharpening where fine lines repeat within a small neighborhood."""
    gray = img.convert("L")
    edges = ImageChops.difference(gray, gray.filter(ImageFilter.GaussianBlur(1)))
    density = edges.point(lambda x: min(255, 8 * x)).filter(ImageFilter.BoxBlur(4))
    protection = density.point((220 * _smooth(32, 112, np.arange(256))).astype(int).tolist())
    sharp = ImageEnhance.Sharpness(img).enhance(1 + amount)
    return Image.composite(img, sharp, protection)


def _look(rgb, y, saturation, guard, focus_weight, style, k):
    """Shape graded midtones and split-tone in place. Masks use source luminance."""
    power = np.minimum(k, 1.35)
    mid = _smooth(.04, .17, y) * (1 - _smooth(.54, .83, y))
    shadow = (1 - _smooth(.12, .54, y)) * _smooth(.012, .14, y)
    light = _smooth(.40, .79, y) * (1 - _smooth(.83, 1., y))
    # Preserve skin and saturated emitters. Avoid pushing tinted shadows to cyan.
    neutral = (1 - .8 * saturation) * (1 - .65 * _smooth(.04, .23, rgb[..., 0] - rgb[..., 2]))
    if style == "adaptive_airy":
        lift = mid * (.014 + .036 * focus_weight) * (1 - guard)
        shade, sun = (-.032, .022, .052), (.024, .012, -.015)
    elif style == "film":
        # A soft toe, contrast through the middle and a warm shoulder.
        # Keep the split tone on neutrals, but avoid warming blue whites
        # or adding a second cyan cast to already cool shadows.
        cool = _smooth(0., .10, rgb[..., 2] - rgb[..., 0])
        light *= 1 - .85 * cool
        shadow *= 1 - .65 * cool
        lift = .026 * (1 - y) ** 6 + .16 * (y - .45) * y * (1 - y) * 4
        lift += .041 * mid * focus_weight
        shade, sun = (-.058, .072, .092), (.068, .012, -.072)
        # Replace most of the cyan offset on near-black neutrals with its
        # luminance equivalent. Preserve the toe and the higher split tones.
        black = (1 - _smooth(.18, .36, y)) * (1 - _smooth(.16, .40, saturation))
        removed = .78 * black * shadow
        lift += float(luminance(np.asarray(shade))) * removed * neutral
        shadow -= removed
        rgb += .12 * (y[..., None] - rgb) * power[..., None]
    else:  # Dream: pastel blacks, soft contrast and luminous pink highlights.
        lift = .067 * (1 - y) ** 3 + mid * (.035 + .036 * focus_weight)
        shade, sun = (.067, .013, .098), (.049, -.014, .042)
        rgb += .20 * (y[..., None] - rgb) * power[..., None]
    shadow *= neutral
    light *= 1 - .75 * saturation
    for i in range(3):
        change = power * (lift + shadow * shade[i] + light * sun[i])
        # Taper positive offsets near each channel's ceiling instead of clipping hues.
        channel = rgb[..., i]
        channel += np.where(change > 0, change * np.clip((1 - channel) * 5, 0, 1), change)


def _protect_highlights(rgb, y, surround, pressure):
    """Give surviving near-white tones more separation while keeping whites bright."""
    # Monotone shoulder: compress upper midtones, reserve more output levels
    # for the last 12% of the range. Scale RGB together to preserve hue.
    roll = .080 * _smooth(.45, .86, y) - .070 * _smooth(.88, 1., y)
    # Deepen only the darker side of fine lines in bright regions. A uniform
    # clipped area contains no detail to recover.
    detail = np.clip(surround - y, 0, .15) * _smooth(.64, .91, surround)
    target = y - roll - .36 * detail * _smooth(.32, .62, y)
    current = luminance(rgb)
    reduction = np.maximum(current - target, 0) * _smooth(.32, .58, y)
    rgb *= (1 - pressure * reduction / np.maximum(current, 1e-5))[..., None]


def _limit_highlight_gain(rgb, source, peak):
    """Fade added light, then ease each channel into its remaining headroom."""
    fade = (1 - _smooth(.72, .96, peak))[..., None]
    added = np.maximum(rgb - source, 0) * fade
    # Below .85 leave linear headroom. Already bright channels start their
    # shoulder at the original value, so no input highlight is flattened.
    linear = np.maximum(.85 - source, 0)
    room = np.maximum(.0001, 1 - source - linear)
    excess = np.maximum(added - linear, 0)
    rgb[:] = np.minimum(rgb, source) + np.minimum(added, linear) + room * np.tanh(excess / room)


def grade(img: Image.Image, alpha: Image.Image | None,
          config: OptimizerConfig) -> tuple[Image.Image, Scene]:
    preview = img.copy()
    if alpha is not None:
        preview.putalpha(alpha)
    # Pillow resizes RGBA in premultiplied form. BOX avoids ringing near cutouts.
    preview.thumbnail((384, 384), Image.Resampling.BOX, reducing_gap=None)
    sample = np.asarray(preview, dtype=np.float32) / 255
    natural = config.style == "natural"
    scene = classify(sample[..., :3], sample[..., 3] if alpha is not None else None,
                     spatial=not natural)
    k = config.strength_scale * (scene.strength if config.auto_strength else 1)
    if not k:
        return img, scene
    local = bloom = focus = None
    style = config.style
    local_guard = config.highlight_protection and not natural and alpha is None
    lit = scene.illuminated_weight
    pressure = scene.protection(config)
    glow = k * scene.glow * config.bloom_scale
    if not natural:
        glow = min(.85, glow + min(k, 1.25) * config.bloom_scale *
                   {"adaptive_airy": .15, "film": .065, "dream": .38}[style])
    haze_compensation = .014 * _smooth(.10, .20, scene.contrast)
    night = scene.night_weight
    sky = scene.sky_weight
    cool = min(.018, .019 * k) * night * scene.warm_light
    if alpha is None:
        gray = preview.convert("L")
        glow *= 1 - .40 * lit
        if pressure:
            glow *= 1 - .94 * pressure
            # Blur once before strip processing to avoid seams at row boundaries.
            fine = img.convert("L").filter(ImageFilter.GaussianBlur(
                max(1.5, min(img.size) * .003)))
        focus, confidence = _focus_map(gray)
        if focus is not None:
            focus = focus.resize(img.size, Image.Resampling.BILINEAR)
        local = gray.filter(ImageFilter.GaussianBlur(
            max(preview.size) * .022)).resize(img.size, Image.Resampling.BILINEAR)
        if glow > 0:
            # Preserve the emitter hue, including bright low-luminance reds and blues.
            light = .7 * sample.max(axis=-1) + .3 * luminance(sample)
            start = .70 if natural else {"adaptive_airy": .60, "film": .62, "dream": .58}[style]
            bright = sample * _smooth(start, .97 if natural else .91, light)[..., None]
            emitters = Image.fromarray((bright * 255 + .5).astype("uint8"))
            bloom = emitters.filter(ImageFilter.GaussianBlur(max(preview.size) * .009))
            if night:
                wide = emitters.filter(ImageFilter.GaussianBlur(max(preview.size) * .028))
                bloom = Image.blend(bloom, wide, .35 * night)
            if not natural:
                mist = emitters.filter(ImageFilter.GaussianBlur(max(preview.size) * .055))
                bloom = Image.blend(bloom, mist, .47 if style == "dream" else .26)

    out = Image.new("RGB", img.size)
    for top in range(0, img.height, 192):
        box = (0, top, img.width, min(top + 192, img.height))
        rgb = np.asarray(img.crop(box), dtype=np.float32) / 255
        y = luminance(rgb)
        peak = rgb.max(axis=-1)
        protect = local_guard
        if protect:
            source = rgb.copy()
        saturation = (peak - rgb.min(axis=-1)) / (peak + 1e-5)
        # Leave pure black and white fixed. Limit lift near saturated emitters.
        delta = scene.lift * y * (1 - y) ** 2.6 * (1 - peak ** 4)
        mid = 4 * y * (1 - y)
        # Favor local contrast at night so the global S-curve doesn't undo the lift.
        delta += scene.contrast * (1 - .65 * night) * (y - .5) * mid
        if local is not None:
            surround = np.asarray(local.crop(box), dtype=np.float32) / 255
            delta += (.65 + night) * max(scene.contrast, 0) * (y - surround) * mid
            if lit:
                # Preserve blue shadows and give warm structures local contrast.
                amount_mask = _blue_dark(y, rgb[..., 2] - rgb[..., 0])
                warm = _smooth(.04, .24, rgb[..., 0] - rgb[..., 2])
                delta += .09 * lit * warm * (y - surround) * mid
        if night:
            anchor = _smooth(.03, .12, y)
            delta *= 1 - night * (1 - anchor)
        if cool:
            # Don't cool already warm shadows such as skin or wood.
            neutral = (1 - saturation) * (1 - _smooth(.01, .08, rgb[..., 0] - rgb[..., 2]))
            tint = cool * neutral * anchor * (1 - _smooth(.30, .52, y))
        amount = k
        focus_weight = .4
        if focus is not None:
            subject = np.asarray(focus.crop(box), dtype=np.float32) / 255
            focus_weight = .4 + confidence * (subject - .4)
            amount = k * (1 + confidence * (.68 * subject - .50))
            # In low-contrast scenes a stronger S-curve can darken the subject.
            # Offset it gently in the midtones, leaving highlights alone.
            if haze_compensation:
                delta += (haze_compensation * confidence * subject * mid * _smooth(.06, .18, y)
                          * (1 - _smooth(.5, .78, y)))
        # Multiplicative lift also amplifies chroma even at zero vibrance.
        # Limit positive gain, preserving the original hue and true blacks.
        guard = _smooth(.48, .88, saturation) * (1 - _smooth(.15, .35, y))
        delta -= .62 * guard * np.maximum(delta, 0)
        if lit:
            amount *= 1 - .72 * lit * amount_mask
        if sky:
            # Use a tonal mask across the full frame, avoiding a visible horizon seam.
            sky_mask = sky * _smooth(.35, .69, rgb[..., 2]) * _blue_dark(y, rgb[..., 2] - rgb[..., 0])
            amount *= 1 - .90 * sky_mask
        gain = 1 + amount * delta / (y + 1e-5)
        color = scene.vibrance * amount * (
            (1 - saturation) * (1 - guard) if scene.vibrance > 0 else saturation)
        rgb += (rgb - y[..., None]) * color[..., None]
        if not protect:
            gain = np.minimum(gain, 1 / np.maximum(rgb.max(axis=-1), 1e-5))
        rgb *= gain[..., None]
        if cool:
            rgb[..., 0] -= .75 * tint
            rgb[..., 1] += .12 * tint
            rgb[..., 2] += tint
        if not natural:
            look_strength = k * (1 - .78 * lit * amount_mask) if lit else k
            if sky:
                look_strength *= 1 - .90 * sky_mask
            _look(rgb, y, saturation, guard, focus_weight, style, look_strength)
            if sky:
                # Lift the dark building tones with a mostly neutral offset so that
                # blue does not multiply uncontrollably. Anchor the deepest silhouettes.
                lift = (.054 * min(k, 1.2) * sky * _smooth(.007, .060, y)
                        * (1 - _smooth(.12, .28, y)) * (1 - sky_mask))
                rgb += lift[..., None] * (.8 + .4 * rgb)
        if bloom is not None:
            region = (0, top * bloom.height / img.height, bloom.width,
                      box[3] * bloom.height / img.height)
            strip = bloom.resize((img.width, rgb.shape[0]), Image.Resampling.BILINEAR, box=region)
            halo = np.asarray(strip, dtype=np.float32) * (glow / 255)
            if local_guard:
                halo *= (1 - .8 * _smooth(.57, .81, surround))[..., None]
            rgb += (1 - rgb) * halo
        if protect:
            _limit_highlight_gain(rgb, source, peak)
        if pressure:
            _protect_highlights(rgb, y, np.asarray(fine.crop(box), dtype=np.float32) / 255,
                                pressure)
        out.paste(Image.fromarray(np.clip(rgb * 255 + .5, 0, 255).astype("uint8")), box)

    if alpha is None:
        if config.sharpness_scale:
            out = _sharpen(out, (.045 if style == "dream" else .13) * k * config.sharpness_scale)
    return out, scene
