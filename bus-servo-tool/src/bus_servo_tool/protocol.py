"""Packet format and memory map of FF FF protocol serial bus servos.

An instruction packet is ``FF FF ID LEN INST PARAM... CHK`` where ``LEN``
is the number of parameters plus two and
``CHK = ~(ID + LEN + INST + PARAM...) & 0xFF``. A reply packet has the
same layout with an error byte in place of ``INST``. Two-byte values are
sent low byte first.
"""

from dataclasses import dataclass

HEADER = b"\xff\xff"
BROADCAST_ID = 0xFE
MAX_ID = 253

INST_PING = 0x01
INST_READ = 0x02
INST_WRITE = 0x03
INST_SYNC_WRITE = 0x83

# Baud rate code stored in the servo -> bits per second.
BAUD_RATES = {
    0: 1_000_000,
    1: 500_000,
    2: 250_000,
    3: 128_000,
    4: 115_200,
    5: 76_800,
    6: 57_600,
    7: 38_400,
}

POSITION_CENTER = 2048
# Writing this value to the torque register stores the present position
# as the center position.
CALIBRATE_CENTER = 128

# Bits of the error byte in a reply.
ERROR_BITS = {
    0: "input voltage",
    1: "angle sensor",
    2: "temperature",
    3: "current",
    4: "angle limit",
    5: "overload",
}


@dataclass(frozen=True)
class Register:
    """One entry of the servo memory map.

    Attributes
    ----------
    name : str
        Identifier used by the tool.
    address : int
        First memory address.
    size : int
        Number of bytes (1 or 2).
    eeprom : bool
        True if the value is kept after power off. Such values can only
        be stored while the memory is unlocked.
    writable : bool
        True if the tool may write the register.
    minimum : int
        Smallest value the tool accepts.
    maximum : int
        Largest value the tool accepts.
    sign_bit : int or None
        Bit that holds the sign in sign-magnitude encoding, or None for
        unsigned values.
    label : str
        Short description shown to the user.
    """

    name: str
    address: int
    size: int
    eeprom: bool
    writable: bool
    minimum: int
    maximum: int
    sign_bit: int | None
    label: str


_REGISTER_LIST = (
    Register("id", 5, 1, True, True, 0, MAX_ID, None, "ID"),
    Register("baud_rate", 6, 1, True, True, 0, 7, None, "Baud rate code"),
    Register("return_delay", 7, 1, True, False, 0, 254, None,
             "Return delay (2 us units)"),
    Register("response_level", 8, 1, True, False, 0, 1, None,
             "Response level"),
    Register("min_angle", 9, 2, True, True, 0, 4095, None,
             "Minimum angle limit"),
    Register("max_angle", 11, 2, True, True, 0, 4095, None,
             "Maximum angle limit"),
    Register("max_temperature", 13, 1, True, False, 0, 100, None,
             "Maximum temperature (C)"),
    Register("max_voltage", 14, 1, True, False, 0, 254, None,
             "Maximum input voltage (0.1 V)"),
    Register("min_voltage", 15, 1, True, False, 0, 254, None,
             "Minimum input voltage (0.1 V)"),
    Register("max_torque", 16, 2, True, True, 0, 1000, None,
             "Maximum torque (0.1 %)"),
    Register("position_offset", 31, 2, True, True, -2047, 2047, 11,
             "Position offset"),
    Register("mode", 33, 1, True, False, 0, 3, None, "Operating mode"),
    Register("torque_enable", 40, 1, False, True, 0, 1, None,
             "Torque enable"),
    Register("acceleration", 41, 1, False, True, 0, 254, None,
             "Acceleration (100 step/s^2)"),
    Register("goal_position", 42, 2, False, True, 0, 4095, None,
             "Goal position"),
    Register("goal_time", 44, 2, False, True, 0, 0xFFFF, None,
             "Goal time"),
    Register("goal_speed", 46, 2, False, True, 0, 0x7FFF, None,
             "Goal speed (step/s)"),
    Register("torque_limit", 48, 2, False, True, 0, 1000, None,
             "Torque limit (0.1 %)"),
    Register("lock", 55, 1, False, True, 0, 1, None, "Memory lock"),
    Register("present_position", 56, 2, False, False, 0, 4095, None,
             "Present position"),
    Register("present_speed", 58, 2, False, False, -0x7FFF, 0x7FFF, 15,
             "Present speed (step/s)"),
    Register("present_load", 60, 2, False, False, 0, 0xFFFF, None,
             "Present load (raw)"),
    Register("present_voltage", 62, 1, False, False, 0, 254, None,
             "Present voltage (0.1 V)"),
    Register("present_temperature", 63, 1, False, False, 0, 254, None,
             "Present temperature (C)"),
    Register("status", 65, 1, False, False, 0, 255, None, "Status"),
    Register("moving", 66, 1, False, False, 0, 1, None, "Moving"),
)

