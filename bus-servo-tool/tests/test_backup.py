"""Tests of backup files and restore plans."""

import datetime
import json

import pytest

from bus_servo_tool import backup
from bus_servo_tool.bus import ServoBus

from fake_bus import FakePort, FakeServo

NOW = datetime.datetime(2024, 1, 2, 3, 4, 5)


def read_values(servo_id, port):
    """Read every register of a fake servo through the bus.

    Parameters
    ----------
    servo_id : int
        ID to read.
    port : FakePort
        Port of the fake bus.

    Returns
    -------
    dict
        Register name -> value.
    """
    return ServoBus(port, timeout=0.01).read_all(servo_id)


def test_file_name_has_time_id_and_action():
    """The file name holds the time, ID and following change."""
    name = backup.backup_file_name(NOW, servo_id=3, action="id")
    assert name == "backup_20240102_030405_id3_before_id.json"


def test_save_and_load_round_trip(tmp_path):
    """A saved backup loads back with the same values."""
    port = FakePort([FakeServo(1)])
    data = backup.make_backup([(1, 1_000_000, read_values(1, port))], NOW)
    path = backup.save_backup(tmp_path / "sub" / "b.json", data)
    loaded = backup.load_backup(path)
    assert loaded == data
    assert loaded["saved_at"] == "2024-01-02T03:04:05"


def test_load_rejects_other_files(tmp_path):
    """Files that are not backups are refused."""
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"format": "something else"}))
    with pytest.raises(ValueError, match="not a backup"):
        backup.load_backup(path)
    path.write_text("not json")
    with pytest.raises(ValueError, match="Cannot read"):
        backup.load_backup(path)


def test_restore_puts_settings_back():
    """Changed settings are written back in a safe order."""
    servo = FakeServo(1, position=4093)
    port = FakePort([servo])
    bus = ServoBus(port, timeout=0.01)
    saved = bus.read_all(1)
    bus.calibrate_center(1)
    bus.write_eeprom(1, "max_torque", 400)
    bus.change_baud_rate(1, 4)
    bus.change_id(1, 7)
    plan = backup.restore_plan(saved, bus.read_all(7))
    assert [step[0] for step in plan] == [
        "max_torque", "position_offset", "baud_rate", "id"]
    assert bus.restore(7, plan) == 1
    assert port.baudrate == 1_000_000
    after = bus.read_all(1)
    for name in backup.RESTORE_ORDER:
        assert after[name] == saved[name]
    assert servo.locked_eeprom_writes == 0
    assert backup.restore_plan(saved, after) == []


def test_describe_plan_lists_changes():
    """Each change is shown with its old and new value."""
    text = backup.describe_plan([("baud_rate", 4, 0), ("id", 7, 1)])
    assert "4 (115200 bps) -> 0 (1000000 bps)" in text
    assert "ID: 7 -> 1" in text
