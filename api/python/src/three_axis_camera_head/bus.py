"""Request and reply handling on a half-duplex servo bus.

``ServoBus`` sends one instruction at a time and waits for the reply
before the next one, so replies never overlap.
"""

import time

from . import protocol


class HeadError(Exception):
    """Base class of the errors reported by the servos or the bus."""


class NoReplyError(HeadError):
    """A servo did not reply in time.

    Parameters
    ----------
    servo_id : int
        ID of the servo.
    """

    def __init__(self, servo_id):
        """Store the ID and build the message."""
        self.servo_id = servo_id
        super().__init__(
            f"No reply from servo {servo_id}. Check the wiring, the "
            "power supply, the baud rate and the ID.")


class ServoError(HeadError):
    """A servo reported a problem in its reply.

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
        super().__init__(f"Servo {servo_id} reported: {problems}.")


class ServoBus:
    """Talk to servos through an open serial port.

    Parameters
    ----------
    port : serial.Serial
        Open port.
    reply_timeout_s : float
        Seconds to wait for a reply.
    """

    def __init__(self, port, reply_timeout_s):
        """Store the port and the timeout."""
        self.port = port
        self.reply_timeout_s = reply_timeout_s

    def read(self, servo_id, address, length):
        """Read bytes from the memory of a servo.

        Parameters
        ----------
        servo_id : int
            Target ID.
        address : int
            First memory address.
        length : int
            Number of bytes to read.

        Returns
        -------
        bytes
            The bytes read.
        """
        return self._request(
            servo_id, protocol.read_packet(servo_id, address, length),
            length)

    def write(self, servo_id, address, data):
        """Write bytes to the memory of a servo and wait for its reply.

        Parameters
        ----------
        servo_id : int
            Target ID.
        address : int
            First memory address.
        data : bytes-like
            Bytes to write.
        """
        self._request(
            servo_id, protocol.write_packet(servo_id, address, data), 0)

    def write_all(self, address, data):
        """Write the same bytes to every servo at once.

        The servos do not reply, so a lost packet is not noticed.

        Parameters
        ----------
        address : int
            First memory address.
        data : bytes-like
            Bytes to write.
        """
        self.port.write(
            protocol.write_packet(protocol.BROADCAST_ID, address, data))

    def sync_write(self, address, data_by_id):
        """Write different bytes to several servos at once.

        The servos do not reply, so a lost packet is not noticed.

        Parameters
        ----------
        address : int
            First memory address, the same for all servos.
        data_by_id : dict of int to bytes
            Servo ID -> bytes to write.
        """
        self.port.write(protocol.sync_write_packet(address, data_by_id))

    def _request(self, servo_id, packet, length):
        """Send a packet and wait for the matching reply.

        Bytes left over from an earlier request are dropped first.

        Parameters
        ----------
        servo_id : int
            Target ID.
        packet : bytes
            Instruction packet.
        length : int
            Number of data bytes in the expected reply.

        Returns
        -------
        bytes
            Data of the reply.
        """
        self.port.reset_input_buffer()
        self.port.write(packet)
        parser = protocol.PacketParser()
        deadline = time.monotonic() + self.reply_timeout_s
        while time.monotonic() < deadline:
            data = self.port.read(self.port.in_waiting or 1)
            for reply in parser.feed(data):
                if reply.servo_id != servo_id:
                    continue
                if reply.error:
                    raise ServoError(servo_id, reply.error)
                if len(reply.params) == length:
                    return reply.params
        raise NoReplyError(servo_id)
