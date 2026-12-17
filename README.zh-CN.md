[English](README.md) | **简体中文** | [日本語](README.ja.md)

# VRC-Darkroom

一款轻量级、**纯 CPU 运行**的 **VRChat** 后台摄影暗房与 **SteamVR 左手悬浮控制面板**。  
它会自动监听你的 VRChat 照片目录（含 `YYYY-MM` 按月子目录），等待 VRChat 与 [**VRCX**](https://github.com/vrcx-team/VRCX) 写完元数据后，在纯 CPU 上完成自适应调色（不占用游戏 GPU/显存），按需生成 VRCX 摄影信息边框，并安全导出到独立输出目录。

![VRC-Darkroom 效果展示](docs/images/hero-endless-hug.webp)

---

## 实拍效果对比

### 原片 vs Adaptive Airy v3.7

| 暮色天灯人像（`Endless hug / 永遠の抱擁`） |
| :---: |
| ![原片与 Airy v3.7 对比 - Endless hug](docs/images/compare-endless-hug.jpg) |

| 星海逆光剪影（`Orion`） |
| :---: |
| ![原片与 Airy v3.7 对比 - Orion](docs/images/compare-orion.jpg) |

### 四套调色预设与 VRCX 摄影边框

| 四种风格（`Natural` · `Airy` · `Film` · `Dream`） | 毛玻璃悬浮边框（`ツクヨミ`） |
| :---: | :---: |
| ![四套调色预设对比](docs/images/presets-grid.jpg) | ![毛玻璃悬浮边框效果](docs/images/tsukuyomi-glass.jpg) |

### 桌面端界面与 SteamVR 左手悬浮窗

| 白玉楼毛玻璃桌面端界面 | SteamVR 左手腕部控制面板 |
| :---: | :---: |
| ![桌面端界面](docs/images/desktop-ui.jpg) | ![SteamVR 左手面板](docs/images/vr-overlay.jpg) |

---

## 核心特性

- **Adaptive Airy v3.7 纯 CPU 调色引擎**（NumPy + Pillow，VR 中零 GPU/显存开销）：
  - **多场景连续平滑混合**：自动识别并平滑过渡日间、夕阳、逆光、夜景、灯光夜景、霓虹、黄昏、高调、低对比与透明立绘场景，连拍不会出现调色突变。
  - **四套预设风格**：**Airy（通透，默认）**、**Natural（自然，保留 v3.3 风格）**、**Film（胶片）** 与 **Dream（梦幻）**。
  - **自动强光与局部高光保护**：针对高明度/白发/亮部自动抑制过度柔光，并通过 `0.72–0.96` 局部增益衰减与 `>0.85` 单通道软膝压缩，保住深蓝夜空、瞳孔与肤色层次。
  - **RGBA 透明抠图支持**：采用 Alpha 加权统计并隔离空间柔光，避免透明区域隐藏颜色污染主体或产生黑边。
- **SteamVR 左手悬浮控制面板**：
  - VR 内支持快捷键呼出/隐藏（默认**双击右手 A 键**，可改绑右手 B、左手 X/Y、右手握持 + A）。
  - 贴合左手手腕呈现，搭配右手激光射线指针、双缓冲零闪烁渲染与震动反馈，可在 VR 里直接切换调色风格、相框和监听状态。
  - **绝不误唤起 SteamVR**：通过 Win32 进程检测 `vrserver.exe`，桌面端独立使用时完全不会自动拉起 SteamVR。
- **VRCX 深度适配与隐私保护**：
  - **真实路径自动探测**：自动读取 `%LocalAppData%Low\VRChat\VRChat\config.json` 中的 `picture_output_folder`，并回退到 `SHGetKnownFolderPath(FOLDERID_Pictures)`（完美兼容 OneDrive 图片目录劫持）。
  - **并发等待队列**：最多 8 张照片并行等待写入稳定（默认 `1.2s`），确保抢在 VRCX 写完世界/作者信息之后再读取。
  - **三种 VRCX 摄影边框**：**极简纯白**、**暗房深黑**、**毛玻璃悬浮**，自动提取世界名与拍摄者（绝不显示玩家列表 `players`）。
  - **三档导出隐私模式**：**摄影分享**（保留世界/作者/时间与 ICC/DPI，剔除玩家列表）、**隐私分享**（移除全部元数据、时间戳与边框）、**原始存档**（完整保留 VRCX 数据）。
  - **竖拍自动适配**：同时匹配 `2560×1440` 横拍与旋转 `1440×2560` 竖拍。
- **桌面端界面与命令行**：
  - Edge WebView2（`pywebview`）毛玻璃界面，支持四季（春/夏/秋/冬）× 亮暗双主题无缝切换、**中 / EN / 日** 三语切换、系统托盘驻留、单实例防多开与无头 `--cli` 模式。

---

## 快速开始

### 方式一：下载便携版（推荐）

1. 前往 [**GitHub Releases**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) 下载 `VRC-Darkroom-v1.0.0-win64.zip`。
2. 解压后直接运行目录中的 `VRC-Darkroom.exe`。
3. 确认自动探测到的 VRChat 照片目录与输出目录，选择预设与边框后点击 **开始监听** 即可。

### 方式二：从源码运行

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

## 致谢与样片来源

- **相关工具**：[**VRCX**](https://github.com/vrcx-team/VRCX) —— 负责向 VRChat 照片 PNG 的 `Description` 中写入世界、摄影师与拍摄信息，为 VRC-Darkroom 相框提供元数据来源。
- **样片世界**：
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
- **出镜模型**：
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## 开源协议

MIT — 详见 [LICENSE](LICENSE)。内置字体遵循 [`LICENSES/`](LICENSES/) 中各自的授权协议。
