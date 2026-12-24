# Python API

[English](README.md)

サーボのアダプター基板を通して、3軸カメラヘッドを動かし、角度を読むための小さな Python パッケージです。TouchDesigner は要りません。

## 必要なもの

- 組み立てたヘッド。先に [全体の README](../../README.ja.md) のとおりに、サーボの ID、通信速度、中央の位置を設定してください。
- Windows PC
- Python 3.11 以降

## インストール

このファイルのあるフォルダで、次を実行します。pySerial も一緒に入ります。

```
pip install .
```

## 最初の例

同じシリアルポートを使うほかのプログラムを、すべて閉じてください。`COM3` は、アダプター基板のポートに変えてください。

```python
import time

from three_axis_camera_head import CameraHead

with CameraHead("COM3") as head:
    head.enable()
    head.home()
    head.set_angles(yaw=10, pitch=0, roll=0)
    time.sleep(1)
    print(head.read_angles())
```

`with` の終わりで、トルクがオフになり、ポートが閉じます。途中でエラーが出たときも同じです。

## サンプル

次の順に試してください。

| コマンド | 内容 |
| --- | --- |
| `python examples/read_angles.py COM3` | 角度を表示します。ヘッドは動かさないので、手で回して向きを確かめられます。 |
| `python examples/move_head.py COM3` | トルクをオンにし、中央へ動かし、各軸を 10 度ずつ動かします。1段階ごとに Enter キーを待ちます。 |

## 角度

単位は度です。0 は、サーボに保存した中央の位置です。

| 軸 | ＋の向き |
| --- | --- |
| ヨー | カメラ自身の右 |
| ピッチ | 上 |
| ロール | カメラの正面から見て時計回り |

## 関数

`CameraHead(port, settings)` は、ポートを開き、3台のサーボが応答することを確かめます。サーボには何も書き込みません。`settings` は省略できます。

| 関数 | 内容 |
| --- | --- |
| `enable()` | トルクをオンにし、今の位置を保ちます。 |
| `disable()` | トルクをオフにします。`enable()` を呼んでいなくても使えます。 |
| `enabled` | `enable()` から `disable()` までの間は `True` です。 |
| `set_angles(yaw, pitch, roll)` | 新しい目標の角度を送り、到着を待たずに戻ります。範囲の外の角度は、範囲の端の値になります。実際に送った角度を返します。 |
| `read_angles()` | 今の角度を `yaw`・`pitch`・`roll` で返します。 |
| `home()` | ゆっくり 0 度へ動かし、着くまで待ちます。トルクはオンのままです。 |
| `close()` | `enable()` を呼んでいればトルクをオフにし、ポートを閉じます。`with` を使うと自動で呼ばれます。 |

動く目標を追いかけるときは、最新の角度で `set_angles()` をくり返し呼びます。1つの `CameraHead` は、1つのスレッドだけから使ってください。

## 設定

変えたい値だけを渡します。

```python
from three_axis_camera_head import CameraHead, HeadSettings

settings = HeadSettings(speed=1000, yaw_range=(-20, 20))
head = CameraHead("COM3", settings)
```

| 名前 | 意味 | 初期値 |
| --- | --- | --- |
| `baudrate` | サーボの通信速度 | 115200 |
| `yaw_id`・`pitch_id`・`roll_id` | サーボの ID | 1・2・3 |
| `yaw_range`・`pitch_range`・`roll_range` | 最小と最大の角度（度）。0 を含む必要があります。 | (-30, 30) |
| `torque_limit` | トルクの上限、1〜1000（0.1 % 単位） | 300 |
| `acceleration` | 加速度、1〜254（100 step/s² 単位） | 254 |
| `speed` | `set_angles()` の最高の速さ（step/s） | 3000（約 260 度/s） |
| `home_speed` | `home()` の最高の速さ（step/s） | 500（約 44 度/s） |
| `home_timeout_s` | `home()` にかけられる最長の時間（秒） | 5 |
| `reply_timeout_s` | サーボ1台の応答を待つ最長の時間（秒） | 0.05 |

## エラー

| エラー | 意味 |
| --- | --- |
| `NoReplyError` | サーボが応答しませんでした。ポートは開いたままなので、もう一度関数を呼べます。何度も出るときは、配線、電源、通信速度、ID を確かめてください。 |
| `ServoError` | サーボが、過負荷や入力電圧などの異常を知らせました。 |
| `serial.SerialException` | ポートを開けないか、ポートが使えなくなりました。 |
| `TimeoutError` | `home()` が時間内に中央へ着きませんでした。トルクはオンのままです。 |
| `RuntimeError` | `enable()` の前に、`set_angles()` か `home()` を呼びました。 |
| `ValueError` | 角度が有限の数値ではないか、設定の値が範囲の外です。 |

`NoReplyError` と `ServoError` は、どちらも `HeadError` の一種です。

## 安全のために

- 電源が入っている間は、手・髪・ケーブルをヘッドに近づけないでください。
- トルクをオフにすると、カメラが自分の重さで傾くことがあります。手で支えてください。
- `enable()` の後は、目標を追いかけ始める前に `home()` を呼んでください。`set_angles()` は、遠い目標へも `speed` の速さで一気に動きます。
- 最初は、`speed` と角度を小さくして試してください。
- プログラムが強制終了したり、USB ケーブルが抜けたりすると、トルクはオンのまま残ります。つなぎ直して `disable()` を呼ぶか、サーボの電源を切ってください。

## テスト

テストは模擬のサーボを使うので、ヘッドがなくても実行できます。

```
pip install pytest
pytest
```

## ライセンス

[MIT License](../../LICENSE)
