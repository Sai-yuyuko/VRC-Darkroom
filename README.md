**English** | [简体中文](README.zh-CN.md) | [日本語](README.ja.md)

# VRC-Darkroom

A lightweight, **CPU-only** background darkroom and **SteamVR wrist overlay** for **VRChat** photography.  
It watches your VRChat photo folder (including `YYYY-MM` monthly subfolders), waits for VRChat and [**VRCX**](https://github.com/vrcx-team/VRCX) to finish writing metadata, applies adaptive color grading on the CPU without touching your GPU/VRAM, optionally renders a VRCX photography info frame, and exports ready-to-share photos to a separate folder.

![VRC-Darkroom Hero Showcase](docs/images/hero-endless-hug.webp)

---

## Visual Showcase

### Before & After — Adaptive Airy v3.7

| Twilight Lantern Portrait (`Endless hug / 永遠の抱擁`) |
| :---: |
| ![Before and After - Endless hug](docs/images/compare-endless-hug.jpg) |

| Starlight & Silhouette (`Orion`) |
| :---: |
| ![Before and After - Orion](docs/images/compare-orion.jpg) |

### Four Color-Grading Presets & VRCX Photo Frames

| 4 Looks (`Natural` · `Airy` · `Film` · `Dream`) | Blurred Glass VRCX Frame (`ツクヨミ`) |
| :---: | :---: |
| ![Four Color Presets](docs/images/presets-grid.jpg) | ![Blurred Glass Frame](docs/images/tsukuyomi-glass.jpg) |

### Desktop Companion & SteamVR Left-Hand Overlay

| Hakugyokurou Glassmorphic Desktop UI | SteamVR Left-Hand Wrist Panel |
| :---: | :---: |
| ![Desktop UI](docs/images/desktop-ui.jpg) | ![SteamVR Left-Hand Overlay](docs/images/vr-overlay.jpg) |

---

## Key Features

- **Adaptive Airy v3.7 CPU Engine** (pure NumPy + Pillow, zero GPU/VRAM overhead during VR):
  - **Continuous Multi-Scene Blending**: Smoothly blends Daylight, Sunset, Backlit, Night, Illuminated Night, Neon, Dusk, High-Key, Low-Contrast, and Alpha-Weighted Cutout profiles without sudden shot-to-shot jumps.
  - **Four Looks**: **Airy** (`adaptive_airy`, default), **Natural** (`natural`, v3.3 baseline), **Film** (`film`), and **Dream** (`dream`).
  - **Highlight & Skin Protection**: Automatic + local highlight protection (`0.72–0.96`) with per-channel soft-knee roll-off (`>0.85`) preserves deep night skies, eyes, and pale-skin highlights.
  - **RGBA Transparent Cutout Support**: Alpha-weighted tone analysis prevents hidden transparent RGB colors from tinting cutouts and skips spatial bloom to avoid edge halos.
- **SteamVR Left-Hand Floating Overlay**:
  - Toggle in VR with a remappable controller shortcut (default: **Double-tap Right A**; supports Right B, Left X, Left Y, Right Grip + A).
  - Attaches to your left controller like a wrist tablet, with a pitched right-hand laser pointer, double-buffered zero-flicker rendering, and haptic feedback.
  - **Never auto-launches SteamVR**: Uses a Win32 process guard (`vrserver.exe`) so desktop usage stays lightweight.
- **VRCX-Aware Workflow & Privacy Modes**:
  - **Auto Path Detection**: Reads `picture_output_folder` from `%LocalAppData%Low\VRChat\VRChat\config.json` and falls back to `SHGetKnownFolderPath(FOLDERID_Pictures)` (OneDrive-safe).
  - **Concurrent Burst Settle Pool**: Up to 8 files settle concurrently (`1.2s` default) so VRCX finishes writing `Description` metadata before grading starts.
  - **3 Optional Photo Frames**: **Classic White**, **Darkroom Black**, and **Blurred Glass** — reading `world.name` and `author.displayName` (never exposes `players`).
  - **3 Metadata Modes**: **Share** (keeps world/author/time + ICC/DPI, strips `players`), **Private** (strips all metadata, timestamps, and frames), and **Archive** (keeps full original VRCX data).
  - **Portrait Ready**: Matches both `2560×1440` and rotated `1440×2560` shots.
- **Modern Desktop UI & CLI**:
  - Edge WebView2 (`pywebview`) UI with 4 seasonal palettes (Spring / Summer / Autumn / Winter) × Dark/Light themes, **EN / 中文 / 日本語** switcher, system tray resident mode (`pystray`), single-instance guard, and headless `--cli` mode.

---

## Quick Start

### Option 1: Portable Windows Release (Recommended)

1. Download `VRC-Darkroom-v1.0.0-win64.zip` from [**GitHub Releases**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest).
2. Extract the `VRC-Darkroom` folder anywhere and run `VRC-Darkroom.exe`.
3. Click **Auto Detect** (if needed), pick your preset & frame, and click **Start Watching**.

### Option 2: Run From Source

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### Headless CLI Usage

```bash
python app.py --cli --style adaptive_airy --frame classic_white --metadata share --format BOTH
```

### Building the Portable Executable (`--onedir`)

```bash
pip install pyinstaller
python build.py
```

The portable application folder is output to `dist/VRC-Darkroom/`.

---

## Credits & Showcase Sources

- **Companion Tool**: [**VRCX**](https://github.com/vrcx-team/VRCX) — writes VRChat world, author, and session metadata into PNG `Description` chunks used by VRC-Darkroom frames.
- **Showcase Worlds**:
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
- **Showcase Avatars**:
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## License

MIT — see [LICENSE](LICENSE). Bundled fonts are licensed under their respective terms in [`LICENSES/`](LICENSES/).
