3-axis-camera-head
===

[![TouchDesigner](https://img.shields.io/badge/TouchDesigner-2025.33230-orange)](https://derivative.ca/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

[日本語](README.ja.md)

A 3D-printed head that turns a ZED Mini stereo camera around three axes (yaw, pitch and roll), so that the camera can follow the head movement of a person wearing a Meta Quest headset.

![The assembled head](images/head_overview.png)

P1 to P6 are the printed parts listed in [`3d-model`](3d-model/README.md). The colors only tell the parts apart. Screws, cables, the adapter board and the tripod are not shown.

# Table Of Contents

<details>
<summary>Details</summary>

- [Environment](#environment)
- [Installation](#installation)
  - [1. Set up the servos](#1-set-up-the-servos)
  - [2. Print and assemble](#2-print-and-assemble)
  - [3. Set the center positions](#3-set-the-center-positions)
  - [4. Check the directions](#4-check-the-directions)
- [Usage](#usage)
  - [Before the first run](#before-the-first-run)
  - [Move the head with the sliders](#move-the-head-with-the-sliders)
  - [Move the head with the headset](#move-the-head-with-the-headset)
  - [Move the head from Python or Unity](#move-the-head-from-python-or-unity)
- [Description](#description)
  - [Folders](#folders)
  - [Settings of the sample](#settings-of-the-sample)
  - [Safety](#safety)
- [References](#references)
- [Versions](#versions)
- [Author](#author)
- [License](#license)

</details>

# Environment

- The printed parts, camera, servos, adapter board, screws and tripod listed in [`3d-model`](3d-model/README.md)
- 12 V DC power supply for the adapter board (a 12 V 10 A supply was used for testing)
- USB-C cable between the adapter board and the PC
- USB-C cable for the camera
- Windows PC
- For the sample: TouchDesigner (2025.33230), the ZED SDK, a Meta Quest headset and Meta Quest Link
- For your own programs: Python 3.11 or later, or Unity

# Installation

## 1. Set up the servos

Do this before you assemble the head. New servos all have the same ID, so connect **only one servo at a time**.

1. Set the jumper of the adapter board to **B** (USB).
2. Connect one servo to the adapter board. Then connect USB and the power supply.
3. Start Bus Servo Tool. You can download `BusServoTool.zip` from [Releases](../../releases).
4. Connect at 1000000 baud, scan, and select the servo.
5. Change the ID and the baud rate to the values below.
6. Turn off the power and repeat with the next servo.

| Axis | ID | Baud rate |
|---|---|---|
| Yaw | 1 | 115200 |
| Pitch | 2 | 115200 |
| Roll | 3 | 115200 |

## 2. Print and assemble

See [`3d-model`](3d-model/README.md).

## 3. Set the center positions

1. Connect all three servos, turn on the power, and scan at 115200 baud in Bus Servo Tool. IDs 1, 2 and 3 should be found.
2. With the torque off, hold the head by hand so that the camera is level and faces straight ahead.
3. For each servo, press **Set present position as center**.

## 4. Check the directions

For each servo, use **Test move** with a small step. **Move +** should turn the camera as follows.

| Axis | Direction of **Move +** |
|---|---|
| Yaw | To the camera's own right |
| Pitch | Up |
| Roll | Clockwise, seen from the front of the camera |

Close Bus Servo Tool before you start another program that uses the same serial port.

# Usage

`td/zed_quest_sample.toe` shows the camera image in the headset and turns the head to follow the headset.

## Before the first run

1. Install the ZED SDK version that your TouchDesigner build supports.
2. Connect the headset to the PC with Meta Quest Link.
3. Open the sample and set these parameters.

| Operator | Parameter | Value |
|---|---|---|
| `/project1/zed_quest_viewer/zed1` | Camera | Your ZED Mini |
| `/project1/head_servo/serial_bus` | Port | COM port of the adapter board |

When the servos are connected, `/project1/head_servo/servo_state` shows the position of each servo. It is about 2048 at the center.

## Move the head with the sliders

Use the **Head servo controller** panel (`/project1/head_servo`). First try it with the sliders.

1. Set **Input source** to **Slider** and press **Reset**.
2. Set **Enable servo** to **On** and move the sliders a little.
3. Set **Enable servo** to **Off**.

## Move the head with the headset

1. With **Enable servo** set to **Off**, press **Home (Enable off)**. The head moves slowly to the center, and then the torque turns off.
2. Set **Input source** to **HMD**.
3. Put on the headset, face forward and press **Recenter**. This sets the forward direction for yaw only.
4. Keep facing forward and set **Enable servo** to **On**.

Change **Input source** only while **Enable servo** is **Off**. The head moves to the new target as soon as the servos are enabled.

## Move the head from Python or Unity

You can also move the head from your own program, without TouchDesigner. See the README of each folder.

| Program | README | Contents |
|---|---|---|
| Python | [`api/python`](api/python/README.md) | A package that reads the angles and moves the head |
| Unity | [`api/unity`](api/unity/README.md) | Scripts that make the head follow an object or a headset |

# Description

## Folders

| Folder | Contents |
|---|---|
| [`3d-model`](3d-model/README.md) | STL files, screw list and assembly |
| [`bus-servo-tool`](bus-servo-tool/README.md) | Windows program for setting up the servos |
| `td` | TouchDesigner sample |
| [`api/python`](api/python/README.md) | Python package |
| [`api/unity`](api/unity/README.md) | Unity scripts |

## Settings of the sample

| Operator | What it sets | Default |
|---|---|---|
| `/project1/head_servo/range_min`, `range_max` | Range of each axis | -30 to 30 degrees |
| `/project1/head_servo/servo_settings` | `torque_limit` | 300 (30 %) |
| | `acceleration` | 254 |
| | `speed` (following) | 3000 steps/s (about 260 degrees/s) |
| | `home_speed` (Home button) | 500 steps/s (about 44 degrees/s) |
| `/project1/head_servo/servo_config` | Servo IDs | 1, 2, 3 |
| `/project1/head_servo/hmd_input/direction` | Direction of each axis (1 or -1) | yaw -1, pitch 1, roll 1 |

Changes to `servo_settings` take effect the next time the servos are enabled.

## Safety

- Keep your hands, hair and cables away from the head while the power is on.
- When the torque is turned off, the camera may tilt under its own weight. Support it by hand.
- With the headset as the input, do not turn more than 90 degrees away from the front of the headset's play space. The pitch and roll values can jump there, and the head then moves suddenly.
- Start with small and slow movements, and check that the camera cable is not pulled or caught.

# References

- [Waveshare ST3215-HS Servo Motor](https://www.waveshare.com/wiki/ST3215-HS_Servo_Motor)
- [Waveshare Bus Servo Adapter (A)](https://www.waveshare.com/wiki/Bus_Servo_Adapter_(A))
- [ZED SDK](https://www.stereolabs.com/developers/release)
- [ZED in TouchDesigner](https://docs.derivative.ca/ZED)
- [TouchDesigner](https://derivative.ca/)

# Versions

- 1.0.0: Initial release
- 1.1.0: Added the Python package and the Unity scripts

# Author

- Takayoshi Hagiwara (NITech)

# License

- [MIT License](LICENSE)
- The Bus Servo Tool executable also contains software made by others. See [`THIRD_PARTY_NOTICES.txt`](bus-servo-tool/THIRD_PARTY_NOTICES.txt).
- This is an independent project. It is not affiliated with the makers of the products named here.
