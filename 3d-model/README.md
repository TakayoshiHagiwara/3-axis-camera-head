# 3D-printed parts

[日本語](README.ja.md)

Parts for a head that turns a ZED Mini camera around three axes (yaw,
pitch and roll). The head is mounted on a camera tripod.

## What you need

Besides the printed parts:

| Item | Quantity |
| --- | --- |
| ZED Mini camera | 1 |
| Waveshare ST3215-HS servo, with its horn and cable | 3 |
| Waveshare Bus Servo Adapter (A) | 1 |
| M2×6 screw | 20 |
| M3×6 screw, head diameter 6 mm or less | 18 |
| Tripod with a 1/4"-20 screw | 1 |

## Printing

Print one of each part, in the orientation in which the file opens. The
units are millimeters.

| File | Role |
| --- | --- |
| `P1_camera_bracket.stl` | Holds the camera from below |
| `P2_camera_top_plate.stl` | Holds the camera from above |
| `P3_pitch_frame.stl` | Carries the roll servo and tilts up and down |
| `P4_yaw_yoke.stl` | Turns left and right |
| `P5_base_tripod.stl` | Holds the yaw servo and screws onto the tripod |
| `P6_pivot_plate.stl` | Supports the shaft of P3 |

- P4 is the largest part, about 198 × 126 × 32 mm.
- The holes are sized for PLA-CF and a 0.4 mm nozzle. With another
  material or printer, the screws and the shaft may fit tighter or
  looser.

## Screws

| What to fasten | Screw | Quantity |
| --- | --- | --- |
| Back of each servo (to P3, P4 and P5) | M2×6 | 4 each |
| Camera (from below through P1, from above through P2) | M2×6 | 2 each |
| Adapter board to P4 | M2×6 | 4 |
| Each servo horn (to P1, P3 and P4) | M3×6 | 4 each |
| P2 to P1 | M3×6 | 2 |
| P6 to P4 | M3×6 | 4 |

The M3 holes of P2 and P6 have a recess for the screw head (6.5 mm wide,
2 mm deep). Insert the screws from that side.

The screws that join P2 to P1, P6 to P4 and the adapter board to P4 go
straight into the plastic. Do not overtighten them.

## Assembly

1. Attach the yaw servo to P5, then attach P4 on top of it.
2. Attach the pitch servo to P4.
3. Insert P3 from the front and screw it to the horn of the pitch servo.
   Then attach P6, with the widened side of its hole facing P3.
4. Attach the roll servo to P3. Then attach P1, the camera and P2, in
   this order.
5. Attach the adapter board to the back of P4.
6. Connect the cables: yaw servo to the adapter board, pitch servo to the
   adapter board, and roll servo to the pitch servo.

In step 3, tighten the horn screws of P3 before you go on. They cannot be
reached once the roll servo is in place.

Disconnect the power while you assemble the head or connect the cables.

The figures show where the screws and cables go. The colors only tell the
parts apart. The four M3×6 screws that join P1 to the roll servo are
hidden behind the camera. The cable paths are only an example.

Front:

![Front view with the screws and cables](../images/head_front.png)

Back:

![Back view with the screws and cables](../images/head_rear.png)

Bottom:

![Bottom view with the screws and cables](../images/head_below.png)
