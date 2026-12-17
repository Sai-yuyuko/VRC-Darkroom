"""PyInstaller --onedir build helper for VRC-Darkroom."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from vrc_darkroom.tray import save_ico_file


def main() -> None:
    root = Path(__file__).resolve().parent
    ico_path = save_ico_file(root / "assets" / "vrc_darkroom.ico")
    web_dir = root / "vrc_darkroom" / "web"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "VRC-Darkroom",
        "--icon",
        str(ico_path),
        "--add-data",
        f"{web_dir};vrc_darkroom/web",
        "--collect-all",
        "webview",
        "--collect-all",
        "openvr",
        "--hidden-import",
        "pystray._win32",
        str(root / "app.py"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=root, check=True)
    print(f"Build complete: {root / 'dist' / 'VRC-Darkroom'}")


if __name__ == "__main__":
    main()
