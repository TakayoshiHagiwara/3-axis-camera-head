"""Move each axis of the camera head a little, slowly.

The program waits for the Enter key before every step that turns the
torque on or off or moves the head. Press Ctrl+C to stop; the torque is
then turned off and the camera may tilt under its own weight.
"""

import argparse
import time

from three_axis_camera_head import CameraHead, HeadSettings

WAIT_S = 2


def parse_arguments():
    """Read the command line.

    Returns
    -------
    argparse.Namespace
        ``port``, ``angle`` and ``speed``.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("port", help="serial port of the servo adapter")
    parser.add_argument("--angle", type=float, default=10,
                        help="angle in degrees (default: %(default)s)")
    parser.add_argument("--speed", type=int, default=500,
                        help="speed in steps/s (default: %(default)s)")
    return parser.parse_args()


def show(label, angles):
    """Print three angles in one line.

    Parameters
    ----------
    label : str
        Text before the angles.
    angles : HeadAngles
        Angles to print.
    """
    print(f"{label:9} yaw {angles.yaw:6.1f}  pitch {angles.pitch:6.1f}  "
          f"roll {angles.roll:6.1f}")


def main():
    """Enable, go home, move each axis and release the head."""
    args = parse_arguments()
    with CameraHead(args.port, HeadSettings(speed=args.speed)) as head:
        show("Present", head.read_angles())
        input("Enter: turn the torque on (the head must not move) ")
        head.enable()
        time.sleep(WAIT_S)
        show("Present", head.read_angles())
        input("Enter: move slowly to the center ")
        head.home()
        show("Present", head.read_angles())
        for axis in ("yaw", "pitch", "roll"):
            input(f"Enter: move {axis} to {args.angle} degrees and back ")
            for angle in (args.angle, 0):
                goal = {"yaw": 0, "pitch": 0, "roll": 0, axis: angle}
                show("Sent", head.set_angles(**goal))
                time.sleep(WAIT_S)
                show("Present", head.read_angles())
        input("Support the camera. Enter: turn the torque off ")


if __name__ == "__main__":
    main()
