"""Request and reply handling on a half-duplex servo bus.

``ServoBus`` sends one instruction at a time and waits for the reply
before the next one, so replies never overlap. The port only needs the
small part of the ``serial.Serial`` interface used here, which lets the
tests use a simulated bus.
"""

import time

from . import protocol
from .protocol import REGISTERS

DEFAULT_TIMEOUT_S = 0.05
# Encoder steps the position may differ from the center right after
# calibration, because the reading can move by a step or two.
CENTER_TOLERANCE = 2
LOCKED = 1
UNLOCKED = 0


class BusError(Exception):
    """Base class of the errors raised by this module."""


class NoReplyError(BusError):
    """No valid reply arrived in time."""


class ServoError(BusError):
    """A servo reported an error in its reply.

    Parameters
    ----------
    servo_id : int
        ID of the servo.
    error : int
        Error byte of the reply.
    """

    def __init__(self, servo_id, error):
        """Store the error byte and build the message."""
        self.servo_id = servo_id
        self.error = error
        problems = ", ".join(protocol.describe_error(error))
        super().__init__(f"Servo {servo_id} reported an error: {problems}.")


class VerifyError(BusError):
    """A value read back after writing differs from the written value."""


class ServoBus:
    """Talk to servos through a serial port.

    Parameters
    ----------
    port : serial.Serial or compatible
        Open port. It must provide ``write``, ``read``, ``in_waiting``,
        ``reset_input_buffer`` and a writable ``baudrate``.
    timeout : float, optional
        Seconds to wait for a reply.
    log : callable or None, optional
        Called as ``log(direction, data)`` with ``"TX"`` or ``"RX"`` and
        the raw bytes, for display.
    """

    def __init__(self, port, timeout=DEFAULT_TIMEOUT_S, log=None):
        """Store the port and settings."""
        self.port = port
        self.timeout = timeout
        self.log = log

    @property
    def baudrate(self):
        """int: Baud rate of the port."""
        return self.port.baudrate

    @baudrate.setter
    def baudrate(self, value):
        """Change the baud rate of the port."""
        self.port.baudrate = value

    def _send(self, packet):
        """Clear old input and send a packet.

        Parameters
        ----------
        packet : bytes
            Instruction packet.
        """
        self.port.reset_input_buffer()
        self.port.write(packet)
        if self.log:
            self.log("TX", packet)

    def _receive(self, accept_ids):
        """Wait for a reply from one of the given IDs.

        Parameters
        ----------
        accept_ids : collection of int
            IDs whose reply ends the wait.

        Returns
        -------
        protocol.Reply
            The first matching reply.
        """
        parser = protocol.PacketParser()
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            data = self.port.read(self.port.in_waiting or 1)
            if not data:
                continue
            if self.log:
                self.log("RX", data)
            for reply in parser.feed(data):
                if reply.servo_id in accept_ids:
                    return reply
        raise NoReplyError(
            "No reply from the servo. Check the wiring, power, baud rate "
            "and ID.")

    def _request(self, packet, servo_id, accept_ids=None):
        """Send a packet and return the reply, checking its error byte.

        Parameters
        ----------
        packet : bytes
            Instruction packet.
        servo_id : int
            Target ID, used in error messages.
        accept_ids : collection of int or None, optional
            IDs accepted as the replier. Defaults to ``servo_id``.

        Returns
        -------
        protocol.Reply
            The reply.
        """
        self._send(packet)
        reply = self._receive(accept_ids or (servo_id,))
        if reply.error:
            raise ServoError(reply.servo_id, reply.error)
        return reply

    def ping(self, servo_id):
        """Check whether a servo answers.

        Parameters
        ----------
        servo_id : int
            ID to check.

        Returns
        -------
        bool
            True if a reply arrived. A reply with an error byte also
            counts, since the servo is present.
        """
        self._send(protocol.ping_packet(servo_id))
        try:
            self._receive((servo_id,))
        except NoReplyError:
            return False
        return True

    def scan(self, ids=range(protocol.MAX_ID + 1), progress=None):
        """Find the servos that answer at the current baud rate.

        Parameters
        ----------
        ids : iterable of int, optional
            IDs to try.
        progress : callable or None, optional
            Called as ``progress(servo_id)`` before each ID.

        Returns
        -------
        list of int
            IDs that answered.
        """
        found = []
        for servo_id in ids:
            if progress:
                progress(servo_id)
            if self.ping(servo_id):
                found.append(servo_id)
        return found

    def require_only(self, servo_id, ids=range(protocol.MAX_ID + 1),
                     progress=None):
        """Check that the given servo is the only one that answers.

        Parameters
        ----------
        servo_id : int
            The servo that must be alone at the current baud rate.
        ids : iterable of int, optional
            IDs to try.
        progress : callable or None, optional
            Passed to ``scan``.
        """
        found = self.scan(ids, progress)
        if servo_id not in found:
            raise NoReplyError(
                "No reply from the servo. Check the wiring, power, baud "
                "rate and ID.")
        if found != [servo_id]:
            raise BusError(
                "Several servos answered. Connect only one servo when "
                "changing the ID.")

    def read(self, servo_id, name):
        """Read one register.

        Parameters
        ----------
        servo_id : int
            Target ID.
        name : str
            Register name from ``protocol.REGISTERS``.

        Returns
        -------
        int
            Decoded value.
        """
        reg = REGISTERS[name]
        reply = self._request(
            protocol.read_packet(servo_id, reg.address, reg.size), servo_id)
        return protocol.decode_value(reg, reply.params)

    def read_all(self, servo_id):
        """Read every register in the memory map.

        Parameters
        ----------
        servo_id : int
            Target ID.

        Returns
        -------
        dict
            Register name -> value.
        """
        return {name: self.read(servo_id, name) for name in REGISTERS}

    def write(self, servo_id, name, value, accept_ids=None):
        """Write one register without changing the lock.

        Parameters
        ----------
        servo_id : int
            Target ID.
        name : str
            Register name from ``protocol.REGISTERS``.
        value : int
            Value to write.
        accept_ids : collection of int or None, optional
            IDs accepted as the replier.
        """
        reg = REGISTERS[name]
        if not reg.writable:
            raise ValueError(f"{reg.label} cannot be written by this tool.")
        data = protocol.encode_value(reg, value)
        self._request(protocol.write_packet(servo_id, reg.address, data),
                      servo_id, accept_ids)

    def _verify(self, servo_id, name, expected, tolerance=0):
        """Read a register back and compare it with the expected value.

        Parameters
        ----------
        servo_id : int
            Target ID.
        name : str
            Register name.
        expected : int
            Value that should be stored.
        tolerance : int, optional
            Largest accepted difference.
        """
        actual = self.read(servo_id, name)
        if abs(actual - expected) > tolerance:
            raise VerifyError(
                f"Could not confirm the written value of "
                f"{REGISTERS[name].label}: expected {expected}, read "
                f"{actual}. Read the servo again.")

    def write_eeprom(self, servo_id, name, value):
        """Store a value that is kept after power off, and verify it.

        The memory is unlocked, written, locked again and read back.

        Parameters
        ----------
        servo_id : int
            Target ID.
        name : str
            Register name of an EEPROM register.
        value : int
            Value to store.
        """
        reg = REGISTERS[name]
        if not reg.eeprom:
            raise ValueError(f"{reg.label} is not kept after power off.")
        if name in ("id", "baud_rate"):
            raise ValueError(f"Use the dedicated method to change {name}.")
        self.write(servo_id, "lock", UNLOCKED)
        self.write(servo_id, name, value)
        self.write(servo_id, "lock", LOCKED)
        self._verify(servo_id, name, value)
        self._verify(servo_id, "lock", LOCKED)

    def change_id(self, old_id, new_id):
        """Change the ID of a servo.

        Only one servo with ``old_id`` may be on the bus, and ``new_id``
        must be free.

        Parameters
        ----------
        old_id : int
            Present ID.
        new_id : int
            New ID.
        """
        if old_id == new_id:
            raise ValueError("The new ID is the same as the present ID.")
        protocol.encode_value(REGISTERS["id"], new_id)
        if self.ping(new_id):
            raise BusError(
                "This ID is already in use. Choose a different ID.")
        if not self.ping(old_id):
            raise NoReplyError(
                "No reply from the servo. Check the wiring, power, baud "
                "rate and ID.")
        self.write(old_id, "lock", UNLOCKED)
        # The reply may already carry the new ID.
        self.write(old_id, "id", new_id, accept_ids=(old_id, new_id))
        self.write(new_id, "lock", LOCKED)
        self._verify(new_id, "id", new_id)
        self._verify(new_id, "lock", LOCKED)

    def change_baud_rate(self, servo_id, code):
        """Change the baud rate of a servo and follow it on the port.

        Parameters
        ----------
        servo_id : int
            Target ID.
        code : int
            Baud rate code, a key of ``protocol.BAUD_RATES``.
        """
        if code not in protocol.BAUD_RATES:
            raise ValueError(f"Unknown baud rate code: {code}")
        new_rate = protocol.BAUD_RATES[code]
        if new_rate == self.baudrate:
            raise ValueError("The servo already uses this baud rate.")
        self.write(servo_id, "lock", UNLOCKED)
        # The reply is still sent at the old rate.
        self.write(servo_id, "baud_rate", code)
        self.baudrate = new_rate
        self.write(servo_id, "lock", LOCKED)
        self._verify(servo_id, "baud_rate", code)
        self._verify(servo_id, "lock", LOCKED)

    def write_goal(self, servo_id, position, speed):
        """Set the goal position and speed in one write.

        Parameters
        ----------
        servo_id : int
            Target ID.
        position : int
            Goal position in encoder steps.
        speed : int
            Goal speed in steps per second.
        """
        data = (protocol.encode_value(REGISTERS["goal_position"], position)
                + protocol.encode_value(REGISTERS["goal_time"], 0)
                + protocol.encode_value(REGISTERS["goal_speed"], speed))
        self._request(
            protocol.write_packet(
                servo_id, REGISTERS["goal_position"].address, data),
            servo_id)

    def hold(self, servo_id, torque_limit, acceleration, speed):
        """Turn the torque on without moving the shaft.

        The motion settings are written first and the goal is set to the
        present position, so the servo does not jump.

        Parameters
        ----------
        servo_id : int
            Target ID.
        torque_limit : int
            Torque limit in 0.1 % units.
        acceleration : int
            Acceleration in 100 step/s^2 units.
        speed : int
            Goal speed in steps per second.

        Returns
        -------
        int
            The position that is held.
        """
        position = self.read(servo_id, "present_position")
        self.write(servo_id, "torque_limit", torque_limit)
        self.write(servo_id, "acceleration", acceleration)
        self.write_goal(servo_id, position, speed)
        self.write(servo_id, "torque_enable", 1)
        return position

    def move_to(self, servo_id, position, speed):
        """Move to a position inside the angle limits.

        Parameters
        ----------
        servo_id : int
            Target ID.
        position : int
            Goal position in encoder steps.
        speed : int
            Goal speed in steps per second.
        """
        low = self.read(servo_id, "min_angle")
        high = self.read(servo_id, "max_angle")
        if not low <= position <= high:
            raise ValueError(
                f"The position {position} is outside the angle limits "
                f"({low} to {high}).")
        if not self.read(servo_id, "torque_enable"):
            raise BusError("Turn the torque on before moving.")
        self.write_goal(servo_id, position, speed)

    def torque_off(self, servo_id):
        """Turn the torque off.

        Parameters
        ----------
        servo_id : int
            Target ID.
        """
        self.write(servo_id, "torque_enable", 0)

    def restore(self, servo_id, plan):
        """Write back the settings listed in a restore plan.

        Parameters
        ----------
        servo_id : int
            Present ID of the servo.
        plan : list of tuple
            ``(name, current_value, saved_value)`` from
            ``backup.restore_plan``, in the order to write.

        Returns
        -------
        int
            ID of the servo after the restore.
        """
        for name, _current, value in plan:
            if name == "baud_rate":
                self.change_baud_rate(servo_id, value)
            elif name == "id":
                self.change_id(servo_id, value)
                servo_id = value
            else:
                self.write_eeprom(servo_id, name, value)
        return servo_id

    def calibrate_center(self, servo_id):
        """Store the present position as the center position.

        The servo must not be holding torque, so that the shaft does
        not move.

        Parameters
        ----------
        servo_id : int
            Target ID.
        """
        if self.read(servo_id, "torque_enable"):
            raise BusError(
                "Turn the torque off before setting the center.")
        self.write(servo_id, "lock", UNLOCKED)
        self._request(
            protocol.write_packet(
                servo_id, REGISTERS["torque_enable"].address,
                [protocol.CALIBRATE_CENTER]),
            servo_id)
        self.write(servo_id, "lock", LOCKED)
        self._verify(servo_id, "present_position", protocol.POSITION_CENTER,
                     tolerance=CENTER_TOLERANCE)
        self._verify(servo_id, "lock", LOCKED)
