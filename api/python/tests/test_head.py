"""Tests of connecting, reading angles and moving the head."""

import pytest
import serial
from fake_bus import FakePort, FakeServo

from three_axis_camera_head import (CameraHead, HeadAngles, HeadSettings,
                                    NoReplyError, ServoError, protocol)

PORT_NAME = "test-port"
FAST = HeadSettings(reply_timeout_s=0.01)


@pytest.fixture
def servos():
    """Return the yaw, pitch and roll servos at the center."""
    return [FakeServo(1), FakeServo(2), FakeServo(3)]


@pytest.fixture
def port(monkeypatch, servos):
    """Return a fake port that is used instead of a real one."""
    fake = FakePort(servos)
    fake.opened_with = []

    def open_port(name, baudrate, timeout):
        """Record how the port is opened and return the fake port.

        Parameters
        ----------
        name : str
            Port name.
        baudrate : int
            Baud rate.
        timeout : float
            Read timeout in seconds.

        Returns
        -------
        FakePort
            The fake port.
        """
        fake.opened_with.append((name, baudrate, timeout))
        return fake

    monkeypatch.setattr(serial, "Serial", open_port)
    return fake


def test_connect_opens_port_and_writes_nothing(port):
    """Connecting only sends read requests, one to each servo."""
    CameraHead(PORT_NAME)
    (name, baudrate, _), = port.opened_with
    assert (name, baudrate) == (PORT_NAME, 115200)
    assert [packet[2] for packet in port.sent] == [1, 2, 3]
    assert {packet[4] for packet in port.sent} == {protocol.INST_READ}


def test_read_angles_at_center(port):
    """The center position is 0 degrees on every axis."""
    assert CameraHead(PORT_NAME).read_angles() == HeadAngles(0, 0, 0)


def test_read_angles_sign_and_scale(port, servos):
    """More steps give a positive angle, 1024 steps are 90 degrees."""
    head = CameraHead(PORT_NAME)
    for servo, position in zip(servos, (3072, 1536, 2049)):
        servo.set_word(protocol.ADDR_PRESENT_POSITION, position)
    assert head.read_angles() == HeadAngles(
        yaw=90, pitch=-45, roll=360 / 4096)


def test_servo_ids_can_be_changed(port, servos):
    """Each axis is read from the servo ID given in the settings."""
    servos[0].set_word(protocol.ADDR_PRESENT_POSITION, 3072)
    settings = HeadSettings(yaw_id=3, pitch_id=2, roll_id=1)
    angles = CameraHead(PORT_NAME, settings).read_angles()
    assert angles == HeadAngles(yaw=0, pitch=0, roll=90)


def test_connect_fails_if_a_servo_is_missing(port, servos):
    """A missing servo is named and the port is closed again."""
    del servos[1]
    with pytest.raises(NoReplyError) as info:
        CameraHead(PORT_NAME, FAST)
    assert info.value.servo_id == 2
    assert not port.is_open


def test_servo_problem_is_reported(port, servos):
    """The error byte of a reply is raised with its meaning."""
    head = CameraHead(PORT_NAME)
    servos[2].error = 0b100000
    with pytest.raises(ServoError, match="Servo 3 reported: overload"):
        head.read_angles()


def test_reading_works_again_after_a_missed_reply(port, servos):
    """One missed reply raises an error but does not end the connection."""
    head = CameraHead(PORT_NAME, FAST)
    removed = servos.pop()
    with pytest.raises(NoReplyError):
        head.read_angles()
    servos.append(removed)
    assert head.read_angles() == HeadAngles(0, 0, 0)


def test_with_block_closes_port_after_an_error(port):
    """The port is closed when an error leaves the with block."""
    with pytest.raises(RuntimeError):
        with CameraHead(PORT_NAME):
            raise RuntimeError("stop")
    assert not port.is_open


def goals(servos):
    """Return the goal positions of the servos.

    Parameters
    ----------
    servos : list of FakeServo
        Servos to look at.

    Returns
    -------
    list of int
        One value per servo.
    """
    return [s.word(protocol.ADDR_GOAL_POSITION) for s in servos]


def goal_speeds(servos):
    """Return the goal speeds of the servos.

    Parameters
    ----------
    servos : list of FakeServo
        Servos to look at.

    Returns
    -------
    list of int
        One value per servo.
    """
    return [s.word(protocol.ADDR_GOAL_POSITION + 4) for s in servos]


def torques(servos):
    """Return the torque switches of the servos.

    Parameters
    ----------
    servos : list of FakeServo
        Servos to look at.

    Returns
    -------
    list of int
        One value per servo.
    """
    return [s.memory[protocol.ADDR_TORQUE_ENABLE] for s in servos]


def test_enable_holds_present_position(port, servos):
    """The head stays where it is when the torque is turned on."""
    for servo, position in zip(servos, (2500, 1900, 2048)):
        servo.set_word(protocol.ADDR_PRESENT_POSITION, position)
    head = CameraHead(PORT_NAME)
    before = head.read_angles()
    head.enable()
    assert head.enabled
    assert torques(servos) == [1, 1, 1]
    assert goals(servos) == [2500, 1900, 2048]
    assert head.read_angles() == before


