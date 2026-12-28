**English** | [简体中文](README.zh-CN.md) | [日本語](README.ja.md)

# VRC-Darkroom

[![GitHub Release](https://img.shields.io/github/v/release/Sai-yuyuko/VRC-Darkroom?style=flat-square&color=d97757)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%2F11-0078D6?style=flat-square&logo=windows)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#option-2-run-from-source)

A lightweight, **CPU-only** background darkroom and **SteamVR wrist overlay** for **VRChat** photography.  
It watches your VRChat photo folder, waits for VRChat and [**VRCX**](https://github.com/vrcx-team/VRCX) to finish writing photo info, applies adaptive color grading without touching your GPU/VRAM, optionally adds a photography info frame, and saves ready-to-share copies to a separate folder.

> **[Download Latest Windows Release (Portable ZIP)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)** — No installation required; extract and run `VRC-Darkroom.exe`.

![VRC-Darkroom Hero Showcase](docs/images/hero-endless-hug.webp)

---

## Visual Showcase

**Engineering notes** · [Why Did My Program Mistake a Torii Gate for a Sunset?](docs/torii-sunset.md) — Adaptive Airy v3.5 and v3.7 on the same VRChat screenshot, with full-resolution samples and a reproducible test.

### Before & After — Four Looks

| **Airy (Default)** · `Endless hug / 永遠の抱擁` |
| :---: |
| ![Before and After - Airy](docs/images/compare-airy.jpg) |

| **Film** · `空と海の境界 - Where Sky Meets Sea` |
| :---: |
| ![Before and After - Film](docs/images/compare-film.jpg) |

| **Natural** · `Sillent trees` |
| :---: |
| ![Before and After - Natural](docs/images/compare-natural.jpg) |

| **Dream** · `星屑の記憶` |
| :---: |
| ![Before and After - Dream](docs/images/compare-dream.jpg) |

<details>
<summary>More examples: all 4 looks on the same photo, plus Airy on <code>Orion</code></summary>

![Four Color Presets on Same Photo](docs/images/presets-grid.jpg)

![Before and After - Orion](docs/images/compare-orion.jpg)

</details>

### Three VRCX Photo Frames (`ツクヨミ`)

| ![Classic White Frame](docs/images/frame-classic-white.jpg) | ![Darkroom Black Frame](docs/images/frame-darkroom-black.jpg) | ![Blurred Glass Frame](docs/images/frame-blurred-glass.jpg) |
| :---: | :---: | :---: |
| **Classic White** | **Darkroom Black** | **Blurred Glass** |

<details>
<summary>View Full-Size Blurred Glass Frame</summary>

![Blurred Glass Frame Full Size](docs/images/tsukuyomi-glass.jpg)

</details>

### PNG Signature Watermark (Adaptive Shadow)

| Adaptive Contrast Shadow on Bright Snow (`Respite`) |
| :---: |
| ![PNG Signature Watermark on Snow](docs/images/watermark-showcase.jpg) |
| *Auto-trimmed transparent PNG with corner luminance-adaptive drop shadow — white signatures stay crisp even over bright snow.* |

### Desktop Companion & SteamVR Left-Hand Overlay

<p align="center">
  <img src="docs/images/desktop-ui.jpg" width="560" alt="Hakugyokurou Glassmorphic Desktop UI" />
</p>

<p align="center">
  <img src="docs/images/vr-overlay.jpg" width="760" alt="SteamVR Left-Hand Wrist Panel" />
</p>

---

## Key Features

- **Zero GPU / VRAM Overhead in VR**: Runs purely on the CPU so your VRChat frame rate and VRAM stay untouched while taking photos.
- **5 Presets (4 Color-Grading Looks + Original)**: **Airy** (default), **Natural**, **Film**, and **Dream** smoothly adapt to daylight, sunset, backlit portraits, night worlds, and neon scenes; or pick **Original** (`none`) to skip color grading and apply only watermarks/frames (`_Signed` / `_Framed` suffixes, auto-skipping when neither is enabled).
- **Optional PNG Signature Watermark**: Overlay any local transparent PNG signature onto the photo body before framing, with 4 corner positions, size/opacity sliders, automatic contrast drop shadow over bright snow or sky, and a quick **ON / OFF** toggle in the SteamVR wrist overlay.
- **Highlight & Skin-Tone Protection**: Keeps bright night skies, eyes, white hair, and pale-skin avatars detailed instead of blowing them out.
- **SteamVR Left-Hand Wrist Panel**: Double-tap **Right A** (remappable) to summon a floating panel on your left wrist, switch presets/frames with a right-hand laser pointer, and feel haptic clicks—**never auto-launches SteamVR** when used on desktop.
- **3 Optional VRCX Photo Frames**: **Classic White**, **Darkroom Black**, and **Blurred Glass**, showing the world name, photographer, resolution, and date (never exposes the `players` list).
- **Automatic Folder Detection & Portrait Support**: Finds your VRChat `Pictures` folder automatically (even with OneDrive redirection) and supports both `2560×1440` landscape and `1440×2560` portrait shots, plus RGBA transparent cutouts.
- **Trilingual Glassmorphic Desktop UI**: Switch between **English / 中文 / 日本語**, 4 seasonal palettes × Dark/Light themes, minimize to system tray, or run headless via `--cli`.

<details>
<summary>Technical Details (Engine, OpenVR Overlay, and Pipeline)</summary>

- **Adaptive Airy v3.9 Engine (NumPy + Pillow)**:
  - Film keeps dark neutral fabrics closer to their original color while lifting shadows. In dim scenes, local brightness variation helps distinguish lanterns and lit windows from a smooth sunset sky.
  - Film reduces split toning on already cool shadows and highlights. A wider backlight transition keeps exposure changes more gradual as framing shifts.
  - Continuous multi-scene blending across Daylight, Sunset, Backlit, Night, Illuminated Night, Neon, Dusk, High-Key, Low-Contrast, and Alpha-Weighted Cutout profiles.
  - Local highlight protection (`0.72–0.96` gain roll-off) and per-channel soft-knee compression (`>0.85`).
  - Alpha-weighted tone analysis prevents hidden RGB values in transparent areas from tinting cutouts and skips spatial bloom to avoid dark edge halos.
- **Concurrent Burst Settle Pool**: Up to 8 files settle concurrently (`1.2s` default) so VRCX finishes appending `Description` metadata before grading starts.
- **Signature Watermark Engine**: Auto-trims empty transparent margins (`getbbox()`), caches by `(path, mtime_ns)`, computes Rec.709 corner luminance to scale `GaussianBlur` drop-shadow strength, and skips gracefully with a warning if the PNG is moved or corrupted.
- **OpenVR Wrist Overlay**: Ping-pong double-buffered overlay textures eliminate 1-frame click flicker; a Win32 `vrserver.exe` process guard ensures SteamVR is never spawned automatically.
- **Path & App Architecture**: Reads `picture_output_folder` from `%LocalAppData%Low\VRChat\VRChat\config.json` with `SHGetKnownFolderPath(FOLDERID_Pictures)` fallback; Edge WebView2 (`pywebview`), `pystray` tray integration, single-instance guard, and `--cli` mode.

</details>

---

## Privacy & Non-Destructive Workflow

- **Originals Are Never Modified**: VRC-Darkroom only reads your original VRChat screenshots and exports processed copies to a separate output folder.
- **Frames Never Leak Player Lists**: Photo frames only read `world.name` and `author.displayName`; the `players` list is never rendered.
- **Three Export Metadata Modes**:

| Mode | World & Author | Players List | ICC Profile & DPI | Original Timestamps | Photo Frame |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Share** | Kept | Stripped | Kept | Kept | Optional |
| **Private** | Stripped | Stripped | Stripped | Stripped | Disabled |
| **Archive** | Kept | Kept | Kept | Kept | Optional |

---

## Quick Start

### Prerequisites & Notes

- **OS**: Windows 10 / 11 (64-bit). Built-in **Microsoft Edge WebView2 Runtime** is already included on Windows 11 and modern Windows 10; if missing, download it from [Microsoft Edge WebView2](https://developer.microsoft.com/en-us/microsoft-edge/webview2/).
- **VRCX (Optional)**: Auto color grading works standalone without VRCX. [**VRCX**](https://github.com/vrcx-team/VRCX) is only needed if you want world names and photographer names embedded into photo frames.
- **Output & Safety**: Your original VRChat photos are never overwritten; outputs go to a separate folder (configurable in the UI).
- **SmartScreen / Antivirus Notice**: Because the portable `.exe` is unsigned, Windows SmartScreen may show a prompt on first launch (click **More info → Run anyway**). You can verify the download against the SHA-256 checksum on [GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest):
  ```powershell
  Get-FileHash .\VRC-Darkroom-*-win64.zip -Algorithm SHA256
  ```

### Option 1: Portable Windows Release (Recommended)

1. Download `VRC-Darkroom-*-win64.zip` from [**GitHub Releases (Latest)**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest).
2. Extract the `VRC-Darkroom` folder anywhere and run `VRC-Darkroom.exe`.
3. Confirm your detected VRChat photo folder & output folder, choose a preset and frame, and click **Start Watching**.

### Option 2: Run From Source

Requires **Python 3.10 – 3.12** (tested on Python 3.12):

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

## FAQ & Troubleshooting

- **Photos aren't being processed?**  
  Make sure **Start Watching** is active and your **Watch Folder** points to your VRChat `Pictures` directory (including `YYYY-MM` subfolders). If you take photos at a custom resolution other than `2560×1440` or `1440×2560`, adjust or clear the target resolution filter in the UI.
- **The photo frame doesn't show the World name?**  
  VRChat itself does not write world names into PNG files—[**VRCX**](https://github.com/vrcx-team/VRCX) must be running with photo metadata logging enabled. If VRCX writes slightly slowly, keep the settle delay at `1.2s` or higher.
- **SteamVR left-hand panel doesn't appear?**  
  Ensure SteamVR is already running before launching VR mode (VRC-Darkroom never auto-starts SteamVR), verify **VR Overlay** is enabled in the desktop UI, and try double-tapping **Right A** (or switch the binding in settings).
- **Windows SmartScreen or Defender warns on first launch?**  
  Unsigned open-source `.exe` builds often trigger SmartScreen initially. Verify the ZIP's SHA-256 hash against the [GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) page, or run directly from source via Option 2.

---

## Credits & Showcase Sources

- **Companion Tool**: [**VRCX**](https://github.com/vrcx-team/VRCX) — writes VRChat world, author, and session metadata into PNG `Description` chunks used by VRC-Darkroom frames.
- **Showcase Worlds**:
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [Dissociation](https://vrchat.com/home/world/wrld_9aafec94-6592-450e-b5e8-21e441546835) — cityscape photographed by C1rnoo for the [grading case study](docs/torii-sunset.md)
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
  - [空と海の境界 - Where Sky Meets Sea](https://vrchat.com/home/world/wrld_da637424-23ca-47b9-a5aa-390c93cd1bbd)
  - [Sillent trees](https://vrchat.com/home/world/wrld_3b449bdd-2186-4e04-9dac-3480d8505424)
  - [星屑の記憶](https://vrchat.com/home/world/wrld_5a8d80b4-b8aa-43aa-a30d-12ab16ec3e51)
  - [Respite](https://vrchat.com/home/world/wrld_3af83164-4889-4815-a4b2-1b06abccf18d)
- **Showcase Avatars**:
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## Disclaimer & License

VRC-Darkroom is an independent, unofficial tool and is **not affiliated with VRChat Inc. or the VRCX team**. It only reads saved image files on disk and never injects into, hooks, or modifies the VRChat client.

MIT — see [LICENSE](LICENSE). Bundled fonts are licensed under their respective terms in [`LICENSES/`](LICENSES/).
