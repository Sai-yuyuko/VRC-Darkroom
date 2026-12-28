[English](README.md) | [简体中文](README.zh-CN.md) | **日本語**

# VRC-Darkroom

[![GitHub Release](https://img.shields.io/github/v/release/Sai-yuyuko/VRC-Darkroom?style=flat-square&color=d97757)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%2F11-0078D6?style=flat-square&logo=windows)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#方法-2ソースから起動)

**VRChat** 向けの軽量・**CPU のみで動作する**バックグラウンド現像＆**SteamVR 左手オーバーレイ**ツールです。  
VRChat の写真フォルダを監視し、VRChat と [**VRCX**](https://github.com/vrcx-team/VRCX) の情報書き込みを待ってから CPU 上で適応カラーグレーディングを行い（GPU / VRAM を消費しません）、必要に応じてフォトフレームを付けて別フォルダへ書き出します。

> **[最新 Windows ポータブル版をダウンロード (ZIP)](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest)** — インストール不要・展開して `VRC-Darkroom.exe` を起動するだけ。

![VRC-Darkroom ヒーローイメージ](docs/images/hero-endless-hug.webp)

---

## ビフォー・アフター作例

[開発ノート（英語） · なぜ鳥居を夕焼けと誤判定したのか](docs/torii-sunset.md)

### 4 種類のルック ビフォー・アフター

| **Airy（クリア・標準）** · `Endless hug / 永遠の抱擁` |
| :---: |
| ![ビフォー・アフター - Airy](docs/images/compare-airy.jpg) |

| **Film（フィルム）** · `空と海の境界 - Where Sky Meets Sea` |
| :---: |
| ![ビフォー・アフター - Film](docs/images/compare-film.jpg) |

| **Natural（自然）** · `Sillent trees` |
| :---: |
| ![ビフォー・アフター - Natural](docs/images/compare-natural.jpg) |

| **Dream（ドリーム）** · `星屑の記憶` |
| :---: |
| ![ビフォー・アフター - Dream](docs/images/compare-dream.jpg) |

<details>
<summary>その他の作例：同じ写真での 4 プリセット比較と <code>Orion</code> の Airy 比較</summary>

![同じ写真での 4 プリセット比較](docs/images/presets-grid.jpg)

![ビフォー・アフター - Orion](docs/images/compare-orion.jpg)

</details>

### 3 種類の VRCX フォトフレーム（`ツクヨミ`）

| ![クラシック白フレーム](docs/images/frame-classic-white.jpg) | ![暗室ブラックフレーム](docs/images/frame-darkroom-black.jpg) | ![すりガラスフレーム](docs/images/frame-blurred-glass.jpg) |
| :---: | :---: | :---: |
| **クラシック白 (Classic White)** | **暗室ブラック (Darkroom Black)** | **すりガラス (Blurred Glass)** |

<details>
<summary>すりガラスフレームを拡大表示</summary>

![すりガラス風フレーム](docs/images/tsukuyomi-glass.jpg)

</details>

### 透過 PNG 署名透かし（明暗適応ドロップシャドウ）

| 雪景色での明暗適応シャドウ作例（`Respite`） |
| :---: |
| ![雪景色での透過 PNG 署名透かし](docs/images/watermark-showcase.jpg) |
| *余白を自動トリミングし、四隅の明るさに応じて柔らかい影を付与するため、明るい雪面や空でも白い署名がくっきり読めます。* |

### デスクトップ UI ＆ SteamVR 左手パネル

<p align="center">
  <img src="docs/images/desktop-ui.jpg" width="560" alt="白玉楼グラスモーフィズム UI" />
</p>

<p align="center">
  <img src="docs/images/vr-overlay.jpg" width="760" alt="SteamVR 左手リストパネル" />
</p>

---

## 主な機能

- **VR 中の GPU / VRAM 負荷ゼロ**：現像処理はすべて CPU で行うため、VRChat のフレームレートや VRAM に影響しません。
- **5 種類のプリセット（4 ルック + 調整なし）**：**クリア / Airy**（標準）・**自然 / Natural**・**フィルム / Film**・**ドリーム / Dream** で昼光・夕焼け・逆光・夜景・ネオンを滑らかに自動調整。色調補正をスキップする **なし / Original** を選べば透かしやフレームのみを適用できます（`_Signed` / `_Framed` を自動付与、未設定時はスキップ）。
- **透過 PNG 署名透かし（任意）**：ローカルの透過 PNG 署名をフレーム前の写真本体に合成。4 隅配置・サイズ・不透明度スライダー、明るい雪面向けの自動シャドウ、**SteamVR 左手パネルでの ON/OFF 切り替え**に対応。
- **ハイライト＆色白肌保護**：深い夜空や瞳のハイライト、白髪・色白アバターの階調を白飛びさせずに保ちます。
- **SteamVR 左手リストパネル**：VR 内で**右 A ダブルタップ**（変更可）すると左手首にパネルが出現し、右手レーザーでプリセットやフレームを切り替えられます。デスクトップ利用時に **SteamVR を勝手に起動しません**。
- **3 種類の VRCX フォトフレーム**：**クラシック白**・**暗室ブラック**・**すりガラス**から選択可能。ワールド名・撮影者名・解像度・撮影日時を表示します（`players` リストは出力しません）。
- **フォルダ自動検出＆縦撮り・透過対応**：OneDrive リダイレクト環境を含め VRChat 写真フォルダを自動検出し、`2560×1440` 横撮り・`1440×2560` 縦撮り・RGBA 透過切り抜きに対応します。
- **日・英・中 3 言語デスクトップ UI**：四季テーマ × ダーク/ライト切り替え、タスクトレイ常駐、ヘッドレス `--cli` モードに対応。

<details>
<summary>技術詳細（エンジン・OpenVR 描画・パイプライン仕様）</summary>

- **Adaptive Airy v3.9 CPU エンジン（NumPy + Pillow）**：
  - Film で暗部を明るくする際に、黒やグレーの服が青緑に偏るのを抑えます。暗い場面では、暖色部分の局所的な明暗差から、提灯や窓明かりと滑らかな夕焼けを見分けます。
  - Film では青みのあるシャドウとハイライトへの着色を抑えます。逆光判定の移行幅を広げ、構図を変えたときの明るさの変化を緩やかにしました。
  - 昼光・夕焼け・逆光・夜景・イルミネーション夜景・ネオン・黄昏・ハイキー・低コントラスト・透過切り抜きの連続マルチシーンブレンド。
  - 局所ハイライトゲイン減衰（`0.72–0.96`）およびチャンネル別ソフトニー圧縮（`>0.85`）。
  - 透過画像ではアルファ重み付き解析と空間ブルーム除外により、透過領域の色滲みや黒フリンジを防ぎます。
- **並列書き込み待機プール**：最大 8 枚まで並列でファイル安定を待機（標準 `1.2s`）し、VRCX による PNG `Description` 追記後に現像を実行します。
- **署名透かしエンジン**：`getbbox()` で透過余白を自動トリミングし、`(path, mtime_ns)` でメモリキャッシュ。四隅の Rec.709 輝度から `GaussianBlur` シャドウ強度を自動調整し、ファイル欠損時は警告ログを出して安全にスキップします。
- **OpenVR オーバーレイ**：ダブルバッファ切り替えでクリック時のチラつきをゼロ化し、`vrserver.exe` 監視により SteamVR の自動起動を防止します。
- **パス検出＆構成**：`%LocalAppData%Low\VRChat\VRChat\config.json` の `picture_output_folder` を参照し、`SHGetKnownFolderPath(FOLDERID_Pictures)` へフォールバック。Edge WebView2（`pywebview`）＋ `pystray` ＋多重起動防止を搭載。

</details>

---

## プライバシーと元画像保護

- **元画像は一切変更しません**：元の VRChat スクリーンショットは読み取り専用で扱い、加工済み画像は別フォルダへ書き出します。
- **フレームに同室プレイヤーを載せません**：フレームには `world.name` と `author.displayName` のみを使用し、`players` リストは絶対に出力しません。
- **3 段階のメタデータモード**：

| モード | ワールド名・撮影者 | プレイヤー一覧 (`players`) | ICC / DPI | 元タイムスタンプ | フォトフレーム |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **写真共有 (Share)** | 保持 | 削除 | 保持 | 保持 | 任意 |
| **プライバシー (Private)** | 削除 | 削除 | 削除 | 削除 | 無効 |
| **アーカイブ (Archive)** | 保持 | 保持 | 保持 | 保持 | 任意 |

---

## クイックスタート

### 事前確認・動作環境

- **対応 OS**：Windows 10 / 11（64-bit）。Windows 11 および最新の Windows 10 には **Microsoft Edge WebView2 ランタイム** が標準搭載されています（未導入の場合は [Microsoft Edge WebView2](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) から導入してください）。
- **VRCX は必須？**：**任意**です。VRCX なしでも自動カラーグレーディングと書き出しは動作します。フォトフレームにワールド名・撮影者名を入れたい場合のみ [**VRCX**](https://github.com/vrcx-team/VRCX) を併用してください。
- **出力先と安全性**：元写真は上書きされず、別の出力フォルダへ保存されます（UI から変更可能）。
- **SmartScreen / ウイルス対策ソフトについて**：署名なしのポータブル `.exe` のため、初回起動時に Windows SmartScreen が表示される場合があります（**詳細情報 → 実行**）。[GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) 記載の SHA-256 ハッシュ値と照合できます：
  ```powershell
  Get-FileHash .\VRC-Darkroom-*-win64.zip -Algorithm SHA256
  ```

### 方法 1：ポータブル版（推奨）

1. [**GitHub Releases（最新版）**](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) から `VRC-Darkroom-*-win64.zip` をダウンロードします。
2. 任意のフォルダに展開して `VRC-Darkroom.exe` を起動します。
3. 自動検出された VRChat 写真フォルダと出力先を確認し、プリセットを選んで **監視を開始** をクリックします。

### 方法 2：ソースから起動

**Python 3.10 – 3.12** が必要です（Python 3.12 で動作確認済み）：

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

## よくある質問・トラブルシューティング (FAQ)

- **写真が自動で現像されません**  
  UI で **監視を開始** がオンになっているか、監視フォルダが正しい VRChat 写真フォルダ（`YYYY-MM` サブフォルダ含む）を指しているか確認してください。`2560×1440` / `1440×2560` 以外の解像度で撮影する場合は、UI の解像度フィルタを変更または解除してください。
- **フォトフレームにワールド名が出ません**  
  VRChat 単体では PNG にワールド名が保存されないため、[**VRCX**](https://github.com/vrcx-team/VRCX) の写真メタデータ記録を有効にして起動しておく必要があります。書き込みが間に合わない場合は安定待機時間を `1.2s` 以上に設定してください。
- **SteamVR で左手パネルが開きません**  
  VR モードを使う前に SteamVR を起動しておき（本ツールから自動起動はしません）、デスクトップ UI で **VR オーバーレイ** が有効になっていることを確認した上で、**右 A ダブルタップ**（または変更したバインド）をお試しください。
- **初回起動時に SmartScreen やセキュリティ警告が出ます**  
  署名なしのオープンソース `.exe` では一般的に表示されます。[GitHub Releases](https://github.com/Sai-yuyuko/VRC-Darkroom/releases/latest) の SHA-256 ハッシュ値を確認するか、「方法 2：ソースから起動」をご利用ください。

---

## クレジット＆作例情報

- **連携ツール**：[**VRCX**](https://github.com/vrcx-team/VRCX) — PNG の `Description` チャンクにワールド名や撮影者情報を書き込み、VRC-Darkroom フォトフレームのメタデータ元となります。
- **作例ワールド**：
  - [Endless hug / 永遠の抱擁](https://vrchat.com/home/world/wrld_226f5714-74cb-4569-a302-6069a80cf678)
  - [Orion](https://vrchat.com/home/world/wrld_ff559130-dcd3-46cc-9758-b4fdedf1d2c9)
  - [Dissociation](https://vrchat.com/home/world/wrld_9aafec94-6592-450e-b5e8-21e441546835) — 開発ノートの夜景写真は C1rnoo が撮影
  - [【公式】仮想空間＜ツクヨミ＞【超かぐや姫！】](https://vrchat.com/home/world/wrld_2dfd7562-8127-4091-856b-f34a2947b22b)
  - [夕焼けの帰り道ーOn my way home in the Sunset](https://vrchat.com/home/world/wrld_854020c3-426a-4e55-b36a-65ecbbf5d491)
  - [空と海の境界 - Where Sky Meets Sea](https://vrchat.com/home/world/wrld_da637424-23ca-47b9-a5aa-390c93cd1bbd)
  - [Sillent trees](https://vrchat.com/home/world/wrld_3b449bdd-2186-4e04-9dac-3480d8505424)
  - [星屑の記憶](https://vrchat.com/home/world/wrld_5a8d80b4-b8aa-43aa-a30d-12ab16ec3e51)
  - [Respite](https://vrchat.com/home/world/wrld_3af83164-4889-4815-a4b2-1b06abccf18d)
- **使用アバター**：
  - [Eku (エク)](https://booth.pm/ja/items/7328764) — sep-neko-ya
  - [Salt (ソルト)](https://booth.pm/ja/items/8962830) — あまとうさぎ (komado)
  - [Plum (プラム)](https://booth.pm/ja/items/7770415) — あまとうさぎ (komado)
  - [Manuka (マヌカ)](https://booth.pm/ja/items/5058077) — STUDIO JINGO

---

## 免責事項・ライセンス

VRC-Darkroom は個人開発の非公式ツールであり、**VRChat Inc. および VRCX 公式チームとは一切関係ありません**。ローカルに保存された画像ファイルのみを読み取り、VRChat クライアントへのインジェクトや改変は一切行いません。

MIT — 詳細は [LICENSE](LICENSE) をご覧ください。同梱フォントのライセンスは [`LICENSES/`](LICENSES/) に記載されています。