def test_enable_writes_settings_before_the_torque(port, servos):
    """Limit, acceleration and goal are set before the torque is on."""
    settings = HeadSettings(torque_limit=200, acceleration=50, speed=1000)
    head = CameraHead(PORT_NAME, settings)
    port.sent.clear()
    head.enable()
    writes = [(packet[2], packet[5]) for packet in port.sent
              if packet[4] == protocol.INST_WRITE]
    order = (protocol.ADDR_TORQUE_LIMIT, protocol.ADDR_ACCELERATION,
             protocol.ADDR_GOAL_POSITION, protocol.ADDR_TORQUE_ENABLE)
    assert writes == [(i, address) for i in (1, 2, 3) for address in order]
    assert servos[0].word(protocol.ADDR_TORQUE_LIMIT) == 200
    assert servos[0].memory[protocol.ADDR_ACCELERATION] == 50
    assert goal_speeds(servos) == [1000, 1000, 1000]


def test_failed_enable_turns_every_torque_off(port, servos):
    """If one servo is lost, the others do not stay on."""
    head = CameraHead(PORT_NAME, FAST)
    del port.servos[2]
    with pytest.raises(NoReplyError):
        head.enable()
    assert torques(servos) == [0, 0]
    assert not head.enabled


def test_disable_works_without_enable(port, servos):
    """A torque left on by another program can be turned off."""
    for servo in servos:
        servo.write(protocol.ADDR_TORQUE_ENABLE, [1])
    CameraHead(PORT_NAME).disable()
    assert torques(servos) == [0, 0, 0]


def test_set_angles_sends_one_packet(port, servos):
    """The goals of the three servos are sent together."""
    head = CameraHead(PORT_NAME)
    head.enable()
    port.sent.clear()
    sent = head.set_angles(22.5, -11.25, 0)
    assert sent == HeadAngles(22.5, -11.25, 0)
    assert len(port.sent) == 1
    assert goals(servos) == [2304, 1920, 2048]
    assert goal_speeds(servos) == [3000, 3000, 3000]


def test_set_angles_stops_at_the_range(port, servos):
    """Angles outside the range become the end of the range."""
    settings = HeadSettings(roll_range=(-22.5, 11.25))
    head = CameraHead(PORT_NAME, settings)
    head.enable()
    sent = head.set_angles(100, -100, 45)
    assert goals(servos) == [2389, 1707, 2176]
    assert sent.yaw == pytest.approx(30, abs=0.05)
    assert sent.pitch == pytest.approx(-30, abs=0.05)
    assert sent.roll == 11.25


@pytest.mark.parametrize("angle", [float("nan"), float("inf")])
def test_set_angles_rejects_invalid_numbers(port, angle):
    """Nothing is sent if one of the angles is not a number."""
    head = CameraHead(PORT_NAME)
    head.enable()
    port.sent.clear()
    with pytest.raises(ValueError):
        head.set_angles(0, 0, angle)
    assert port.sent == []


def test_moving_needs_enable(port):
    """No goal is sent while the torque is off."""
    head = CameraHead(PORT_NAME)
    port.sent.clear()
    with pytest.raises(RuntimeError):
        head.set_angles(0, 0, 0)
    with pytest.raises(RuntimeError):
        head.home()
    assert port.sent == []


def test_home_moves_slowly_and_keeps_holding(port, servos):
    """Home uses its own speed, which does not stay for set_angles."""
    servos[0].set_word(protocol.ADDR_PRESENT_POSITION, 2400)
    servos[1].set_word(protocol.ADDR_PRESENT_POSITION, 1800)
    head = CameraHead(PORT_NAME)
    head.enable()
    head.home()
    assert goal_speeds(servos) == [500, 500, 500]
    assert torques(servos) == [1, 1, 1]
    angles = head.read_angles()
    assert max(abs(angles.yaw), abs(angles.pitch), abs(angles.roll)) < 0.5
    head.set_angles(0, 0, 0)
    assert goal_speeds(servos) == [3000, 3000, 3000]


def test_home_reports_a_stuck_servo(port, servos):
    """A servo that does not arrive raises an error; the torque stays."""
    servos[1].set_word(protocol.ADDR_PRESENT_POSITION, 1800)
    servos[1].steps_per_read = 0
    head = CameraHead(PORT_NAME, HeadSettings(home_timeout_s=0.02))
    head.enable()
    with pytest.raises(TimeoutError):
        head.home()
    assert torques(servos) == [1, 1, 1]


def test_close_turns_the_torque_off(port, servos):
    """Leaving the with block, also by an error, releases the head."""
    with pytest.raises(RuntimeError):
        with CameraHead(PORT_NAME) as head:
            head.enable()
            raise RuntimeError("stop")
    assert torques(servos) == [0, 0, 0]
    assert not port.is_open


def test_close_without_enable_writes_nothing(port):
    """Only reading never writes to the servos."""
    with CameraHead(PORT_NAME) as head:
        head.read_angles()
    assert {packet[4] for packet in port.sent} == {protocol.INST_READ}


def test_unplugged_port_is_reported_and_closed(port):
    """The port is closed even if the torque cannot be turned off."""
    head = CameraHead(PORT_NAME)
    head.enable()
    port.unplugged = True
    with pytest.raises(serial.SerialException):
        head.set_angles(0, 0, 0)
    with pytest.raises(serial.SerialException):
        head.close()
    assert not port.is_open
    assert not head.enabled
    head.close()


@pytest.mark.parametrize("values", [
    {"yaw_range": (10, 30)},
    {"pitch_range": (-180, 30)},
    {"torque_limit": 1001},
    {"acceleration": 0},
    {"speed": 0},
    {"home_speed": 40000},
])
def test_settings_reject_invalid_values(values):
    """Values that the servos cannot take are refused at once."""
    with pytest.raises(ValueError):
        HeadSettings(**values)
