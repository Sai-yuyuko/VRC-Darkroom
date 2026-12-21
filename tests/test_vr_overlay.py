"""Unit tests for SteamVR floating overlay math, input shortcuts, rendering, and config."""

from __future__ import annotations

import numpy as np

from vrc_darkroom.config import OptimizerConfig
from vrc_darkroom.vr_overlay import (
    BTN_A_MASK,
    BTN_GRIP_MASK,
    BTN_MENU_MASK,
    DoubleTapDetector,
    PANEL_HEIGHT_M,
    PANEL_HEIGHT_PX,
    PANEL_WIDTH_M,
    PANEL_WIDTH_PX,
    PanelDoubleBuffer,
    VROverlayController,
    VROverlayRenderer,
    compose_3x4,
    compute_cursor_in_panel,
    compute_laser_offset,
    compute_left_hand_offset,
    compute_panel_transform,
    compute_pointer_ray,
    intersect_ray_panel,
    is_steamvr_running,
    render_cursor_texture,
    render_laser_texture,
)


def test_double_tap_detector_and_chord() -> None:
    det = DoubleTapDetector(window_sec=0.42)

    # First tap does not fire
    assert det.update("right_a", BTN_A_MASK, 0, 1.00) is False
    # Held down frame does not re-trigger
    assert det.update("right_a", BTN_A_MASK, 0, 1.05) is False
    assert det.update("right_a", 0, 0, 1.10) is False
    # Second tap within window fires
    assert det.update("right_a", BTN_A_MASK, 0, 1.25) is True
    assert det.update("right_a", 0, 0, 1.30) is False
    # Third tap immediately after must NOT fire (reset after firing)
    assert det.update("right_a", BTN_A_MASK, 0, 1.35) is False

    # Expired tap should not fire
    det.reset()
    assert det.update("left_y", 0, BTN_MENU_MASK, 2.00) is False
    assert det.update("left_y", 0, 0, 2.05) is False
    assert det.update("left_y", 0, BTN_MENU_MASK, 2.60) is False

    # Grip + A chord fires on single rising edge when Grip is held
    det.reset()
    assert det.update("grip_a", BTN_A_MASK, 0, 3.00) is False
    assert det.update("grip_a", 0, 0, 3.05) is False
    assert det.update("grip_a", BTN_GRIP_MASK | BTN_A_MASK, 0, 3.10) is True


def test_panel_transform_and_ray_intersection() -> None:
    # HMD at origin looking straight down -Z
    hmd = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 1.5],
            [0.0, 0.0, 1.0, 0.0],
        ],
        dtype=np.float32,
    )
    panel = compute_panel_transform(hmd, distance=0.85, y_offset=-0.12)
    assert np.allclose(panel[:, 3], [0.0, 1.38, -0.85], atol=1e-5)

    # Center ray hits (0.5, 0.5)
    uv_center = intersect_ray_panel(
        np.array([0.0, 1.38, 0.0]),
        np.array([0.0, 0.0, -1.0]),
        panel,
        PANEL_WIDTH_M,
        PANEL_HEIGHT_M,
    )
    assert uv_center is not None
    assert abs(uv_center[0] - 0.5) < 1e-4 and abs(uv_center[1] - 0.5) < 1e-4

    # Upper-right hit -> u > 0.5, v < 0.5
    uv_ur = intersect_ray_panel(
        np.array([0.1, 1.43, 0.0]),
        np.array([0.0, 0.0, -1.0]),
        panel,
        PANEL_WIDTH_M,
        PANEL_HEIGHT_M,
    )
    assert uv_ur is not None and uv_ur[0] > 0.5 and uv_ur[1] < 0.5

    # Ray pointing away or off-panel returns None
    assert intersect_ray_panel(np.array([0.0, 1.38, 0.0]), np.array([0.0, 0.0, 1.0]), panel) is None
    assert intersect_ray_panel(np.array([2.0, 1.38, 0.0]), np.array([0.0, 0.0, -1.0]), panel) is None


def test_vr_renderer_themes_languages_and_hit_test() -> None:
    renderer = VROverlayRenderer()
    for lang in ("en", "zh", "ja"):
        for season in ("spring", "summer", "autumn", "winter"):
            for theme in ("dark", "light"):
                img = renderer.render(
                    style="adaptive_airy",
                    frame_style="classic_white",
                    metadata_mode="share",
                    watermark_enabled=True,
                    watching=True,
                    processed=3,
                    language=lang,
                    theme=theme,
                    season=season,
                    last_scene_text="Airy v3 | Night | 0.80x",
                    vr_toggle_binding="right_a",
                    hover_uv=(0.5, 0.5),
                )
                assert img.mode == "RGBA"
                assert img.size == (PANEL_WIDTH_PX, PANEL_HEIGHT_PX)

    # Verify hit boxes for style button, frame button, watch CTA, and close button
    for index, style in enumerate(("adaptive_airy", "natural", "film", "dream", "none")):
        assert renderer.hit_test((24 + index * 144 + 66) / PANEL_WIDTH_PX, 0.28) == ("style", style)
    assert renderer.hit_test(0.38, 0.54) == ("frame", "classic_white")
    assert renderer.hit_test(0.18, 0.78) == ("toggle_watch", "")
    assert renderer.hit_test(640 / PANEL_WIDTH_PX, 0.78) == ("toggle_watermark", "")
    assert renderer.hit_test(0.94, 0.08) == ("close", "")


