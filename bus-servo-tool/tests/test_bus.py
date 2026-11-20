"""Tests of the bus procedures against simulated servos."""

import pytest

from bus_servo_tool import bus as servo_bus
from bus_servo_tool.bus import ServoBus

from fake_bus import FakePort, FakeServo


def make_bus(*servos, baudrate=1_000_000):
    """Return a bus and its port for the given fake servos.

    Parameters
    ----------
    *servos : FakeServo
        Servos on the bus.
    baudrate : int, optional
        Port baud rate.

    Returns
    -------
    tuple
        ``(ServoBus, FakePort)``.
    """
    port = FakePort(list(servos), baudrate)
    return ServoBus(port, timeout=0.01), port


def test_scan_finds_servos_at_port_rate():
    """Only servos at the port baud rate are found."""
    bus, _ = make_bus(FakeServo(1), FakeServo(3), FakeServo(5, baud_code=4))
    assert bus.scan(range(8)) == [1, 3]


def test_read_all_returns_every_register():
    """Reading the whole map returns decoded values."""
    bus, _ = make_bus(FakeServo(1))
    values = bus.read_all(1)
    assert values["id"] == 1
    assert values["max_voltage"] == 140
    assert values["lock"] == 1


def test_no_reply_raises():
    """A missing servo raises NoReplyError."""
    bus, _ = make_bus(FakeServo(1))
    with pytest.raises(servo_bus.NoReplyError):
        bus.read(2, "id")


def test_change_id_unlocks_and_locks():
    """The ID is stored while unlocked and the memory is locked after."""
    servo = FakeServo(1)
    bus, _ = make_bus(servo)
    bus.change_id(1, 2)
    assert servo.servo_id == 2
    assert servo.get("lock") == 1
    assert servo.locked_eeprom_writes == 0
    assert bus.scan(range(4)) == [2]


def test_change_id_refuses_used_id():
    """Changing to an ID that already answers is refused."""
    first = FakeServo(1)
    bus, _ = make_bus(first, FakeServo(2))
    with pytest.raises(servo_bus.BusError, match="already in use"):
        bus.change_id(1, 2)
    assert first.servo_id == 1


def test_change_baud_rate_follows_servo():
    """The port follows the servo to the new baud rate."""
    servo = FakeServo(1)
    bus, port = make_bus(servo)
    bus.change_baud_rate(1, 4)
    assert servo.baudrate == 115_200
    assert port.baudrate == 115_200
    assert servo.get("lock") == 1
    assert servo.locked_eeprom_writes == 0
    assert bus.ping(1)


def test_calibrate_center_sets_offset():
    """The present position becomes the center position."""
    servo = FakeServo(1, position=4093)
    bus, _ = make_bus(servo)
    bus.calibrate_center(1)
    assert bus.read(1, "present_position") == 2048
    assert bus.read(1, "position_offset") == 2045
    assert servo.get("lock") == 1


def test_calibrate_center_refuses_with_torque_on():
    """Calibration is refused while the torque is on."""
    servo = FakeServo(1)
    servo.set("torque_enable", 1)
    bus, _ = make_bus(servo)
    with pytest.raises(servo_bus.BusError, match="torque off"):
        bus.calibrate_center(1)


def test_write_eeprom_stores_and_verifies():
    """An EEPROM value is written while unlocked and read back."""
    servo = FakeServo(1)
    bus, _ = make_bus(servo)
    bus.write_eeprom(1, "max_torque", 500)
    assert servo.get("max_torque") == 500
    assert servo.get("lock") == 1
    assert servo.locked_eeprom_writes == 0


def test_write_refuses_read_only_register():
    """Read-only registers cannot be written."""
    bus, _ = make_bus(FakeServo(1))
    with pytest.raises(ValueError):
        bus.write(1, "present_position", 100)


def test_hold_keeps_present_position():
    """Turning the torque on sets the goal to the present position."""
    servo = FakeServo(1, position=1000)
    bus, _ = make_bus(servo)
    held = bus.hold(1, 300, 20, 500)
    assert held == bus.read(1, "present_position")
    assert servo.get("goal_position") == held
    assert servo.get("torque_limit") == 300
    assert servo.get("acceleration") == 20
    assert servo.get("goal_speed") == 500
    assert servo.get("torque_enable") == 1


def test_move_to_stays_inside_limits():
    """Moves outside the angle limits are refused."""
    servo = FakeServo(1)
    servo.set("min_angle", 1000)
    servo.set("max_angle", 3000)
    bus, _ = make_bus(servo)
    bus.hold(1, 300, 20, 500)
    bus.move_to(1, 2500, 500)
    assert servo.get("goal_position") == 2500
    with pytest.raises(ValueError, match="outside the angle limits"):
        bus.move_to(1, 3001, 500)
    assert servo.get("goal_position") == 2500


def test_move_needs_torque_on():
    """Moving with the torque off is refused."""
    bus, _ = make_bus(FakeServo(1))
    with pytest.raises(servo_bus.BusError, match="torque on"):
        bus.move_to(1, 2048, 500)


def test_torque_off():
    """The torque can be turned off."""
    servo = FakeServo(1)
    bus, _ = make_bus(servo)
    bus.hold(1, 300, 20, 500)
    bus.torque_off(1)
    assert servo.get("torque_enable") == 0


def test_require_only_refuses_two_servos():
    """The single-servo check fails when another servo answers."""
    bus, _ = make_bus(FakeServo(1), FakeServo(4))
    with pytest.raises(servo_bus.BusError, match="Several servos"):
        bus.require_only(1, range(8))
    alone, _ = make_bus(FakeServo(1))
    alone.require_only(1, range(8))
    with pytest.raises(servo_bus.NoReplyError):
        alone.require_only(2, range(8))


def test_log_receives_traffic():
    """The log callback sees sent and received bytes."""
    lines = []
    port = FakePort([FakeServo(1)])
    bus = ServoBus(port, timeout=0.01,
                   log=lambda direction, data: lines.append(direction))
    assert bus.ping(1)
    assert lines[0] == "TX"
    assert "RX" in lines
