3-axis-camera-head
===

[![TouchDesigner](https://img.shields.io/badge/TouchDesigner-2025.33230-orange)](https://derivative.ca/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

[English](README.md)

ZED Mini ステレオカメラを3軸（ヨー・ピッチ・ロール）で動かす、3Dプリント製のヘッドです。Meta Quest をかぶった人の頭の動きに合わせて、カメラの向きを変えられます。

![組み立てたヘッド](images/head_overview.png)

P1〜P6 は、[`3d-model`](3d-model/README.ja.md) にある印刷する部品です。色は部品を見分けるためのものです。ネジ、ケーブル、基板、三脚は描いていません。

# Table Of Contents

<details>
<summary>Details</summary>

- [Environment](#environment)
- [Installation](#installation)
  - [1. サーボを設定する](#1-サーボを設定する)
  - [2. 印刷して組み立てる](#2-印刷して組み立てる)
  - [3. 中央の位置を決める](#3-中央の位置を決める)
  - [4. 動く向きを確かめる](#4-動く向きを確かめる)
- [Usage](#usage)
  - [最初に行うこと](#最初に行うこと)
  - [スライダーで動かす](#スライダーで動かす)
  - [ヘッドセットで動かす](#ヘッドセットで動かす)
  - [Python や Unity から動かす](#python-や-unity-から動かす)
- [Description](#description)
  - [フォルダの内容](#フォルダの内容)
  - [サンプルの設定](#サンプルの設定)
  - [安全のために](#安全のために)
- [References](#references)
- [Versions](#versions)
- [Author](#author)
- [License](#license)

</details>

# Environment

- [`3d-model`](3d-model/README.ja.md) に書いた、印刷部品、カメラ、サーボ、アダプター基板、ネジ、三脚
- アダプター基板用の 12 V 直流電源（動作確認では 12 V 10 A の電源を使用）
- アダプター基板と PC をつなぐ USB-C ケーブル
- カメラ用の USB-C ケーブル
- Windows PC
- サンプルを使う場合：TouchDesigner (2025.33230)、ZED SDK、Meta Quest、Meta Quest Link
- 自分のプログラムから使う場合：Python 3.11 以降、または Unity

# Installation

## 1. サーボを設定する

組み立ての前に行います。新しいサーボはどれも同じ ID なので、**必ず1台ずつ**つなぎます。

1. アダプター基板のジャンパーを **B**（USB）にします。
2. サーボを1台だけアダプター基板につなぎます。次に、USB と電源をつなぎます。
3. Bus Servo Tool を起動します。`BusServoTool.zip` は [Releases](../../releases) からダウンロードできます。
4. 通信速度 1000000 で接続し、Scan を押して、見つかったサーボを選びます。
5. ID と通信速度を、下の表の値に変えます。
6. 電源を切り、次のサーボで同じことをくり返します。

| 軸 | ID | 通信速度 |
|---|---|---|
| ヨー | 1 | 115200 |
| ピッチ | 2 | 115200 |
| ロール | 3 | 115200 |

## 2. 印刷して組み立てる

[`3d-model`](3d-model/README.ja.md) を見てください。

## 3. 中央の位置を決める

1. 3台のサーボをつないで電源を入れ、Bus Servo Tool で通信速度 115200 を選んで Scan を押します。ID 1・2・3 が見つかれば正常です。
2. トルクがオフの状態で、カメラが水平に正面を向くように、ヘッドを手で支えます。
3. サーボごとに **Set present position as center** を押します。

## 4. 動く向きを確かめる

サーボごとに、**Test move** で少しだけ動かします。**Move +** を押したとき、カメラが次の向きに動けば正常です。

| 軸 | **Move +** で動く向き |
|---|---|
| ヨー | カメラ自身の右 |
| ピッチ | 上 |
| ロール | カメラの正面から見て時計回り |

同じシリアルポートを使うほかのプログラムを起動する前に、Bus Servo Tool を閉じてください。

# Usage

`td/zed_quest_sample.toe` は、カメラの映像をヘッドセットに表示し、ヘッドセットの向きに合わせてヘッドを動かします。

## 最初に行うこと

1. 使っている TouchDesigner が対応する版の ZED SDK を入れます。
2. Meta Quest Link でヘッドセットを PC につなぎます。
3. サンプルを開き、次のパラメーターを設定します。

| オペレーター | パラメーター | 値 |
|---|---|---|
| `/project1/zed_quest_viewer/zed1` | Camera | 自分の ZED Mini |
| `/project1/head_servo/serial_bus` | Port | アダプター基板の COM ポート |

サーボとつながると、`/project1/head_servo/servo_state` に各サーボの位置が表示されます。中央では約 2048 です。

## スライダーで動かす

**Head servo controller** のパネル（`/project1/head_servo`）で操作します。最初はスライダーで試します。

1. **Input source** を **Slider** にし、**Reset** を押します。
2. **Enable servo** を **On** にし、スライダーを少しだけ動かします。
3. **Enable servo** を **Off** にします。

## ヘッドセットで動かす

1. **Enable servo** が **Off** の状態で、**Home (Enable off)** を押します。ヘッドがゆっくり中央へ動き、その後トルクがオフになります。
2. **Input source** を **HMD** にします。
3. ヘッドセットをかぶって正面を向き、**Recenter** を押します。正面として決まるのは、ヨーの向きだけです。
4. 正面を向いたまま、**Enable servo** を **On** にします。

**Input source** は、**Enable servo** が **Off** のときだけ切り替えてください。On にすると、ヘッドはすぐに目標の向きへ動きます。

## Python や Unity から動かす

TouchDesigner を使わずに、自分のプログラムからヘッドを動かせます。使い方は、それぞれの説明書を見てください。

| 使うもの | 説明書 | 内容 |
|---|---|---|
| Python | [`api/python`](api/python/README.ja.md) | 角度を読み、ヘッドを動かすパッケージ |
| Unity | [`api/unity`](api/unity/README.ja.md) | オブジェクトやヘッドセットの回転を追いかけるスクリプト |

# Description

## フォルダの内容

| フォルダ | 内容 |
|---|---|
| [`3d-model`](3d-model/README.ja.md) | STL ファイル、ネジの一覧、組み立て方 |
| [`bus-servo-tool`](bus-servo-tool/README.md) | サーボを設定する Windows 用のプログラム |
| `td` | TouchDesigner のサンプル |
| [`api/python`](api/python/README.ja.md) | Python 用のパッケージ |
| [`api/unity`](api/unity/README.ja.md) | Unity 用のスクリプト |

## サンプルの設定

| オペレーター | 設定するもの | 初期値 |
|---|---|---|
| `/project1/head_servo/range_min`・`range_max` | 各軸の動く範囲 | -30〜30 度 |
| `/project1/head_servo/servo_settings` | `torque_limit`（トルクの上限） | 300（30 %） |
| | `acceleration`（加速度） | 254 |
| | `speed`（追従の速さ） | 3000 step/s（約 260 度/s） |
| | `home_speed`（Home ボタンの速さ） | 500 step/s（約 44 度/s） |
| `/project1/head_servo/servo_config` | サーボの ID | 1・2・3 |
| `/project1/head_servo/hmd_input/direction` | 各軸の向き（1 か -1） | ヨー -1、ピッチ 1、ロール 1 |

`servo_settings` の変更は、次に Enable servo を On にしたときに反映されます。

## 安全のために

- 電源が入っている間は、手・髪・ケーブルをヘッドに近づけないでください。
- トルクをオフにすると、カメラが自分の重さで傾くことがあります。手で支えてください。
- ヘッドセットで動かすときは、ヘッドセットのプレイ空間の正面から 90 度を超えて横を向かないでください。ピッチとロールの値が急に変わり、ヘッドが突然動くことがあります。
- 最初は小さくゆっくり動かし、カメラのケーブルが引っ張られたり、引っかかったりしないことを確かめてください。

# References

- [Waveshare ST3215-HS Servo Motor](https://www.waveshare.com/wiki/ST3215-HS_Servo_Motor)
- [Waveshare Bus Servo Adapter (A)](https://www.waveshare.com/wiki/Bus_Servo_Adapter_(A))
- [ZED SDK](https://www.stereolabs.com/developers/release)
- [TouchDesigner の ZED の説明](https://docs.derivative.ca/ZED)
- [TouchDesigner](https://derivative.ca/)

# Versions

- 1.0.0: 初期公開版
- 1.1.0: Python 用のパッケージと Unity 用のスクリプトを追加

# Author

- Takayoshi Hagiwara (NITech)

# License

- [MIT License](LICENSE)
- Bus Servo Tool の実行ファイルには、ほかの作者のソフトウェアも含まれています。[`THIRD_PARTY_NOTICES.txt`](bus-servo-tool/THIRD_PARTY_NOTICES.txt) を見てください。
- このプロジェクトは独立したもので、ここに書いた製品のメーカーとは関係ありません。
