"""Tests of the window helpers that do not need a display."""

import queue

from bus_servo_tool import app
from bus_servo_tool.protocol import REGISTERS


def test_format_value_shows_baud_rate():
    """The baud rate code is shown with its rate."""
    assert app.format_value(REGISTERS["baud_rate"], 4) == "4 (115200 bps)"
    assert app.format_value(REGISTERS["baud_rate"], 9) == "9 (unknown)"
    assert app.format_value(REGISTERS["id"], 3) == "3"


def test_format_bytes():
    """Bytes are shown as upper-case hexadecimal pairs."""
    assert app.format_bytes(b"\xff\xff\x01") == "FF FF 01"


def test_worker_reports_results_and_errors():
    """The worker returns results and errors through the queue."""
    events = queue.Queue()
    worker = app.Worker(events)

    def ok():
        """Return a fixed value.

        Returns
        -------
        int
            Always 7.
        """
        return 7

    def fail():
        """Raise an error.

        Raises
        ------
        ValueError
            Always.
        """
        raise ValueError("bad")

    worker.submit(ok, "cb1")
    worker.submit(fail, "cb2")
    first = events.get(timeout=1)
    second = events.get(timeout=1)
    assert first == ("done", "cb1", 7)
    assert second[0] == "error" and second[1] == "cb2"
    assert isinstance(second[2], ValueError)
