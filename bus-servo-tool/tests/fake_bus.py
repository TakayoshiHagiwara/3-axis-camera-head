"""Simulated servos on a serial port, for tests without hardware."""

from bus_servo_tool import protocol
from bus_servo_tool.protocol import REGISTERS

MEMORY_SIZE = 70


class FakeServo:
    """A servo that answers PING, READ and WRITE packets.

    Parameters
    ----------
    servo_id : int
        Initial ID.
    baud_code : int, optional
        Initial baud rate code.
    position : int, optional
        Raw shaft position before any offset.

    Attributes
    ----------
    memory : bytearray
        Memory map.
    locked_eeprom_writes : int
        Number of EEPROM writes made while the memory was locked.
    """

    def __init__(self, servo_id, baud_code=0, position=1):
        """Create a servo with locked memory and torque off."""
        self.memory = bytearray(MEMORY_SIZE)
        self.raw_position = position
        self.locked_eeprom_writes = 0
        self.set("id", servo_id)
        self.set("baud_rate", baud_code)
        self.set("response_level", 1)
        self.set("max_angle", 4095)
        self.set("max_temperature", 70)
        self.set("max_voltage", 140)
        self.set("min_voltage", 50)
        self.set("max_torque", 1000)
        self.set("lock", 1)
        self.set("present_voltage", 122)
        self.set("present_temperature", 30)
        self.update_position()

    def get(self, name):
        """Return a register value.

        Parameters
        ----------
        name : str
            Register name.

        Returns
        -------
        int
            Decoded value.
        """
        reg = REGISTERS[name]
        return protocol.decode_value(
            reg, self.memory[reg.address:reg.address + reg.size])

    def set(self, name, value):
        """Store a register value directly.

        Parameters
        ----------
        name : str
            Register name.
        value : int
            Value to store.
        """
        reg = REGISTERS[name]
        data = protocol.encode_value(reg, value)
        self.memory[reg.address:reg.address + reg.size] = data

    @property
    def servo_id(self):
        """int: Present ID."""
        return self.get("id")

    @property
    def baudrate(self):
        """int: Present baud rate in bits per second."""
        return protocol.BAUD_RATES[self.get("baud_rate")]

    def update_position(self):
        """Apply the offset to the raw position."""
        position = (self.raw_position - self.get("position_offset")) % 4096
        self.set("present_position", position)

    def handle(self, servo_id, instruction, params):
        """Process one instruction addressed to this servo.

        Parameters
        ----------
        servo_id : int
            ID in the packet.
        instruction : int
            Instruction code.
        params : bytes
            Parameters.

        Returns
        -------
        bytes or None
            Reply packet, or None if the servo stays silent.
        """
        reply_id = self.servo_id
        if instruction == protocol.INST_PING:
            data = b""
        elif instruction == protocol.INST_READ:
            address, length = params
            data = bytes(self.memory[address:address + length])
        elif instruction == protocol.INST_WRITE:
            self.write_memory(params[0], params[1:])
            data = b""
        else:
            return None
        if servo_id == protocol.BROADCAST_ID:
            return None
        body = [reply_id, len(data) + 2, 0, *data]
        return protocol.HEADER + bytes(body + [protocol.checksum(body)])

    def write_memory(self, address, data):
        """Write bytes as a servo does.

        Parameters
        ----------
        address : int
            First address.
        data : bytes
            Bytes to write.
        """
        torque = REGISTERS["torque_enable"].address
        if address == torque and data[0] == protocol.CALIBRATE_CENTER:
            offset = self.raw_position - protocol.POSITION_CENTER
            self.set("position_offset", offset)
            self.update_position()
            return
        for i, value in enumerate(data):
            addr = address + i
            if addr < REGISTERS["torque_enable"].address and self.get("lock"):
                self.locked_eeprom_writes += 1
            self.memory[addr] = value
        offset = REGISTERS["position_offset"].address
        if address <= offset + 1 and address + len(data) > offset:
            self.update_position()


class FakePort:
    """A serial port shared by several fake servos.

    Parameters
    ----------
    servos : list of FakeServo
        Servos on the bus.
    baudrate : int, optional
        Initial port baud rate.

    Attributes
    ----------
    sent : list of bytes
        Packets written to the port.
    """

    def __init__(self, servos, baudrate=1_000_000):
        """Create the port."""
        self.servos = servos
        self.baudrate = baudrate
        self.sent = []
        self._rx = bytearray()

    @property
    def in_waiting(self):
        """int: Number of received bytes not yet read."""
        return len(self._rx)

    def reset_input_buffer(self):
        """Drop received bytes."""
        self._rx.clear()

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
        data = bytes(self._rx[:size])
        del self._rx[:size]
        return data

    def write(self, packet):
        """Deliver a packet to the servos and collect their replies.

        Parameters
        ----------
        packet : bytes
            Instruction packet.
        """
        self.sent.append(bytes(packet))
        servo_id, _, instruction = packet[2], packet[3], packet[4]
        params = bytes(packet[5:-1])
        for servo in self.servos:
            # A servo only hears packets sent at its own baud rate.
            if servo.baudrate != self.baudrate:
                continue
            if servo_id not in (servo.servo_id, protocol.BROADCAST_ID):
                continue
            reply = servo.handle(servo_id, instruction, params)
            if reply:
                self._rx.extend(reply)
