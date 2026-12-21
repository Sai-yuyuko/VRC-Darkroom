"""Main entrypoint for VRC-Darkroom (GUI by default, or --cli for headless mode)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from vrc_darkroom import AVAILABLE_STYLES, OptimizerConfig, VRChatPhotoWatcher
from vrc_darkroom.config import WATERMARK_POSITIONS
from vrc_darkroom.paths import default_output_dir, detect_vrchat_photo_dir


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="VRC-Darkroom",
        description="Automatic VRChat photo folder watcher and color-grading tool",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in headless CLI mode instead of launching the desktop GUI",
    )
    parser.add_argument(
        "--watch",
        type=Path,
        default=None,
        help="VRChat photo directory (auto-detected by default)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output directory for optimized photos",
    )
    parser.add_argument(
        "--style",
        choices=list(AVAILABLE_STYLES.keys()),
        default="adaptive_airy",
        help="Color-grading preset (default: adaptive_airy)",
    )
    parser.add_argument(
        "--size",
        default="2560x1440",
        help="Target resolution (e.g. 2560x1440) or 'all'",
    )
    parser.add_argument(
        "--no-portrait",
        action="store_true",
        help="Disable matching portrait-rotated photos (e.g. 1440x2560)",
    )
    parser.add_argument(
        "--format",
        choices=["PNG", "JPEG", "BOTH"],
        default="PNG",
        help="Output format: PNG, JPEG, or BOTH (default: PNG)",
    )
    parser.add_argument("--metadata", choices=["archive", "share", "private"], default="share")
    parser.add_argument("--no-highlight-protection", action="store_true",
                        help="Disable automatic protection for bright scenes")
    parser.add_argument("--watermark", type=Path, default=None,
                        help="Optional transparent PNG signature watermark path")
    parser.add_argument("--watermark-pos", choices=list(WATERMARK_POSITIONS),
                        default="bottom-right", help="Watermark corner position")
    parser.add_argument("--watermark-scale", type=float, default=0.20,
                        help="Watermark width ratio (0.10-0.35, default: 0.20)")
    parser.add_argument("--watermark-opacity", type=float, default=0.85,
                        help="Watermark opacity (0.30-1.00, default: 0.85)")
    return parser.parse_args(argv)


def run_cli(args: argparse.Namespace) -> None:
    watch_dir = args.watch or detect_vrchat_photo_dir()
    output_dir = args.output or default_output_dir(watch_dir)

    target_size = None
    if args.size.lower() != "all":
        w, h = args.size.lower().split("x")
        target_size = (int(w), int(h))

    config = OptimizerConfig(
        watch_dir=watch_dir,
        output_dir=output_dir,
        target_size=target_size,
        allow_portrait=not args.no_portrait,
        style=args.style,
        output_format=args.format,
        metadata_mode=args.metadata,
        highlight_protection=not args.no_highlight_protection,
        watermark_enabled=args.watermark is not None,
        watermark_path=str(args.watermark) if args.watermark is not None else "",
        watermark_position=args.watermark_pos,
        watermark_scale=max(0.10, min(0.35, args.watermark_scale)),
        watermark_opacity=max(0.30, min(1.00, args.watermark_opacity)),
    )
    watcher = VRChatPhotoWatcher(config)
    watcher.start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        watcher.stop()


def main(argv: list[str] | None = None) -> None:
    args = parse_cli_args(argv)
    if args.cli:
        run_cli(args)
        return
    from vrc_darkroom.gui import run_gui

    run_gui()


if __name__ == "__main__":
    main(sys.argv[1:])