def test_vr_overlay_config_round_trip() -> None:
    cfg = OptimizerConfig(vr_overlay_enabled=False, vr_toggle_binding="grip_a")
    restored = OptimizerConfig.from_dict(cfg.to_dict())
    assert restored.vr_overlay_enabled is False
    assert restored.vr_toggle_binding == "grip_a"

    fallback = OptimizerConfig.from_dict({"vr_toggle_binding": "invalid_key"})
    assert fallback.vr_toggle_binding == "right_a"


def test_steamvr_guard_skips_openvr_init_when_not_running(monkeypatch) -> None:
    import openvr

    assert isinstance(is_steamvr_running(), bool)

    called = False

    def fail_init(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("openvr.init must not be called when vrserver.exe is not running")

    monkeypatch.setattr("vrc_darkroom.vr_overlay.is_steamvr_running", lambda: False)
    monkeypatch.setattr(openvr, "init", fail_init)

    ctrl = VROverlayController(on_action=lambda a, v: None)
    ctrl.start()
    try:
        import time

        time.sleep(0.15)
        assert called is False
    finally:
        ctrl.stop()


def test_left_hand_attachment_and_laser_texture() -> None:
    # Left controller at (-0.25, 1.1, -0.35), identity rotation
    left_ctrl = np.array(
        [
            [1.0, 0.0, 0.0, -0.25],
            [0.0, 1.0, 0.0, 1.10],
            [0.0, 0.0, 1.0, -0.35],
        ],
        dtype=np.float32,
    )
    panel_world = compose_3x4(left_ctrl, compute_left_hand_offset())
    panel_center = panel_world[:, 3]

    # Ray from right hand aimed directly at panel center must hit (0.5, 0.5)
    right_origin = np.array([0.25, 1.15, -0.10], dtype=np.float32)
    ray_dir = panel_center - right_origin
    uv = intersect_ray_panel(
        right_origin, ray_dir, panel_world, PANEL_WIDTH_M, PANEL_HEIGHT_M
    )
    assert uv is not None
    assert abs(uv[0] - 0.5) < 1e-4 and abs(uv[1] - 0.5) < 1e-4

    laser_off = compute_laser_offset()
    assert laser_off.shape == (3, 4) and laser_off[2, 3] < 0

    beam = render_laser_texture((245, 169, 199, 255))
    assert beam.mode == "RGBA" and beam.size == (8, 720)

    # Pitched pointer ray must angle downward (-Y) and match laser offset Y axis
    ident = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]], dtype=np.float32)
    origin, world_dir = compute_pointer_ray(ident)
    assert np.allclose(origin, [0, 0, 0])
    assert world_dir[1] < -0.5 and world_dir[2] < -0.5
    assert np.allclose(laser_off[:, 1], world_dir, atol=1e-5)

    c_mat = compute_cursor_in_panel(0.5, 0.5)
    assert np.allclose(c_mat[:, 3], [0.0, 0.0, 0.003], atol=1e-5)
    cur = render_cursor_texture((245, 169, 199, 255))
    assert cur.mode == "RGBA" and cur.size == (32, 32)


def test_panel_double_buffer_never_uploads_to_visible_overlay() -> None:
    class FakeVROverlay:
        def __init__(self) -> None:
            self.shown: set[int] = set()
            self.sort_order: dict[int, int] = {}
            self.uploads: list[int] = []

        def showOverlay(self, handle: int) -> None:
            self.shown.add(handle)

        def hideOverlay(self, handle: int) -> None:
            self.shown.discard(handle)

        def setOverlaySortOrder(self, handle: int, order: int) -> None:
            self.sort_order[handle] = order

        def destroyOverlay(self, handle: int) -> None:
            self.shown.discard(handle)

    fake = FakeVROverlay()
    buf = PanelDoubleBuffer(fake, (10, 20), overlap_sec=0.045)

    def upload(handle: int) -> None:
        assert handle not in fake.shown, f"uploaded to visible overlay {handle}"
        fake.uploads.append(handle)

    buf.show_initial(upload)
    assert fake.shown == {10}
    assert fake.uploads == [10]

    assert buf.swap(upload, now=1.00) is True
    assert fake.uploads == [10, 20]
    assert fake.shown == {10, 20}
    assert fake.sort_order[20] > fake.sort_order[10]
    assert buf.can_upload is False

    # Cannot swap again until the overlap window elapses
    assert buf.swap(upload, now=1.01) is False
    assert fake.uploads == [10, 20]

    buf.tick_swap(1.02)
    assert buf.can_upload is False
    assert fake.shown == {10, 20}

    buf.tick_swap(1.05)
    assert buf.can_upload is True
    assert fake.shown == {20}

    # Next swap uploads into the now-hidden handle 10
    assert buf.swap(upload, now=1.06) is True
    assert fake.uploads == [10, 20, 10]
    assert fake.shown == {10, 20}
    assert fake.sort_order[10] > fake.sort_order[20]

    buf.hide_all()
    assert fake.shown == set()
    assert buf.can_upload is True
