"""Tests of packet building and parsing.

The expected bytes are written out in full, so that an implementation in
another language can be checked against the same packets.
"""

import pytest
from fake_bus import FakePort, FakeServo

from three_axis_camera_head import protocol


def test_read_packet():
    """A position read has the expected bytes for each servo."""
    address = protocol.ADDR_PRESENT_POSITION
    assert protocol.read_packet(1, address, 2) == bytes.fromhex(
        "FF FF 01 04 02 38 02 BE")
    assert protocol.read_packet(2, address, 2) == bytes.fromhex(
        "FF FF 02 04 02 38 02 BD")


def test_write_packet():
    """Turning the torque on has the expected bytes."""
    packet = protocol.write_packet(1, protocol.ADDR_TORQUE_ENABLE, [1])
    assert packet == bytes.fromhex("FF FF 01 04 03 28 01 CE")


def test_sync_write_packet():
    """Three goals at 2048 steps and 3000 steps/s fit in one packet."""
    data = protocol.goal_data(2048, 3000)
    packet = protocol.sync_write_packet(
        protocol.ADDR_GOAL_POSITION, {1: data, 2: data, 3: data})
    assert packet == bytes.fromhex(
        "FF FF FE 19 83 2A 06 "
        "01 00 08 00 00 B8 0B "
        "02 00 08 00 00 B8 0B "
        "03 00 08 00 00 B8 0B "
        "CE")


@pytest.mark.parametrize("data_by_id", [
    {},
    {1: b"\x00\x08", 2: b"\x00"},
])
def test_sync_write_rejects_bad_data(data_by_id):
    """No servo, or data of different lengths, is refused."""
    with pytest.raises(ValueError):
        protocol.sync_write_packet(protocol.ADDR_GOAL_POSITION, data_by_id)


@pytest.mark.parametrize("position, speed", [
    (-1, 3000),
    (4096, 3000),
    (2048, 0),
    (2048, 0x8000),
])
def test_goal_data_rejects_out_of_range(position, speed):
    """A position or speed the servo cannot take is refused."""
    with pytest.raises(ValueError):
        protocol.goal_data(position, speed)


def test_packet_rejects_invalid_id():
    """An ID above the broadcast ID is refused."""
    with pytest.raises(ValueError):
        protocol.read_packet(255, protocol.ADDR_PRESENT_POSITION, 2)


def test_word_round_trip():
    """Two-byte values are stored low byte first."""
    assert protocol.encode_word(1304) == b"\x18\x05"
    assert protocol.decode_word(b"\x18\x05") == 1304


@pytest.mark.parametrize("value", [-1, 0x10000])
def test_encode_word_rejects_out_of_range(value):
    """Values that do not fit in two bytes are refused."""
    with pytest.raises(ValueError):
        protocol.encode_word(value)


def test_decode_word_rejects_wrong_length():
    """A reply that is too short is not taken as a value."""
    with pytest.raises(ValueError):
        protocol.decode_word(b"\x18")


def test_parser_reads_reply():
    """A reply gives the ID, the error byte and the data."""
    parser = protocol.PacketParser()
    replies = parser.feed(bytes.fromhex("FF FF 01 04 00 18 05 DD"))
    assert replies == [protocol.Reply(1, 0, b"\x18\x05")]


def test_parser_handles_split_and_noise():
    """A reply split across reads and after noise is found."""
    parser = protocol.PacketParser()
    reply = bytes.fromhex("FF FF 02 02 00 FB")
    assert parser.feed(b"\x00\x13" + reply[:3]) == []
    assert parser.feed(reply[3:]) == [protocol.Reply(2, 0, b"")]


def test_parser_drops_bad_checksum():
    """A frame with a wrong checksum is dropped and counted."""
    parser = protocol.PacketParser()
    bad = bytes.fromhex("FF FF 01 02 00 00")
    good = bytes.fromhex("FF FF 01 02 00 FC")
    assert parser.feed(bad + good) == [protocol.Reply(1, 0, b"")]
    assert parser.dropped == 1


def test_describe_error():
    """Each set bit of the error byte is named."""
    assert protocol.describe_error(0) == []
    assert protocol.describe_error(0b1100001) == [
        "input voltage", "overload", "bit 6"]


def test_fake_servos_receive_sync_write():
    """Each servo takes its own goal and none of them replies."""
    servos = [FakeServo(1), FakeServo(2), FakeServo(3)]
    port = FakePort(servos)
    port.write(protocol.sync_write_packet(protocol.ADDR_GOAL_POSITION, {
        1: protocol.goal_data(1900, 3000),
        2: protocol.goal_data(2048, 3000),
        3: protocol.goal_data(2200, 500),
    }))
    goals = [s.word(protocol.ADDR_GOAL_POSITION) for s in servos]
    speeds = [s.word(protocol.ADDR_GOAL_POSITION + 4) for s in servos]
    assert goals == [1900, 2048, 2200]
    assert speeds == [3000, 3000, 500]
    assert port.in_waiting == 0


def test_fake_servo_answers_read_and_write():
    """Only the addressed servo replies."""
    servos = [FakeServo(1, position=1304), FakeServo(2, position=2100)]
    port = FakePort(servos)
    parser = protocol.PacketParser()
    port.write(protocol.read_packet(
        2, protocol.ADDR_PRESENT_POSITION, 2))
    reply, = parser.feed(port.read(port.in_waiting))
    assert reply.servo_id == 2
    assert protocol.decode_word(reply.params) == 2100

    port.write(protocol.write_packet(1, protocol.ADDR_TORQUE_ENABLE, [1]))
    assert parser.feed(port.read(port.in_waiting)) == [
        protocol.Reply(1, 0, b"")]
    torque = [s.memory[protocol.ADDR_TORQUE_ENABLE] for s in servos]
    assert torque == [1, 0]
