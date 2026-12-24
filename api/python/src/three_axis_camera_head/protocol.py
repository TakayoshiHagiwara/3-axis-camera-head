"""Packet format of FF FF protocol serial bus servos.

An instruction packet is ``FF FF ID LEN INST PARAM... CHK`` where ``LEN``
is the number of parameters plus two and
``CHK = ~(ID + LEN + INST + PARAM...) & 0xFF``. A reply packet has the
same layout with an error byte in place of ``INST``. Two-byte values are
sent low byte first.

This module only builds and parses bytes. It does not open a port.
"""

from dataclasses import dataclass

HEADER = b"\xff\xff"
BROADCAST_ID = 0xFE

INST_READ = 0x02
INST_WRITE = 0x03
INST_SYNC_WRITE = 0x83

# Memory addresses. The goal position is followed by the goal time and
# the goal speed, so the three can be written together.
ADDR_TORQUE_ENABLE = 40
ADDR_ACCELERATION = 41
ADDR_GOAL_POSITION = 42
ADDR_TORQUE_LIMIT = 48
ADDR_PRESENT_POSITION = 56

POSITION_MAX = 4095
SPEED_MAX = 0x7FFF

# Bits of the error byte in a reply.
ERROR_BITS = {
    0: "input voltage",
    1: "angle sensor",
    2: "temperature",
    3: "current",
    4: "angle limit",
    5: "overload",
}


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


def encode_word(value):
    """Convert a value to two bytes, low byte first.

    Parameters
    ----------
    value : int
        Value from 0 to 65535.

    Returns
    -------
    bytes
        Two bytes.
    """
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"Value outside 0 to 65535: {value}")
    return value.to_bytes(2, "little")


def decode_word(data):
    """Convert two bytes, low byte first, to a value.

    Parameters
    ----------
    data : bytes-like
        Two bytes.

    Returns
    -------
    int
        Value from 0 to 65535.
    """
    if len(data) != 2:
        raise ValueError(f"Expected 2 bytes, got {len(data)}.")
    return int.from_bytes(data, "little")


def goal_data(position, speed):
    """Build the bytes stored from the goal position to the goal speed.

    Parameters
    ----------
    position : int
        Goal position in steps, from 0 to ``POSITION_MAX``.
    speed : int
        Goal speed in steps per second, from 1 to ``SPEED_MAX``.

    Returns
    -------
    bytes
        Goal position, goal time (always 0) and goal speed.
    """
    if not 0 <= position <= POSITION_MAX:
        raise ValueError(
            f"Goal position outside 0 to {POSITION_MAX}: {position}")
    if not 1 <= speed <= SPEED_MAX:
        raise ValueError(f"Goal speed outside 1 to {SPEED_MAX}: {speed}")
    return encode_word(position) + encode_word(0) + encode_word(speed)


def make_packet(servo_id, instruction, params):
    """Build an instruction packet.

    Parameters
    ----------
    servo_id : int
        Target ID, or ``BROADCAST_ID``.
    instruction : int
        Instruction code, such as ``INST_READ``.
    params : sequence of int
        Parameter bytes.

    Returns
    -------
    bytes
        Complete packet including header and checksum.
    """
    if not 0 <= servo_id <= BROADCAST_ID:
        raise ValueError(f"Invalid servo ID: {servo_id}")
    body = bytes([servo_id, len(params) + 2, instruction, *params])
    return HEADER + body + bytes([checksum(body)])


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


def sync_write_packet(address, data_by_id):
    """Build a SYNC WRITE packet, which several servos obey at once.

    The packet is a broadcast, so no servo replies to it.

    Parameters
    ----------
    address : int
        First memory address, the same for all servos.
    data_by_id : dict of int to bytes
        Servo ID -> bytes to write. All values have the same length.

    Returns
    -------
    bytes
        SYNC WRITE packet.
    """
    lengths = {len(data) for data in data_by_id.values()}
    if len(lengths) != 1:
        raise ValueError(
            "SYNC WRITE needs data of one common length for every servo.")
    params = [address, lengths.pop()]
    for servo_id, data in data_by_id.items():
        params += [servo_id, *data]
    return make_packet(BROADCAST_ID, INST_SYNC_WRITE, params)


def describe_error(error):
    """List the problems reported by the error byte of a reply.

    Parameters
    ----------
    error : int
        Error byte.

    Returns
    -------
    list of str
        Names of the set bits; unknown bits are listed by number.
    """
    return [ERROR_BITS.get(bit, f"bit {bit}")
            for bit in range(8) if error & (1 << bit)]


@dataclass(frozen=True)
class Reply:
    """A reply packet.

    Attributes
    ----------
    servo_id : int
        ID of the replying servo.
    error : int
        Error byte; 0 means no problem.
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
