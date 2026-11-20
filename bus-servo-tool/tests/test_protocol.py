"""Tests of packet building, parsing and value encoding."""

import pytest

from bus_servo_tool import protocol
from bus_servo_tool.protocol import REGISTERS


def test_read_packet_matches_protocol_example():
    """A position read of ID 1 matches the protocol manual."""
    packet = protocol.read_packet(1, 0x38, 2)
    assert packet == bytes.fromhex("FF FF 01 04 02 38 02 BE")


def test_ping_and_write_packets():
    """PING and a lock write have the expected checksums."""
    assert protocol.ping_packet(1) == bytes.fromhex("FF FF 01 02 01 FB")
    unlock = protocol.write_packet(1, 55, [0])
    assert unlock == bytes.fromhex("FF FF 01 04 03 37 00 C0")


def test_parser_reads_reply_example():
    """The example reply of the manual decodes to position 1304."""
    parser = protocol.PacketParser()
    replies = parser.feed(bytes.fromhex("FF FF 01 04 00 18 05 DD"))
    assert replies == [protocol.Reply(1, 0, bytes([0x18, 0x05]))]
    value = protocol.decode_value(REGISTERS["present_position"],
                                  replies[0].params)
    assert value == 1304


def test_parser_handles_split_and_noise():
    """Replies split across reads and surrounded by noise are found."""
    parser = protocol.PacketParser()
    reply = bytes.fromhex("FF FF 02 02 00 FB")
    assert parser.feed(b"\x00\x13" + reply[:3]) == []
    assert parser.feed(reply[3:]) == [protocol.Reply(2, 0, b"")]


def test_parser_drops_bad_checksum():
    """A frame with a wrong checksum is dropped and counted."""
    parser = protocol.PacketParser()
    good = bytes.fromhex("FF FF 01 02 00 FC")
    bad = bytes.fromhex("FF FF 01 02 00 00")
    assert parser.feed(bad + good) == [protocol.Reply(1, 0, b"")]
    assert parser.dropped == 1


@pytest.mark.parametrize("raw, value", [
    (0x07FF, 2047),
    (0x0FFF, -2047),
    (0x0000, 0),
])
def test_position_offset_sign_bit(raw, value):
    """The position offset uses bit 11 as the sign."""
    reg = REGISTERS["position_offset"]
    data = raw.to_bytes(2, "little")
    assert protocol.decode_value(reg, data) == value
    assert protocol.encode_value(reg, value) == data


def test_encode_rejects_out_of_range():
    """Values outside the register range are refused."""
    with pytest.raises(ValueError):
        protocol.encode_value(REGISTERS["id"], 254)


def test_describe_error_lists_bits():
    """Each set bit of the error byte is named."""
    assert protocol.describe_error(0b100001) == [
        "input voltage", "overload"]
