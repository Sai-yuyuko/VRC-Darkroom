import json
import threading

import numpy as np
import pytest
from PIL import Image, PngImagePlugin

from vrc_darkroom.airy import _focus_map, _sharpen, classify
from vrc_darkroom.config import OptimizerConfig, load_config
from vrc_darkroom.engine import ImageOptimizer
from vrc_darkroom.watcher import VRChatPhotoWatcher


@pytest.mark.parametrize("name,base,accent", [
    ("daylight", 105, 210),
    ("night", 12, 80),
    ("high_key", 210, 249),
    ("haze", 116, 145),
    ("backlit", 34, 240),
    ("sunset", 35, (248, 162, 82)),
    ("neon", 15, (255, 0, 220)),
])
def test_scenes(name, base, accent):
    rgb = np.full((100, 100, 3), base, dtype=np.uint8)
    rgb[:30] = accent
    profile = classify(rgb.astype(np.float32) / 255)
    assert profile.name == name
    out = np.asarray(ImageOptimizer(OptimizerConfig()).apply(Image.fromarray(rgb)))
    if name in ("backlit", "sunset"):
        assert out[80, 50, 0] > base + 10
    if name == "night":
        assert abs(int(out[80, 50, 0]) - base) <= 2
    if name == "haze":
        assert out.std() > rgb.std()
    if name == "high_key":
        assert out[10, 50, 0] >= 245


@pytest.mark.parametrize("coverage", [4, 8, 12])
def test_dark_scene_small_accent(coverage):
    rgb = np.full((100, 100, 3), .12, dtype=np.float32)
    rgb[:coverage] = (1., .02, .1)
    scene = classify(rgb)
    assert scene.name == "night" and scene.vibrance >= 0


def test_neon_transition():
    profiles = []
    for coverage in range(25, 46):
        rgb = np.full((100, 100, 3), .53, dtype=np.float32)
        rgb[:coverage] = (1., 0., .95)
        scene = classify(rgb)
        profiles.append([scene.strength, scene.lift, scene.contrast, scene.vibrance, scene.glow])
    assert profiles[0][3] > 0 > profiles[-1][3]
    assert np.max(np.abs(np.diff(profiles, axis=0))) < .06


def test_twilight_requires_both_warm_light_and_cool_midtones():
    rgb = np.full((120, 200, 3), .12, dtype=np.float32)
    rgb[:24] = (.86, .69, .56)
    assert classify(rgb).name != "dusk"
    rgb[24:60] = (.08, .28, .52)
    assert classify(rgb).name == "dusk"
    rgb[:24] = .72
    assert classify(rgb).name != "dusk"


def test_saturated_shadow_gain_is_limited():
    img = Image.new("RGB", (384, 216), (40, 40, 40))
    img.paste((0, 46, 100), (0, 0, 192, 216))
    out = ImageOptimizer(OptimizerConfig(sharpness_scale=0, bloom_scale=0)).apply(img)
    blue = out.getpixel((72, 100))
    assert blue[0] == 0 and 100 <= blue[2] <= 108
    assert out.getpixel((315, 100))[0] >= 44