REGISTERS = {reg.name: reg for reg in _REGISTER_LIST}


def checksum(body):
    """Return the checksum of a packet body.

    Parameters
    ----------
    body : sequence of int
        Bytes from the ID to the last parameter.

    Returns
    -------
    int
        Inverted low byte of the sum.
    """
    return (~sum(body)) & 0xFF


def make_packet(servo_id, instruction, params=()):
    """Build an instruction packet.

    Parameters
    ----------
    servo_id : int
        Target ID, or ``BROADCAST_ID``.
    instruction : int
        Instruction code, such as ``INST_READ``.
    params : sequence of int, optional
        Parameter bytes.

    Returns
    -------
    bytes
        Complete packet including header and checksum.
    """
    if not 0 <= servo_id <= BROADCAST_ID:
        raise ValueError(f"Invalid servo ID: {servo_id}")
    body = [servo_id, len(params) + 2, instruction, *params]
    if any(not 0 <= b <= 0xFF for b in body):
        raise ValueError("Packet bytes must be between 0 and 255.")
    return HEADER + bytes(body + [checksum(body)])


def ping_packet(servo_id):
    """Build a PING packet.

    Parameters
    ----------
    servo_id : int
        Target ID.

    Returns
    -------
    bytes
        PING packet.
    """
    return make_packet(servo_id, INST_PING)


def read_packet(servo_id, address, length):
    """Build a READ packet.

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
        READ packet.
    """
    return make_packet(servo_id, INST_READ, [address, length])


def write_packet(servo_id, address, data):
    """Build a WRITE packet.

    Parameters
    ----------
    servo_id : int
        Target ID.
    address : int
        First memory address.
    data : bytes-like
        Bytes to write.

    Returns
    -------
    bytes
        WRITE packet.
    """
    return make_packet(servo_id, INST_WRITE, [address, *data])


def encode_value(register, value):
    """Convert a value to the bytes stored in a register.

    Parameters
    ----------
    register : Register
        Target register.
    value : int
        Value to store.

    Returns
    -------
    bytes
        Encoded bytes, low byte first.
    """
    if not register.minimum <= value <= register.maximum:
        raise ValueError(
            f"{register.label} must be between {register.minimum} "
            f"and {register.maximum}.")
    raw = abs(value)
    if value < 0:
        raw |= 1 << register.sign_bit
    return raw.to_bytes(register.size, "little")


def decode_value(register, data):
    """Convert register bytes to a value.

    Parameters
    ----------
    register : Register
        Source register.
    data : bytes-like
        Bytes read from the register, low byte first.

    Returns
    -------
    int
        Decoded value.
    """
    if len(data) != register.size:
        raise ValueError(
            f"{register.label} needs {register.size} bytes, "
            f"got {len(data)}.")
    raw = int.from_bytes(bytes(data), "little")
    if register.sign_bit is not None and raw & (1 << register.sign_bit):
        return -(raw & ~(1 << register.sign_bit))
    return raw


def describe_error(error):
    """List the problems reported by a reply error byte.

    Parameters
    ----------
    error : int
        Error byte of a reply.

    Returns
    -------
    list of str
        Names of the set bits; unknown bits are listed by number.
    """
    names = []
    for bit in range(8):
        if error & (1 << bit):
            names.append(ERROR_BITS.get(bit, f"bit {bit}"))
    return names


@dataclass(frozen=True)
class Reply:
    """A reply packet.

    Attributes
    ----------
    servo_id : int
        ID of the replying servo.
    error : int
        Error byte.
    params : bytes
        Returned data.
    """

    servo_id: int
    error: int
    params: bytes


class PacketParser:
    """Split a received byte stream into reply packets.

    Attributes
    ----------
    buffer : bytearray
        Bytes received but not yet parsed.
    dropped : int
        Number of frames dropped because of a wrong length or checksum.
    """

    def __init__(self):
        """Create an empty parser."""
        self.buffer = bytearray()
        self.dropped = 0

    def feed(self, data):
        """Add received bytes and return the complete replies.

        Parameters
        ----------
        data : bytes-like
            Newly received bytes.

        Returns
        -------
        list of Reply
            Valid replies found so far, in arrival order.
        """
        self.buffer.extend(data)
        replies = []
        while True:
            start = self.buffer.find(HEADER)
            if start < 0:
                # Keep the last byte; it may be the first header byte.
                del self.buffer[:-1]
                return replies
            del self.buffer[:start]
            if len(self.buffer) < 4:
                return replies
            length = self.buffer[3]
            if length < 2:
                self.dropped += 1
                del self.buffer[:1]
                continue
            total = length + 4
            if len(self.buffer) < total:
                return replies
            frame = bytes(self.buffer[:total])
            if checksum(frame[2:-1]) != frame[-1]:
                self.dropped += 1
                del self.buffer[:1]
                continue
            replies.append(Reply(frame[2], frame[4], frame[5:-1]))
            del self.buffer[:total]
