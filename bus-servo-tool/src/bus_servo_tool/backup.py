"""Saving servo settings to a file and planning how to restore them.

A backup is a JSON file that holds every register value of one or more
servos. Only the settings this tool can change are written back when
restoring; the other values are kept for reference.
"""

import datetime
import json
import sys
from pathlib import Path

from .protocol import BAUD_RATES, REGISTERS

FORMAT_NAME = "bus-servo-tool backup"
FORMAT_VERSION = 1
# Settings written back by a restore, in the order they are written.
# The baud rate and ID come last because they change how the servo is
# addressed.
RESTORE_ORDER = ("min_angle", "max_angle", "max_torque",
                 "position_offset", "baud_rate", "id")
BACKUP_FOLDER = "backups"

NOT_A_BACKUP = "This file is not a backup made by this tool."


def default_backup_dir():
    """Return the folder used for automatic backups.

    The folder is next to the executable when the tool runs as a
    packaged program, and in the working folder otherwise.

    Returns
    -------
    pathlib.Path
        Folder path (it may not exist yet).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / BACKUP_FOLDER
    return Path.cwd() / BACKUP_FOLDER


def make_backup(servos, now=None):
    """Build the backup data for several servos.

    Parameters
    ----------
    servos : list of tuple
        ``(servo_id, baud_rate, values)`` where ``values`` maps register
        names to values, as returned by ``ServoBus.read_all``.
    now : datetime.datetime or None, optional
        Time stamp to store; the present time if None.

    Returns
    -------
    dict
        Data ready to be written with ``save_backup``.
    """
    now = now or datetime.datetime.now()
    return {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "saved_at": now.isoformat(timespec="seconds"),
        "servos": [
            {"id": servo_id, "baud_rate_bps": rate,
             "registers": dict(values)}
            for servo_id, rate, values in servos
        ],
    }


def backup_file_name(now=None, servo_id=None, action=None):
    """Return a file name for a backup.

    Parameters
    ----------
    now : datetime.datetime or None, optional
        Time stamp used in the name; the present time if None.
    servo_id : int or None, optional
        ID added to the name for a single-servo backup.
    action : str or None, optional
        Short word for the change that follows, such as ``"id"``.

    Returns
    -------
    str
        Name such as ``backup_20240102_030405_id1_before_id.json``.
    """
    now = now or datetime.datetime.now()
    name = "backup_" + now.strftime("%Y%m%d_%H%M%S")
    if servo_id is not None:
        name += f"_id{servo_id}"
    if action:
        name += f"_before_{action}"
    return name + ".json"


def save_backup(path, data):
    """Write backup data to a file, creating the folder if needed.

    Parameters
    ----------
    path : pathlib.Path or str
        Target file.
    data : dict
        Data from ``make_backup``.

    Returns
    -------
    pathlib.Path
        The written file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def load_backup(path):
    """Read and check a backup file.

    Parameters
    ----------
    path : pathlib.Path or str
        File to read.

    Returns
    -------
    dict
        Backup data.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read the backup file: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT_NAME:
        raise ValueError(NOT_A_BACKUP)
    servos = data.get("servos")
    if not isinstance(servos, list) or not servos:
        raise ValueError(NOT_A_BACKUP)
    for entry in servos:
        registers = entry.get("registers") if isinstance(entry, dict) \
            else None
        if not isinstance(registers, dict):
            raise ValueError(NOT_A_BACKUP)
        for name in RESTORE_ORDER:
            value = registers.get(name)
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(NOT_A_BACKUP)
        if registers["baud_rate"] not in BAUD_RATES:
            raise ValueError(NOT_A_BACKUP)
    return data


def restore_plan(saved, current):
    """List the settings that differ between a backup and a servo.

    Parameters
    ----------
    saved : dict
        Register values from a backup entry.
    current : dict
        Register values read from the servo now.

    Returns
    -------
    list of tuple
        ``(name, current_value, saved_value)`` in the order they must
        be written. Empty if nothing differs.
    """
    plan = []
    for name in RESTORE_ORDER:
        if saved[name] != current[name]:
            plan.append((name, current[name], saved[name]))
    return plan


def describe_plan(plan):
    """Return the changes of a restore plan as readable lines.

    Parameters
    ----------
    plan : list of tuple
        Output of ``restore_plan``.

    Returns
    -------
    str
        One line per change.
    """
    lines = []
    for name, now_value, saved_value in plan:
        label = REGISTERS[name].label
        if name == "baud_rate":
            now_text = f"{now_value} ({BAUD_RATES.get(now_value)} bps)"
            saved_text = f"{saved_value} ({BAUD_RATES[saved_value]} bps)"
        else:
            now_text, saved_text = str(now_value), str(saved_value)
        lines.append(f"{label}: {now_text} -> {saved_text}")
    return "\n".join(lines)
