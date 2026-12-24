"""Control of the 3-axis camera head.

Angles are in degrees and 0 is the center position of the servo. The
positive directions are:

- yaw: to the camera's own right
- pitch: up
- roll: clockwise, seen from the front of the camera
"""

import math
import time
from dataclasses import dataclass

import serial

from . import protocol
from .bus import ServoBus

POSITION_CENTER = 2048
DEGREES_PER_STEP = 360 / 4096
# The head has arrived at the center when every servo is this close to
# it, in steps.
HOME_TOLERANCE = 5
# Longest wait of one read call on the port. The wait for a whole reply
# is set by HeadSettings.reply_timeout_s.
PORT_READ_TIMEOUT_S = 0.005


@dataclass(frozen=True)
class HeadSettings:
    """Settings of the camera head.

    Attributes
    ----------
    baudrate : int
        Baud rate of the servos.
    yaw_id, pitch_id, roll_id : int
        Servo IDs.
    yaw_range, pitch_range, roll_range : tuple of float
        Smallest and largest angle in degrees. Must include 0.
    torque_limit : int
        Torque limit in 0.1 % units, from 1 to 1000.
    acceleration : int
        Acceleration in 100 steps/s^2 units, from 1 to 254.
    speed : int
        Highest speed for ``set_angles`` in steps/s. 1000 steps/s are
        about 88 degrees/s.
    home_speed : int
        Highest speed for ``home`` in steps/s.
    home_timeout_s : float
        Longest time ``home`` may take, in seconds.
    reply_timeout_s : float
        Seconds to wait for the reply of one servo.
    """

    baudrate: int = 115200
    yaw_id: int = 1
    pitch_id: int = 2
    roll_id: int = 3
    yaw_range: tuple = (-30, 30)
    pitch_range: tuple = (-30, 30)
    roll_range: tuple = (-30, 30)
    torque_limit: int = 300
    acceleration: int = 254
    speed: int = 3000
    home_speed: int = 500
    home_timeout_s: float = 5.0
    reply_timeout_s: float = 0.05

    def __post_init__(self):
        """Check the values that are sent to the servos."""
        for name in ("yaw_range", "pitch_range", "roll_range"):
            low, high = getattr(self, name)
            if not -179 <= low <= 0 <= high <= 179:
                raise ValueError(
                    f"{name} must include 0 and stay within -179 to 179.")
        for name, largest in (("torque_limit", 1000),
                              ("acceleration", 254),
                              ("speed", protocol.SPEED_MAX),
                              ("home_speed", protocol.SPEED_MAX)):
            if not 1 <= getattr(self, name) <= largest:
                raise ValueError(f"{name} must be 1 to {largest}.")


@dataclass(frozen=True)
class HeadAngles:
    """Angles of the three axes in degrees.

    Attributes
    ----------
    yaw : float
        Positive to the camera's own right.
    pitch : float
        Positive up.
    roll : float
        Positive clockwise, seen from the front of the camera.
    """

    yaw: float
    pitch: float
    roll: float


def steps_to_degrees(steps):
    """Convert a servo position to an angle.

    Parameters
    ----------
    steps : int
        Position in steps.

    Returns
    -------
    float
        Angle from the center position in degrees.
    """
    return (steps - POSITION_CENTER) * DEGREES_PER_STEP


def degrees_to_steps(degrees):
    """Convert an angle to the nearest servo position.

    Parameters
    ----------
    degrees : float
        Angle from the center position in degrees.

    Returns
    -------
    int
        Position in steps.
    """
    return POSITION_CENTER + round(degrees / DEGREES_PER_STEP)