def test_focus_follows_off_center_detail_and_ignores_uniform_patterns():
    y, x = np.indices((216, 384))
    pattern = np.where((x // 4 + y // 4) % 2, 50, 150).astype("uint8")
    assert _focus_map(Image.fromarray(pattern))[1] == 0
    edge = Image.new("L", (100, 100), 34)
    edge.paste(240, (0, 0, 100, 30))
    assert _focus_map(edge)[1] == 0
    img = np.full_like(pattern, 100)
    img[40:180, 24:124] = pattern[40:180, 24:124]
    mask, confidence = _focus_map(Image.fromarray(img))
    assert confidence > .8
    assert mask.getpixel((74, 100)) > 240 and mask.getpixel((280, 100)) < 10
    opt = ImageOptimizer(OptimizerConfig(sharpness_scale=0, bloom_scale=0))
    # Compare identical smooth patches surrounded by sharp and blurred regions.
    img[96:105, 70:79] = 100
    result = opt.apply(Image.fromarray(img).convert("RGB"))
    assert result.getpixel((74, 100))[0] > result.getpixel((280, 100))[0]


def test_dense_plaid_receives_less_added_sharpening():
    from PIL import ImageEnhance
    y, x = np.indices((128, 128))
    plaid = np.where((x // 2 + y // 2) % 2, 60, 165).astype("uint8")
    img = Image.fromarray(plaid).convert("RGB")
    baseline = np.asarray(ImageEnhance.Sharpness(img).enhance(1.2), dtype=float)
    guarded = np.asarray(_sharpen(img, .2), dtype=float)
    assert plaid.std() <= guarded.std() < baseline.std()


def test_color_bloom_across_strip_boundary():
    img = Image.new("RGB", (512, 401), (24, 24, 24))
    img.paste((255, 135, 30), (0, 0, 256, 401))
    cfg = OptimizerConfig(sharpness_scale=0, bloom_scale=0)
    opt = ImageOptimizer(cfg)
    base = np.asarray(opt.apply(img), dtype=int)
    cfg.bloom_scale = 2
    diff = np.asarray(opt.apply(img), dtype=int) - base
    red, green, blue = diff[192, 257]
    assert red > green > blue >= 0
    assert np.array_equal(diff[191], diff[192])


def test_alpha_invariance():
    opt = ImageOptimizer(OptimizerConfig())
    crops = []
    for value in (0, 255):
        image = Image.new("RGBA", (512, 512), (value, value, value, 0))
        box = (181, 181, 331, 331)
        image.paste((90, 70, 60, 190), box)
        out = opt.apply(image)
        assert opt.last_scene.name == "cutout"
        assert out.getchannel("A").tobytes() == image.getchannel("A").tobytes()
        crops.append(out.crop(box).tobytes())
    assert crops[0] == crops[1]


def test_night_anchor_and_midtone_lift():
    opt = ImageOptimizer(OptimizerConfig(sharpness_scale=0, bloom_scale=0))
    ramp = np.repeat(np.arange(96, dtype=np.uint8), 8)
    img = Image.fromarray(np.tile(ramp, (80, 1))).convert("RGB")
    row = np.asarray(opt.apply(img))[40, 4::8, 0].astype(int)
    assert opt.last_scene.night_weight == pytest.approx(1)
    assert np.array_equal(row[:8], np.arange(8))
    assert np.min(np.diff(row)) >= 0
    assert 4 <= row[48] - 48 <= 10


def test_warm_light_only_cools_neutral_shadows():
    cfg = OptimizerConfig(style="natural", sharpness_scale=0, bloom_scale=0, auto_strength=False,
                          strength_scale=1.8)
    opt = ImageOptimizer(cfg)
    img = Image.new("RGB", (384, 192), (56, 56, 56))
    img.paste((105, 79, 71), (100, 0, 160, 192))  # warm skin shadow
    img.paste((86, 48, 28), (160, 0, 220, 192))   # wood
    img.paste((134, 14, 8), (220, 0, 260, 192))   # red foliage
    img.paste((245, 245, 245), (360, 0, 384, 20))
    neutral = np.asarray(opt.apply(img), dtype=int)
    assert opt.last_scene.warm_light == 0
    assert np.ptp(neutral[100, 50]) == 0
    img.paste((255, 194, 80), (360, 0, 384, 20))
    diff = np.asarray(opt.apply(img), dtype=int) - neutral
    assert opt.last_scene.warm_light == pytest.approx(1)
    assert -5 <= diff[100, 50, 0] < 0 < diff[100, 50, 2] <= 5
    assert not diff[100, [130, 190, 240]].any()


def test_night_bloom_has_a_faint_wide_halo():
    img = Image.new("RGB", (384, 192), (20, 20, 20))
    img.paste((255, 255, 255), (172, 76, 212, 116))
    cfg = OptimizerConfig(style="natural", sharpness_scale=0, bloom_scale=0)
    opt = ImageOptimizer(cfg)
    base = np.asarray(opt.apply(img), dtype=int)
    cfg.bloom_scale = 1
    halo = np.asarray(opt.apply(img), dtype=int) - base
    assert 0 < halo[96, 222, 0] <= 3
    assert halo[96, 213, 0] > halo[96, 222, 0]
    assert not halo[96, 265].any()


def test_sharing_and_collision(tmp_path):
    src = tmp_path / "photo.png"
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Description", json.dumps({
        "players": ["secret"], "world": {"id": "secret", "name": "Sky"},
        "author": {"displayName": "A", "id": "secret"}}))
    info.add_itxt("other", "secret")
    Image.new("RGB", (90, 70)).save(src, pnginfo=info, icc_profile=b"profile", dpi=(144, 144))
    original = src.read_bytes()
    cfg = load_config(tmp_path / "missing.json")
    assert cfg.metadata_mode == "share"
    cfg.watch_dir = cfg.output_dir = tmp_path
    cfg.target_size = None
    opt = ImageOptimizer(cfg)
    with pytest.raises(ValueError):
        opt.process_file(src)
    assert src.read_bytes() == original
    cfg.output_dir = tmp_path / "out"
    cfg.output_format = "BOTH"
    first, jpg = opt.process_file(src)
    for path in (first, jpg):
        with Image.open(path) as img:
            assert img.info["icc_profile"] == b"profile"
            assert img.info["dpi"] == pytest.approx((144, 144), abs=.02)
            assert "secret" not in str(img.info)
    cfg.output_format = "PNG"
    cfg.metadata_mode = "private"
    cfg.frame_style = "classic_white"
    second, = opt.process_file(src)
    assert first != second
    with Image.open(first) as img:
        assert "secret" not in str(img.info)
        data = json.loads(img.info["Description"])
        assert data["world"] == {"name": "Sky"}
        assert data["author"] == {"displayName": "A"}
    with Image.open(second) as img:
        assert img.size == (90, 70) and not img.info
    assert OptimizerConfig.from_dict(cfg.to_dict()).metadata_mode == "private"


def test_concurrent_settle_and_drain(tmp_path, monkeypatch):
    cfg = OptimizerConfig(watch_dir=tmp_path, output_dir=tmp_path / "out", target_size=None)
    paths = [tmp_path / f"{i}.png" for i in range(4)]
    for path in paths:
        Image.new("RGB", (32, 32)).save(path)
    barrier = threading.Barrier(4, timeout=5)

    def ready(*args):
        barrier.wait()
        return True

    monkeypatch.setattr("vrc_darkroom.watcher.wait_until_file_ready", ready)
    watcher = VRChatPhotoWatcher(cfg)
    for i in range(2):
        watcher.start()
        for path in paths:
            watcher._enqueue(path)
            watcher._enqueue(path)
        watcher.stop()
        assert watcher.processed_count == 4
        assert not watcher._in_flight
        assert watcher._queue.unfinished_tasks == 0
