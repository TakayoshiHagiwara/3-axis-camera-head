# Python API

[日本語](README.ja.md)

A small Python package that moves the 3-axis camera head and reads its
angles through the servo adapter board. It does not need TouchDesigner.

## What you need

- The assembled head. Set the servo IDs, the baud rate and the center
  positions first, as described in the [main README](../../README.md).
- Windows PC
- Python 3.11 or later

## Installation

Run this in the folder of this file. It also installs pySerial.

```
pip install .
```

## Quick start

Close every other program that uses the serial port. Replace `COM3` with
the port of your adapter board.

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

At the end of the `with` block, the torque is turned off and the port is
closed. This also happens after an error.

## Examples

Try the examples in this order.

| Command | What it does |
| --- | --- |
| `python examples/read_angles.py COM3` | Shows the angles. It does not move the head, so you can turn the head by hand and check the directions. |
| `python examples/move_head.py COM3` | Turns the torque on, goes to the center and moves each axis by 10 degrees. It waits for the Enter key before each step. |

## Angles

Angles are in degrees. 0 is the center position stored in the servo.

| Axis | Positive direction |
| --- | --- |
| Yaw | To the camera's own right |
| Pitch | Up |
| Roll | Clockwise, seen from the front of the camera |

## Functions

`CameraHead(port, settings)` opens the port and checks that the three
servos reply. It writes nothing to the servos. `settings` can be omitted.

| Function | What it does |
| --- | --- |
| `enable()` | Turns the torque on and holds the present position. |
| `disable()` | Turns the torque off. It also works without `enable()`. |
| `enabled` | `True` between `enable()` and `disable()`. |
| `set_angles(yaw, pitch, roll)` | Sends new goal angles and returns without waiting. An angle outside its range is replaced by the end of the range. Returns the angles that were sent. |
| `read_angles()` | Returns the present angles as `yaw`, `pitch` and `roll`. |
| `home()` | Moves slowly to 0 degrees and waits until the head is there. The torque stays on. |
| `close()` | Turns the torque off if it was enabled, and closes the port. A `with` block calls it for you. |

To follow a moving target, call `set_angles()` again and again with the
newest angles. Use one `CameraHead` from one thread only.

## Settings

Pass the values that you want to change:

```python
from three_axis_camera_head import CameraHead, HeadSettings

settings = HeadSettings(speed=1000, yaw_range=(-20, 20))
head = CameraHead("COM3", settings)
```

| Name | Meaning | Default |
| --- | --- | --- |
| `baudrate` | Baud rate of the servos | 115200 |
| `yaw_id`, `pitch_id`, `roll_id` | Servo IDs | 1, 2, 3 |
| `yaw_range`, `pitch_range`, `roll_range` | Smallest and largest angle in degrees. Must include 0. | (-30, 30) |
| `torque_limit` | Torque limit, 1 to 1000 (0.1 % units) | 300 |
| `acceleration` | Acceleration, 1 to 254 (100 steps/s² units) | 254 |
| `speed` | Highest speed for `set_angles()` in steps/s | 3000 (about 260 degrees/s) |
| `home_speed` | Highest speed for `home()` in steps/s | 500 (about 44 degrees/s) |
| `home_timeout_s` | Longest time for `home()` in seconds | 5 |
| `reply_timeout_s` | Longest wait for the reply of one servo in seconds | 0.05 |

## Errors

| Error | Meaning |
| --- | --- |
| `NoReplyError` | A servo did not reply. The port stays open, so you can call the function again. If it happens often, check the wiring, the power supply, the baud rate and the ID. |
| `ServoError` | A servo reported a problem, such as overload or a wrong input voltage. |
| `serial.SerialException` | The port cannot be opened, or it stopped working. |
| `TimeoutError` | `home()` did not reach the center in time. The torque stays on. |
| `RuntimeError` | `set_angles()` or `home()` was called before `enable()`. |
| `ValueError` | An angle is not a finite number, or a setting is outside its limits. |

`NoReplyError` and `ServoError` are both kinds of `HeadError`.

## Safety

- Keep your hands, hair and cables away from the head while the power is
  on.
- When the torque is turned off, the camera may tilt under its own
  weight. Support it by hand.
- After `enable()`, call `home()` before you start to follow a target.
  `set_angles()` moves the head to a far goal at the full `speed`.
- Start with a small `speed` and small angles.
- If the program is killed or the USB cable is unplugged, the torque
  stays on. Connect again and call `disable()`, or switch off the power
  supply of the servos.

## Tests

The tests use simulated servos and do not need the head.

```
pip install pytest
pytest
```

## License

[MIT License](../../LICENSE)
