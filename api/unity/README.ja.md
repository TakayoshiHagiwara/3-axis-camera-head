# Unity 用スクリプト

[English](README.md)

サーボのアダプター基板を通して、3軸カメラヘッドを Unity から動かすための C# スクリプトです。フォルダを1つプロジェクトにコピーして使います。ほかのライブラリは要りません。

## 必要なもの

- 組み立てたヘッド。先に [全体の README](../../README.ja.md) のとおりに、サーボの ID、通信速度、中央の位置を設定してください。
- Windows PC
- Unity

Unity エディター 6000.4.4f1 で動作を確認しました。ヘッドセットをつないだ場合と、ビルドしたアプリでは、まだ確認していません。

## 準備

1. **Edit > Project Settings > Player > Other Settings** の **Api Compatibility Level** を **.NET Framework** にします。この設定がないと、スクリプトがシリアルポートを使えず、Unity にエラーが出ます。
2. `ThreeAxisCameraHead` フォルダを、プロジェクトの `Assets` フォルダにコピーします。
3. 空の GameObject に、`HeadFollower.cs` を付けます。付けるスクリプトはこれだけです。`Core` フォルダのスクリプトは、`HeadFollower.cs` が中で使うものです。

## 使い方

| 項目 | 意味 |
| --- | --- |
| Port Name | アダプター基板のシリアルポート（例：`COM3`） |
| Target | このオブジェクトのローカルの回転を、ヘッドが追いかけます |
| Follow | オン：トルクをオンにし、ゆっくり中央へ動いてから、追いかけます。オフ：トルクをオフにします。 |

同じシリアルポートを使うほかのプログラムを、すべて閉じてください。最初は Cube で試します。

1. **Target** に、回転が 0, 0, 0 の Cube を入れます。**Follow** はオフのままにします。
2. Play を押し、**Follow** をオンにします。ヘッドが中央へ動きます。
3. Cube の回転を少し変えます（例：Y を 10）。
4. カメラを手で支えて、**Follow** をオフにするか、Play を止めます。どちらでも、トルクがオフになります。

ヘッドセットを追いかけるときは、**Target** に、ヘッドセットと一緒に動くメインカメラを入れます。

エラーが出ると、ヘッドは追いかけるのをやめ、**Follow** がオフになり、Console ウィンドウにエラーが表示されます。原因を直してから、**Follow** をもう一度オンにしてください。

## 角度

単位は度です。0 は、サーボに保存した中央の位置です。

| 軸 | ＋の向き | Target の回転 |
| --- | --- | --- |
| ヨー | カメラ自身の右 | Y |
| ピッチ | 上 | X（符号は逆） |
| ロール | カメラの正面から見て時計回り | Z |

各軸は -30 度から 30 度まで動きます。Target がそれより大きく回ると、ヘッドは範囲の端で止まります。

## 範囲や速さを変える

`HeadFollower.cs` の `using (var head = new CameraHead(port))` の行を、次の2行に置き換えます。変えたい値だけを書きます。

```csharp
var settings = new HeadSettings { Speed = 1000, YawRange = (-20, 20) };
using (var head = new CameraHead(port, settings))
```

| 名前 | 意味 | 初期値 |
| --- | --- | --- |
| `BaudRate` | サーボの通信速度 | 115200 |
| `YawId`・`PitchId`・`RollId` | サーボの ID | 1・2・3 |
| `YawRange`・`PitchRange`・`RollRange` | 最小と最大の角度（度）。0 を含む必要があります。 | (-30, 30) |
| `TorqueLimit` | トルクの上限、1〜1000（0.1 % 単位） | 300 |
| `Acceleration` | 加速度、1〜254（100 step/s² 単位） | 254 |
| `Speed` | 追いかけるときの最高の速さ（step/s） | 3000（約 260 度/s） |
| `HomeSpeed` | 中央へ動くときの最高の速さ（step/s） | 500（約 44 度/s） |
| `HomeTimeoutS` | 中央へ着くまでにかけられる最長の時間（秒） | 5 |
| `ReplyTimeoutS` | サーボ1台の応答を待つ最長の時間（秒） | 0.05 |

