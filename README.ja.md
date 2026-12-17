[English](README.md) | [简体中文](README.zh-CN.md) | **日本語**

# VRC-Darkroom

**VRChat** 向けの軽量・**CPU のみで動作する**バックグラウンド現像＆**SteamVR 左手オーバーレイ**ツールです。  
VRChat の写真フォルダ（`YYYY-MM` 月別サブフォルダを含む）を自動監視し、VRChat と [**VRCX**](https://github.com/vrcx-team/VRCX) のメタデータ書き込み完了を待ってから CPU 上で適応カラーグレーディングを実行し（GPU / VRAM を消費しません）、必要に応じて VRCX フォトフレームを付けて別フォルダへ書き出します。

![VRC-Darkroom ヒーローイメージ](docs/images/hero-endless-hug.webp)

---

## ビフォー・アフター作例

### 原版 vs Adaptive Airy v3.7

| 黄昏とランタンのポートレート（`Endless hug / 永遠の抱擁`） |
| :---: |
| ![ビフォー・アフター - Endless hug](docs/images/compare-endless-hug.jpg) |

| 星空とシルエット（`Orion`） |
| :---: |
| ![ビフォー・アフター - Orion](docs/images/compare-orion.jpg) |

### 4 種類のカラープリセット＆VRCX フォトフレーム

| 4 つのルック（`Natural` · `Airy` · `Film` · `Dream`） | すりガラス風 VRCX フレーム（`ツクヨミ`） |
| :---: | :---: |
| ![4 つのプリセット比較](docs/images/presets-grid.jpg) | ![すりガラス風フレーム](docs/images/tsukuyomi-glass.jpg) |

### デスクトップ UI ＆ SteamVR 左手パネル

| 白玉楼グラスモーフィズム UI | SteamVR 左手リストパネル |
| :---: | :---: |
| ![デスクトップ UI](docs/images/desktop-ui.jpg) | ![SteamVR 左手オーバーレイ](docs/images/vr-overlay.jpg) |

---

## 主な機能

- **Adaptive Airy v3.7 CPU エンジン**（NumPy + Pillow のみ、VR 中の GPU / VRAM 負荷ゼロ）：
  - **連続シーンブレンド**：昼光・夕焼け・逆光・夜景・イルミネーション夜景・ネオン・黄昏・ハイキー・低コントラスト・透過切り抜きを滑らかにブレンドし、連写時の色味ジャンプを防ぎます。
  - **4 種類のプリセット**：**クリア / Airy**（`adaptive_airy`・標準）、**自然 / Natural**（`natural`・v3.3 ベース）、**フィルム / Film**（`film`）、**ドリーム / Dream**（`dream`）。
  - **ハイライト＆肌色保護**：自動ハイライト保護と局所ゲイン減衰（`0.72–0.96`）・チャンネル別ソフトニー圧縮（`>0.85`）により、深い夜空・瞳・色白スキンの階調を守ります。
  - **RGBA 透過切り抜き対応**：アルファ重み付き解析により透過領域の RGB 干渉を防ぎ、フリンジ防止のためブルームをスキップします。
- **SteamVR 左手フローティングパネル**：
  - VR 内でショートカット（標準：**右 A ダブルタップ**／右 B・左 X/Y・右グリップ + A に変更可能）から表示・非表示を切り替えられます。
  - 左手首のタブレットのように追従し、右手レーザーポインター、ダブルバッファによるチラつきゼロ描画、ハプティクスフィードバックに対応。
  - **SteamVR を勝手に起動しません**：Win32 プロセス監視（`vrserver.exe`）により、デスクトップ単体利用時に SteamVR が自動起動するのを防ぎます。
- **VRCX 連携＆プライバシー保護**：
  - **自動フォルダ検出**：`%LocalAppData%Low\VRChat\VRChat\config.json` の `picture_output_folder` を自動取得し、OneDrive リダイレクト環境でも `SHGetKnownFolderPath(FOLDERID_Pictures)` で正確に検出します。
  - **並列書き込み待機**：最大 8 枚まで並列でファイル安定を待機（標準 `1.2s`）し、VRCX のメタデータ追記後に現像を開始します。
  - **3 種類の VRCX フォトフレーム**：**クラシック白**・**暗室ブラック**・**すりガラス**（ワールド名と撮影者名のみを表示し、`players` リストは出力しません）。
  - **3 段階のメタデータモード**：**写真共有**（ワールド/撮影者/時刻と ICC/DPI を保持し `players` を削除）、**プライバシー**（全メタデータ・タイムスタンプ・フレームを削除）、**アーカイブ**（VRCX データを完全保持）。
  - **縦撮り対応**：`2560×1440` と縦向き `1440×2560` の両方に対応。
- **デスクトップ UI ＆ CLI**：
  - Edge WebView2（`pywebview`）による四季（春・夏・秋・冬）× ダーク/ライトテーマ、**EN / 中文 / 日本語** 切り替え、タスクトレイ常駐（`pystray`）、多重起動防止、ヘッドレス `--cli` モードを搭載。

---

## クイックスタート

### 方法 1：ポータブル版（推奨）

1. [**GitHub Releases**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) から `VRC-Darkroom-v1.0.0-win64.zip` をダウンロードします。
2. 任意のフォルダに展開して `VRC-Darkroom.exe` を起動します。
3. 自動検出された VRChat 写真フォルダと出力先を確認し、プリセットを選んで **監視を開始** をクリックします。

### 方法 2：ソースから起動

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### ヘッドレス CLI 実行例

```bash
python app.py --cli --style adaptive_airy --frame classic_white --metadata share --format BOTH
```

### ポータブル実行ファイルのビルド（`--onedir`）

```bash
pip install pyinstaller
python build.py
```

`dist/VRC-Darkroom/` にポータブル版が出力されます。

---

## クレジット＆作例情報

- **連携ツール**：[**VRCX**](https://github.com/vrcx-team/VRCX) — PNG の `Description` チャンクにワールド名や撮影者情報を書き込み、VRC-Darkroom フォトフレームのメタデータ元となります。
- **作例ワールド**：
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
- **使用アバター**：
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## ライセンス

MIT — 詳細は [LICENSE](LICENSE) をご覧ください。同梱フォントのライセンスは [`LICENSES/`](LICENSES/) に記載されています。
