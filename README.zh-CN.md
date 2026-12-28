[English](README.md) | **简体中文** | [日本語](README.ja.md)

# VRC-Darkroom

[![GitHub Release](https://img.shields.io/github/v/release/Sai-yuyuko/VRC-Darkroom?style=flat-square&color=d97757)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%2F11-0078D6?style=flat-square&logo=windows)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#方式二从源码运行)

一款轻量级、**纯 CPU 运行**的 **VRChat** 后台摄影暗房与 **SteamVR 左手悬浮控制面板**。  
它会自动监听你的 VRChat 照片目录，等待 VRChat 与 [**VRCX**](https://github.com/vrcx-team/VRCX) 写完照片信息后，在纯 CPU 上完成自适应调色（不占用游戏 GPU/显存），按需生成摄影信息边框，并将成片安全导出到独立目录。

> **[下载最新 Windows 便携版 (ZIP)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)** — 无需安装，解压即可运行 `VRC-Darkroom.exe`。

![VRC-Darkroom 效果展示](docs/images/hero-endless-hug.webp)

---

## 实拍效果对比

[英文开发手记 · 为什么我的程序把鸟居认成了夕阳？](docs/torii-sunset.md)

### 四种风格前后对比

| **Airy（通透，默认）** · `Endless hug / 永遠の抱擁` |
| :---: |
| ![原片与 Airy 对比](docs/images/compare-airy.jpg) |

| **Film（胶片）** · `空と海の境界 - Where Sky Meets Sea` |
| :---: |
| ![原片与 Film 对比](docs/images/compare-film.jpg) |

| **Natural（自然）** · `Sillent trees` |
| :---: |
| ![原片与 Natural 对比](docs/images/compare-natural.jpg) |

| **Dream（梦幻）** · `星屑の記憶` |
| :---: |
| ![原片与 Dream 对比](docs/images/compare-dream.jpg) |

<details>
<summary>更多样片：同一张照片的四套预设对比，以及 <code>Orion</code> 的 Airy 对比</summary>

![同一张照片的四套调色预设对比](docs/images/presets-grid.jpg)

![原片与 Airy 对比 - Orion](docs/images/compare-orion.jpg)

</details>

### 三种 VRCX 摄影边框（`ツクヨミ`）

| ![极简纯白边框](docs/images/frame-classic-white.jpg) | ![暗房深黑边框](docs/images/frame-darkroom-black.jpg) | ![毛玻璃悬浮边框](docs/images/frame-blurred-glass.jpg) |
| :---: | :---: | :---: |
| **极简纯白 (Classic White)** | **暗房深黑 (Darkroom Black)** | **毛玻璃悬浮 (Blurred Glass)** |

<details>
<summary>展开查看毛玻璃边框大图</summary>

![毛玻璃悬浮边框效果](docs/images/tsukuyomi-glass.jpg)

</details>

### 透明 PNG 签名水印（亮暗自适应投影）

| 亮雪地自适应深色投影效果（`Respite`） |
| :---: |
| ![雪地签名水印效果](docs/images/watermark-showcase.jpg) |
| *自动裁去透明边距，并根据目标角落亮度叠加柔和投影，白色签名在雪地与亮天空中依然清晰可读。* |

### 桌面端界面与 SteamVR 左手悬浮窗

<p align="center">
  <img src="docs/images/desktop-ui.jpg" width="560" alt="白玉楼毛玻璃桌面端界面" />
</p>

<p align="center">
  <img src="docs/images/vr-overlay.jpg" width="760" alt="SteamVR 左手腕部控制面板" />
</p>

---

## 核心特性

- **VR 中零 GPU / 显存开销**：调色全程在 CPU 上完成，拍照和连拍时不会拖慢 VRChat 帧率或抢占显存。
- **五套预设（四套调色 + 无调色原图模式）**：提供 **Airy（通透，默认）**、**Natural（自然）**、**Film（胶片）** 与 **Dream（梦幻）**，能自动适配日间、夕阳、逆光、夜景、霓虹等场景并平滑过渡；也可选择 **无 / Original** 跳过调色，仅加水印或相框（自动追加 `_Signed` / `_Framed` 后缀，未启用任何处理项时自动跳过）。
- **可选透明 PNG 签名水印**：支持自定义本地透明 PNG 签名，在添加相框前叠印于照片本体，提供四角定位、大小与不透明度调节、亮背景自适应柔光投影，以及 **SteamVR 左手面板一键开关**。
- **高光与浅肤色保护**：在提亮暗部与人物的同时护住深蓝夜空、瞳孔反光、白发和冷白皮细节，不易过曝泛白。
- **SteamVR 左手腕部悬浮面板**：VR 内默认**双击右手 A 键**（可改绑）即可在左手腕呼出面板，用右手射线直接切换调色风格、相框和监听状态；桌面独立运行时**绝不误唤起 SteamVR**。
- **三种 VRCX 摄影边框**：支持**极简纯白**、**暗房深黑**、**毛玻璃悬浮**，自动展示世界名、摄影师、分辨率与拍摄时间（绝不显示玩家列表）。
- **自动探测目录与竖拍/透明图支持**：自动定位 VRChat 照片目录（兼容 OneDrive 图片目录重定向），同时支持 `2560×1440` 横拍、`1440×2560` 竖拍以及 RGBA 透明抠图。
- **中 / 英 / 日三语桌面界面**：支持四季配色 × 亮暗双主题无缝切换、系统托盘驻留，以及无头 `--cli` 命令行批量处理。

<details>
<summary>展开技术细节（调色引擎、OpenVR 渲染与文件流水线）</summary>

- **Adaptive Airy v3.9 引擎（NumPy + Pillow）**：
  - Film 提亮暗部时减少黑灰色衣物的青色偏移。暗场景下，引擎根据暖色区域的局部明暗变化区分灯笼、亮窗和渐变的晚霞。
  - Film 减弱对偏冷暗部和高光的染色。逆光场景的混合范围更宽，构图变化时提亮幅度过渡更平缓。
  - 连续多场景加权混合：覆盖日间、夕阳、逆光、普通夜景、灯光夜景、霓虹、黄昏、高调、低对比与透明立绘。
  - 局部高光增益衰减（`0.72–0.96`）与单通道软膝压缩（`>0.85`），防止高饱和红/蓝灯光或脸颊单通道溢出。
  - 透明抠图采用 Alpha 加权统计并跳过空间柔光，消除透明区域隐藏颜色污染和边缘黑边。
- **并发写入等待池**：最多 8 张照片并行等待写入稳定（默认 `1.2s`），确保抢在 VRCX 写完 PNG `Description` 元数据之后再开始处理。
- **签名水印引擎**：使用 `getbbox()` 自动裁切透明边距，按 `(path, mtime_ns)` 做内存缓存，基于角落 Rec.709 平均亮度自适应计算 `GaussianBlur` 投影强度，文件缺失或损坏时自动跳过并记录日志。
- **OpenVR 悬浮面板**：采用双缓冲交替贴图消除点击闪烁，并通过 Win32 进程检测 `vrserver.exe` 防止误启动 SteamVR。
- **路径与架构**：读取 `%LocalAppData%Low\VRChat\VRChat\config.json` 中的 `picture_output_folder`，并回退到 `SHGetKnownFolderPath(FOLDERID_Pictures)`；桌面端基于 Edge WebView2（`pywebview`）+ `pystray` 托盘 + 单实例防多开。

</details>

---

## 隐私与原图保护

- **绝不改动原图**：VRC-Darkroom 仅以只读方式读取你的 VRChat 原始截图，所有成片都会导出到独立的输出目录。
- **相框绝不泄露同房玩家**：相框只会读取 `world.name` 与 `author.displayName`，永远不会渲染 `players` 玩家列表。
- **三档导出元数据模式**：

| 模式 | 世界与拍摄者 | 玩家列表 (`players`) | ICC 色彩与 DPI | 原图时间戳 | 摄影边框 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **摄影分享 (Share)** | 保留 | 移除 | 保留 | 保留 | 可选 |
| **隐私分享 (Private)** | 移除 | 移除 | 移除 | 移除 | 禁用 |
| **原始存档 (Archive)** | 保留 | 保留 | 保留 | 保留 | 可选 |

---

## 快速开始

### 运行前说明

- **系统要求**：Windows 10 / 11（64 位）。Windows 11 与新版 Windows 10 已内置 **Microsoft Edge WebView2 运行库**；若提示缺少组件，可在 [Microsoft Edge WebView2 官网](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) 安装。
- **VRCX 是否必须？**：**可选**。不装 VRCX 也能正常进行自动调色与导出；仅当需要相框自动显示世界名和摄影师时，才需同时运行 [**VRCX**](https://github.com/vrcx-team/VRCX) 写入元数据。
- **输出位置与安全**：原图不会被修改或覆盖，处理结果会保存在独立输出文件夹中（可在界面中自由修改）。
- **SmartScreen / 杀软提示**：由于便携版 `.exe` 未购买商业签名，首次打开可能触发 Windows SmartScreen 拦截（点击 **更多信息 → 仍要运行**）。你可以用下面命令核对 ZIP 的 SHA-256，与 [GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) 页面公布的校验值比对：
  ```powershell
  Get-FileHash .\VRC-Darkroom-*-win64.zip -Algorithm SHA256
  ```

### 方式一：下载便携版（推荐）

1. 前往 [**GitHub Releases（最新版）**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) 下载 `VRC-Darkroom-*-win64.zip`。
2. 解压后直接运行目录中的 `VRC-Darkroom.exe`。
3. 确认自动探测到的 VRChat 照片目录与输出目录，选择预设与边框后点击 **开始监听** 即可。

### 方式二：从源码运行

需要 **Python 3.10 – 3.12**（已在 Python 3.12 上测试通过）：

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### 命令行无头模式（CLI）

```bash
python app.py --cli --style adaptive_airy --frame classic_white --metadata share --format BOTH
```

### 本地打包便携版（`--onedir`）

```bash
pip install pyinstaller
python build.py
```

打包结果将输出至 `dist/VRC-Darkroom/`。

---

## 常见问题与排查 (FAQ)

- **拍照后没有自动处理？**  
  请确认界面已点击 **开始监听**，且监听目录指向正确的 VRChat 照片目录（含 `YYYY-MM` 子目录）。如果你拍摄的不是 `2560×1440` 或 `1440×2560`，请在界面中调整或取消分辨率过滤。
- **边框里没有显示世界名？**  
  VRChat 本身不会把世界名写入 PNG，需要同时开启 [**VRCX**](https://github.com/vrcx-team/VRCX) 的照片元数据记录功能。如果 VRCX 写入较慢，请确保写入稳定等待时间不低于 `1.2s`。
- **VR 里双击 A 键没有弹出悬浮窗？**  
  请先启动 SteamVR 再使用 VR 模式（本工具不会自动拉起 SteamVR），确认桌面端已开启 **VR 悬浮面板**，再尝试双击 **右手 A 键**（或更换快捷键绑定）。
- **首次运行遇到 Windows SmartScreen 或杀软警告？**  
  无签名开源桌面程序在 Windows 上较常见。请通过 [GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) 核对 SHA-256 校验值，或直接使用「方式二：从源码运行」。

---

## 致谢与样片来源

- **相关工具**：[**VRCX**](https://github.com/vrcx-team/VRCX) —— 负责向 VRChat 照片 PNG 的 `Description` 中写入世界、摄影师与拍摄信息，为 VRC-Darkroom 相框提供元数据来源。
- **样片世界**：
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [Dissociation](https://vrchat.com/home/world/wrld_9aafec94-6592-450e-b5e8-21e441546835) — 开发手记中的城市夜景由 C1rnoo 拍摄
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
  - [空と海の境界 - Where Sky Meets Sea](https://vrchat.com/home/world/wrld_da637424-23ca-47b9-a5aa-390c93cd1bbd)
  - [Sillent trees](https://vrchat.com/home/world/wrld_3b449bdd-2186-4e04-9dac-3480d8505424)
  - [星屑の記憶](https://vrchat.com/home/world/wrld_5a8d80b4-b8aa-43aa-a30d-12ab16ec3e51)
  - [Respite](https://vrchat.com/home/world/wrld_3af83164-4889-4815-a4b2-1b06abccf18d)
- **出镜模型**：
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## 免责声明与开源协议

本项目为独立开发的非官方工具，**与 VRChat Inc. 及 VRCX 官方团队无任何隶属或合作关系**。软件仅在本地读取已保存的截图文件，绝不注入、Hook 或修改 VRChat 游戏进程。

MIT — 详见 [LICENSE](LICENSE)。内置字体遵循 [`LICENSES/`](LICENSES/) 中各自的授权协议。