class CameraHead:
    """The 3-axis camera head on a serial port.

    Creating the object opens the port and checks that all three servos
    reply. Nothing is written to the servos until ``enable`` is called.
    Use the object from one thread only, and close it when done; a
    ``with`` block does so automatically.

    If the program is killed or the cable is unplugged, the torque
    cannot be turned off from here. Connect again and call ``disable``,
    or switch off the power supply of the servos.

    Parameters
    ----------
    port : str
        Name of the serial port of the servo adapter.
    settings : HeadSettings, optional
        Settings; the defaults are used if omitted.

    Raises
    ------
    serial.SerialException
        The port cannot be opened, or it stopped working. Every method
        can raise it.
    NoReplyError
        A servo did not reply. Every method that waits for a reply can
        raise it.
    ServoError
        A servo reported a problem. Every method that waits for a reply
        can raise it.
    """

    def __init__(self, port, settings=HeadSettings()):
        """Open the port and check the servos."""
        self.settings = settings
        self._servo_ids = (
            settings.yaw_id, settings.pitch_id, settings.roll_id)
        self._enabled = False
        self._port = serial.Serial(
            port, settings.baudrate, timeout=PORT_READ_TIMEOUT_S)
        self._bus = ServoBus(self._port, settings.reply_timeout_s)
        try:
            self._read_positions()
        except Exception:
            self.close()
            raise

    def __enter__(self):
        """Return the object itself."""
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Turn the torque off and close the port, also after an error."""
        self.close()

    @property
    def enabled(self):
        """bool: True between ``enable`` and ``disable``."""
        return self._enabled

    def close(self):
        """Turn the torque off if it was enabled, then close the port.

        The camera may tilt under its own weight when the torque is
        turned off. Closing again does nothing.
        """
        was_enabled = self._enabled
        self._enabled = False
        try:
            if was_enabled:
                self.disable()
        finally:
            self._port.close()

    def enable(self):
        """Turn the torque on and hold the present position.

        The motion settings are written first and the goal is set to the
        present position, so the head does not jump. If a servo fails,
        the torque of all servos is turned off again.
        """
        self._enabled = True
        try:
            for servo_id in self._servo_ids:
                self._hold(servo_id)
        except Exception:
            self.disable()
            raise

    def disable(self):
        """Turn the torque of all servos off.

        The camera may tilt under its own weight. The servos do not
        confirm this command.
        """
        self._bus.write_all(protocol.ADDR_TORQUE_ENABLE, [0])
        self._enabled = False

    def read_angles(self):
        """Read the present angles of the three axes.

        The servos are read one after another, so the three angles are
        not from exactly the same moment.

        Returns
        -------
        HeadAngles
            Present angles in degrees.
        """
        return HeadAngles(*map(steps_to_degrees, self._read_positions()))

    def set_angles(self, yaw, pitch, roll):
        """Send new goal angles and return without waiting.

        An angle outside its range is replaced by the end of the range.
        The head moves to a far goal at the full ``speed``. The servos do
        not confirm this command.

        Parameters
        ----------
        yaw : float
            Yaw angle in degrees.
        pitch : float
            Pitch angle in degrees.
        roll : float
            Roll angle in degrees.

        Returns
        -------
        HeadAngles
            The angles that were sent, rounded to servo steps.

        Raises
        ------
        RuntimeError
            The torque is not enabled.
        ValueError
            An angle is not a finite number.
        """
        self._require_enabled()
        positions = []
        for angle, (low, high) in (
                (yaw, self.settings.yaw_range),
                (pitch, self.settings.pitch_range),
                (roll, self.settings.roll_range)):
            if not math.isfinite(angle):
                raise ValueError(f"The angle is not a number: {angle}")
            positions.append(degrees_to_steps(min(max(angle, low), high)))
        self._send_goals(positions, self.settings.speed)
        return HeadAngles(*map(steps_to_degrees, positions))

    def home(self):
        """Move slowly to 0 degrees and wait until the head is there.

        The torque stays on afterwards, also after an error.

        Raises
        ------
        RuntimeError
            The torque is not enabled.
        TimeoutError
            The head did not arrive within ``home_timeout_s``.
        """
        self._require_enabled()
        self._send_goals([POSITION_CENTER] * 3, self.settings.home_speed)
        deadline = time.monotonic() + self.settings.home_timeout_s
        while time.monotonic() < deadline:
            if all(abs(position - POSITION_CENTER) <= HOME_TOLERANCE
                   for position in self._read_positions()):
                return
        raise TimeoutError("The head did not reach the center in time.")

    def _require_enabled(self):
        """Raise an error if the torque is not enabled."""
        if not self._enabled:
            raise RuntimeError("Call enable() before moving the head.")

    def _hold(self, servo_id):
        """Turn the torque of one servo on at its present position.

        Parameters
        ----------
        servo_id : int
            ID of the servo.
        """
        settings = self.settings
        position = self._read_position(servo_id)
        self._bus.write(servo_id, protocol.ADDR_TORQUE_LIMIT,
                        protocol.encode_word(settings.torque_limit))
        self._bus.write(servo_id, protocol.ADDR_ACCELERATION,
                        [settings.acceleration])
        self._bus.write(servo_id, protocol.ADDR_GOAL_POSITION,
                        protocol.goal_data(position, settings.speed))
        self._bus.write(servo_id, protocol.ADDR_TORQUE_ENABLE, [1])

    def _send_goals(self, positions, speed):
        """Send the goals of the three servos in one packet.

        The speed is sent every time, so the slow speed of ``home`` does
        not stay in the servos.

        Parameters
        ----------
        positions : sequence of int
            Yaw, pitch and roll goals in steps.
        speed : int
            Highest speed in steps/s.
        """
        self._bus.sync_write(protocol.ADDR_GOAL_POSITION, {
            servo_id: protocol.goal_data(position, speed)
            for servo_id, position in zip(self._servo_ids, positions)})

    def _read_positions(self):
        """Read the present positions of the three servos.

        Returns
        -------
        list of int
            Yaw, pitch and roll positions in steps.
        """
        return [self._read_position(servo_id)
                for servo_id in self._servo_ids]

    def _read_position(self, servo_id):
        """Read the present position of one servo.

        Parameters
        ----------
        servo_id : int
            ID of the servo.

        Returns
        -------
        int
            Present position in steps.
        """
        return protocol.decode_word(
            self._bus.read(servo_id, protocol.ADDR_PRESENT_POSITION, 2))