## 自分のスクリプトから使う

`CameraHead` を使うと、`HeadFollower` なしでヘッドを動かせます。関数はサーボを待つので、Unity のメインスレッドからは呼ばないでください。

```csharp
using System.Threading;
using System.Threading.Tasks;
using ThreeAxisCameraHead;
using UnityEngine;

public class LookRight : MonoBehaviour
{
    private async void Start()
    {
        await Task.Run(() =>
        {
            using (var head = new CameraHead("COM3"))
            {
                head.Enable();
                head.Home();
                head.SetAngles(yaw: 10, pitch: 0, roll: 0);
                Thread.Sleep(1000);
                Debug.Log($"Yaw: {head.ReadAngles().Yaw}");
            }
        });
    }
}
```

`using` の終わりで、トルクがオフになり、ポートが閉じます。途中でエラーが出たときも同じです。この短い例は、Play を止めても最後まで動きます。動かし続けて、いつでも止められるようにする書き方は、`HeadFollower.cs` を見てください。

`new CameraHead(portName, settings)` は、ポートを開き、3台のサーボが応答することを確かめます。サーボには何も書き込みません。`settings` は省略できます。

| 関数 | 内容 |
| --- | --- |
| `Enable()` | トルクをオンにし、今の位置を保ちます。 |
| `Disable()` | トルクをオフにします。`Enable()` を呼んでいなくても使えます。 |
| `Enabled` | `Enable()` から `Disable()` までの間は `true` です。 |
| `SetAngles(yaw, pitch, roll)` | 新しい目標の角度を送り、到着を待たずに戻ります。範囲の外の角度は、範囲の端の値になります。実際に送った角度を返します。 |
| `ReadAngles()` | 今の角度を `Yaw`・`Pitch`・`Roll` で返します。 |
| `Home()` | ゆっくり 0 度へ動かし、着くまで待ちます。トルクはオンのままです。`CancellationToken` を渡すと、待つのを途中でやめられます。 |
| `Close()` | `Enable()` を呼んでいればトルクをオフにし、ポートを閉じます。`using` を使うと自動で呼ばれます。 |

1つの `CameraHead` は、1つのスレッドだけから使ってください。

## エラー

| エラー | 意味 |
| --- | --- |
| `NoReplyException` | サーボが応答しませんでした。配線、電源、通信速度、ID を確かめてください。 |
| `ServoException` | サーボが、過負荷や入力電圧などの異常を知らせました。 |
| `IOException` などのシリアルポートのエラー | ポートを開けないか、ポートが使えなくなりました。ポートの名前を確かめ、同じポートを使うほかのプログラムを閉じてください。 |
| `TimeoutException` | 時間内に中央へ着きませんでした。 |
| `InvalidOperationException` | `Enable()` の前に、`SetAngles()` か `Home()` を呼びました。 |
| `ArgumentException` | 角度が有限の数値ではないか、設定の値が範囲の外です。 |

## 安全のために

- 電源が入っている間は、手・髪・ケーブルをヘッドに近づけないでください。
- トルクをオフにすると、カメラが自分の重さで傾くことがあります。手で支えてください。
- 追いかけている間は、遠い目標へも `Speed` の速さで一気に動きます。最初は小さい角度で試してください。
- **Follow** をオンにしたまま、シーンを保存しないでください。次に Play を押しただけで、ヘッドが動き始めます。
- Unity が強制終了したり、USB ケーブルが抜けたりすると、トルクはオンのまま残ります。つなぎ直して **Follow** を一度オンにしてからオフにするか、サーボの電源を切ってください。

## ライセンス

[MIT License](../../LICENSE)
