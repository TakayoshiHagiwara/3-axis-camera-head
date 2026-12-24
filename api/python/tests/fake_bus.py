"""Simulated servos on a serial port, for tests without hardware."""

import serial

from three_axis_camera_head import protocol

MEMORY_SIZE = 70


class FakeServo:
    """A servo that obeys READ, WRITE and SYNC WRITE packets.

    Parameters
    ----------
    servo_id : int
        ID of the servo.
    position : int, optional
        Present position in steps.

    Attributes
    ----------
    memory : bytearray
        Memory map.
    error : int
        Error byte put in every reply.
    steps_per_read : int
        How far the servo turns toward its goal each time its memory is
        read while the torque is on. 0 is a stuck servo.
    """

    def __init__(self, servo_id, position=2048):
        """Create a servo with the torque off."""
        self.servo_id = servo_id
        self.memory = bytearray(MEMORY_SIZE)
        self.error = 0
        self.steps_per_read = 50
        self.set_word(protocol.ADDR_PRESENT_POSITION, position)

    def word(self, address):
        """Return a two-byte value from the memory.

        Parameters
        ----------
        address : int
            Address of the low byte.

        Returns
        -------
        int
            Stored value.
        """
        return self.memory[address] | (self.memory[address + 1] << 8)

    def set_word(self, address, value):
        """Store a two-byte value in the memory.

        Parameters
        ----------
        address : int
            Address of the low byte.
        value : int
            Value to store.
        """
        self.write(address, [value & 0xFF, value >> 8])

    def write(self, address, data):
        """Store bytes in the memory.

        Parameters
        ----------
        address : int
            First address.
        data : sequence of int
            Bytes to store.
        """
        self.memory[address:address + len(data)] = bytes(data)

    def turn(self):
        """Turn toward the goal if the torque is on."""
        if not self.memory[protocol.ADDR_TORQUE_ENABLE]:
            return
        position = self.word(protocol.ADDR_PRESENT_POSITION)
        distance = self.word(protocol.ADDR_GOAL_POSITION) - position
        limit = self.steps_per_read
        self.set_word(protocol.ADDR_PRESENT_POSITION,
                      position + max(-limit, min(limit, distance)))

    def reply(self, data=b""):
        """Build a reply packet.

        Parameters
        ----------
        data : bytes, optional
            Returned data.

        Returns
        -------
        bytes
            Reply packet.
        """
        body = [self.servo_id, len(data) + 2, self.error, *data]
        return protocol.HEADER + bytes([*body, protocol.checksum(body)])


class FakePort:
    """A serial port shared by several fake servos.

    It has the part of the ``serial.Serial`` interface that the API uses.

    Parameters
    ----------
    servos : list of FakeServo
        Servos on the bus.

    Attributes
    ----------
    sent : list of bytes
        Packets written to the port.
    is_open : bool
        False after ``close``.
    unplugged : bool
        Set to True to make every write fail.
    """

    def __init__(self, servos):
        """Create an open port."""
        self.servos = servos
        self.sent = []
        self.is_open = True
        self.unplugged = False
        self._received = bytearray()

    def close(self):
        """Close the port."""
        self.is_open = False

    @property
    def in_waiting(self):
        """int: Number of received bytes not yet read."""
        return len(self._received)

    def reset_input_buffer(self):
        """Drop the received bytes."""
        self._received.clear()

    def read(self, size=1):
        """Return up to ``size`` received bytes.

        Parameters
        ----------
        size : int, optional
            Largest number of bytes.

        Returns
        -------
        bytes
            Received bytes, possibly empty.
        """
        data = bytes(self._received[:size])
        del self._received[:size]
        return data

    def write(self, packet):
        """Deliver a packet to the servos and collect their replies.

        A packet with a wrong length or checksum is ignored, as a real
        servo does.

        Parameters
        ----------
        packet : bytes
            Instruction packet.
        """
        if self.unplugged:
            raise serial.SerialException("unplugged")
        self.sent.append(bytes(packet))
        if len(packet) != packet[3] + 4:
            return
        if protocol.checksum(packet[2:-1]) != packet[-1]:
            return
        target, instruction, params = packet[2], packet[4], packet[5:-1]
        for servo in self.servos:
            if instruction == protocol.INST_SYNC_WRITE:
                self._sync_write(servo, params)
            elif target == servo.servo_id:
                self._received += self._execute(servo, instruction, params)
            elif target == protocol.BROADCAST_ID:
                self._execute(servo, instruction, params)

    @staticmethod
    def _sync_write(servo, params):
        """Apply the part of a SYNC WRITE meant for one servo.

        Parameters
        ----------
        servo : FakeServo
            Servo that received the packet.
        params : bytes
            Address, data length, then the ID and data of each servo.
        """
        address, length = params[0], params[1]
        for i in range(2, len(params), length + 1):
            if params[i] == servo.servo_id:
                servo.write(address, params[i + 1:i + 1 + length])

    @staticmethod
    def _execute(servo, instruction, params):
        """Run a READ or WRITE on one servo.

        Parameters
        ----------
        servo : FakeServo
            Target servo.
        instruction : int
            Instruction code.
        params : bytes
            Parameters.

        Returns
        -------
        bytes
            Reply packet.
        """
        if instruction == protocol.INST_READ:
            address, length = params
            servo.turn()
            return servo.reply(bytes(
                servo.memory[address:address + length]))
        if instruction == protocol.INST_WRITE:
            servo.write(params[0], params[1:])
            return servo.reply()
        raise ValueError(f"Unsupported instruction: {instruction}")
