# Unity scripts

[日本語](README.ja.md)

C# scripts that move the 3-axis camera head from Unity through the servo
adapter board. Copy one folder into your project; no other library is
needed.

## Requirements

- The assembled head. Set the servo IDs, the baud rate and the center
  position first, as described in the [main README](../../README.md).
- A Windows PC
- Unity

Tested in the Unity Editor 6000.4.4f1. Not tested yet with a headset or in
a built application.

## Setup

1. In **Edit > Project Settings > Player > Other Settings**, set
   **Api Compatibility Level** to **.NET Framework**. Without this, the
   scripts cannot use the serial port and Unity shows an error.
2. Copy the folder `ThreeAxisCameraHead` into the `Assets` folder of your
   project.
3. Attach `HeadFollower.cs` to an empty GameObject. It is the only script to
   attach. The scripts in the folder `Core` are used by it.

## Use

| Field | Meaning |
| --- | --- |
| Port Name | Serial port of the adapter board, such as `COM3` |
| Target | The head follows the local rotation of this object |
| Follow | On: turns the torque on, moves slowly to the center, then follows. Off: turns the torque off. |

Close all other programs that use the same serial port. Try it with a cube
first:

1. Set **Target** to a cube with the rotation 0, 0, 0, and leave **Follow**
   off.
2. Press Play and turn **Follow** on. The head moves to the center.
3. Change the rotation of the cube a little, for example Y to 10.
4. Support the camera and turn **Follow** off, or stop Play. Both turn the
   torque off.

To follow a headset, set **Target** to the main camera that moves with the
headset.

If an error occurs, the head stops following, **Follow** turns off and the
error is shown in the Console window. Remove the cause and turn **Follow**
on again.

## Angles

Angles are in degrees. 0 is the center position stored in the servo.

| Axis | Positive direction | Rotation of the target |
| --- | --- | --- |
| Yaw | To the camera's own right | Y |
| Pitch | Up | X with the opposite sign |
| Roll | Clockwise, seen from the front of the camera | Z |

Each axis moves from -30 to 30 degrees. If the target turns further, the
head stops at the end of the range.

## Changing the range or the speed

In `HeadFollower.cs`, replace the line
`using (var head = new CameraHead(port))` with the following two lines, and
give only the values you want to change.

```csharp
var settings = new HeadSettings { Speed = 1000, YawRange = (-20, 20) };
using (var head = new CameraHead(port, settings))
```

| Name | Meaning | Default |
| --- | --- | --- |
| `BaudRate` | Baud rate of the servos | 115200 |
| `YawId`, `PitchId`, `RollId` | Servo IDs | 1, 2, 3 |
| `YawRange`, `PitchRange`, `RollRange` | Smallest and largest angle in degrees. Must include 0. | (-30, 30) |
| `TorqueLimit` | Torque limit, 1 to 1000 (0.1 % units) | 300 |
| `Acceleration` | Acceleration, 1 to 254 (100 steps/s² units) | 254 |
| `Speed` | Highest speed while following (steps/s) | 3000 (about 260 degrees/s) |
| `HomeSpeed` | Highest speed on the way to the center (steps/s) | 500 (about 44 degrees/s) |
| `HomeTimeoutS` | Longest time to reach the center (seconds) | 5 |
| `ReplyTimeoutS` | Longest wait for the reply of one servo (seconds) | 0.05 |

## Using the head from your own script

`CameraHead` moves the head without `HeadFollower`. Its methods wait for
the servos, so do not call them from the main thread of Unity.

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

At the end of `using`, the torque is turned off and the port is closed,
also after an error. This short example runs to its end even if you stop
Play. `HeadFollower.cs` shows how to keep moving the head and stop at any
time.

`new CameraHead(portName, settings)` opens the port and checks that the
three servos reply. It writes nothing to the servos. `settings` can be
omitted.

| Method | What it does |
| --- | --- |
| `Enable()` | Turns the torque on and holds the present position. |
| `Disable()` | Turns the torque off. It also works without `Enable()`. |
| `Enabled` | `true` between `Enable()` and `Disable()`. |
| `SetAngles(yaw, pitch, roll)` | Sends new goal angles and returns without waiting. An angle outside the range becomes the end of the range. Returns the angles that were sent. |
| `ReadAngles()` | Returns the present angles as `Yaw`, `Pitch` and `Roll`. |
| `Home()` | Moves slowly to 0 degrees and waits until the head is there. The torque stays on. A `CancellationToken` can be given to end the wait early. |
| `Close()` | Turns the torque off if `Enable()` was called, and closes the port. `using` does this automatically. |

Use one `CameraHead` from one thread only.

## Errors

| Error | Meaning |
| --- | --- |
| `NoReplyException` | A servo did not reply. Check the wiring, the power supply, the baud rate and the ID. |
| `ServoException` | A servo reported a problem, such as an overload or the input voltage. |
| `IOException` and other errors of the serial port | The port cannot be opened, or it stopped working. Check the port name and close other programs that use it. |
| `TimeoutException` | The head did not reach the center in time. |
| `InvalidOperationException` | `SetAngles()` or `Home()` was called before `Enable()`. |
| `ArgumentException` | An angle is not a finite number, or a setting is outside its limits. |

## Safety

- Keep your hands, hair and cables away from the head while the power is
  on.
- When the torque is turned off, the camera may tilt under its own weight.
  Support it by hand.
- While following, the head moves to a far goal at the full `Speed`. Start
  with small angles.
- Do not save the scene with **Follow** on. The head would start to move as
  soon as you press Play.
- If Unity is killed or the USB cable is unplugged, the torque stays on.
  Connect again and turn **Follow** on and off, or switch off the power
  supply of the servos.

## License

[MIT License](../../LICENSE)
