"""Show the angles of the camera head without moving it.

Nothing is written to the servos. Turn the head by hand and check that
the angles change in the right direction. At the end, the time needed to
read the three servos and the number of missed replies are shown.
"""

import argparse
import statistics
import time

from three_axis_camera_head import CameraHead, NoReplyError

PRINT_INTERVAL_S = 0.2


def parse_arguments():
    """Read the command line.

    Returns
    -------
    argparse.Namespace
        ``port`` and ``seconds``.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("port", help="serial port of the servo adapter")
    parser.add_argument("--seconds", type=float, default=20,
                        help="how long to read (default: %(default)s)")
    return parser.parse_args()


def main():
    """Read and show the angles for the given time."""
    args = parse_arguments()
    times_ms = []
    missed = 0
    with CameraHead(args.port) as head:
        end = time.perf_counter() + args.seconds
        next_print = 0
        while (start := time.perf_counter()) < end:
            try:
                angles = head.read_angles()
            except NoReplyError as error:
                missed += 1
                print(error)
                continue
            now = time.perf_counter()
            times_ms.append((now - start) * 1000)
            if now >= next_print:
                print(f"yaw {angles.yaw:7.1f}  pitch {angles.pitch:7.1f}  "
                      f"roll {angles.roll:7.1f}")
                next_print = now + PRINT_INTERVAL_S
    print(f"Readings: {len(times_ms)}, missed: {missed}")
    if times_ms:
        print(f"Time per reading: median {statistics.median(times_ms):.1f} "
              f"ms, longest {max(times_ms):.1f} ms")


if __name__ == "__main__":
    main()
