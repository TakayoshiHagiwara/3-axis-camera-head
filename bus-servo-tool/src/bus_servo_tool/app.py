"""Window for finding servos, reading and changing their settings.

Bus operations run on one worker thread so the window stays responsive.
Results and log lines come back through a queue that the window polls.
Before any setting that is kept after power off is changed, the present
settings of that servo are saved to a backup file.
"""

import functools
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import serial
from serial.tools import list_ports

from . import __version__, backup, protocol
from .bus import BusError, ServoBus
from .protocol import REGISTERS

POLL_MS = 50
SCAN_TIMEOUT_S = 0.03
READ_TIMEOUT_S = 0.1
PORT_READ_TIMEOUT_S = 0.005
MAX_LOG_LINES = 500
DEFAULT_BAUD_RATE = protocol.BAUD_RATES[0]  # Factory setting.
# Default ID range of a scan; a small range keeps the scan short.
DEFAULT_FIRST_ID = 0
DEFAULT_LAST_ID = 5
STEPS_PER_DEGREE = 4096 / 360
# Bar between the main area and the traffic view, in pixels.
SASH_WIDTH = 8
SASH_COLOR = "#c8c8c8"
MIN_MAIN_HEIGHT = 200
MIN_LOG_HEIGHT = 60

# Defaults of the test move fields.
DEFAULT_TORQUE_LIMIT = 300
DEFAULT_SPEED = 500
DEFAULT_ACCELERATION = 20
DEFAULT_STEP_DEG = 10

PORT_OPEN_ERROR = (
    "Cannot open the port. Make sure the device is connected and no "
    "other application is using the port.")
KEPT_WARNING = (
    "This setting is stored in the servo and stays after power off.\n"
    "The present settings will be saved to a backup file first.\n\n")


class ScanCancelled(Exception):
    """Raised inside a scan when the user cancels it."""


def format_value(register, value):
    """Return the text shown for a register value.

    Parameters
    ----------
    register : protocol.Register
        Register that holds the value.
    value : int
        Decoded value.

    Returns
    -------
    str
        Value, with the baud rate added for the baud rate code.
    """
    if register.name == "baud_rate":
        rate = protocol.BAUD_RATES.get(value)
        if rate is None:
            return f"{value} (unknown)"
        return f"{value} ({rate} bps)"
    return str(value)


def format_bytes(data):
    """Return bytes as space separated hexadecimal text.

    Parameters
    ----------
    data : bytes-like
        Bytes to show.

    Returns
    -------
    str
        Text such as ``"FF FF 01"``.
    """
    return " ".join(f"{b:02X}" for b in data)


def degrees_to_steps(degrees):
    """Convert an angle to encoder steps.

    Parameters
    ----------
    degrees : float
        Angle in degrees.

    Returns
    -------
    int
        Rounded number of steps.
    """
    return round(degrees * STEPS_PER_DEGREE)


class Worker:
    """Run jobs one at a time on a background thread.

    Parameters
    ----------
    events : queue.Queue
        Queue that receives ``("done", callback, result)`` and
        ``("error", callback, exception)`` items. The window also puts
        ``("log", None, text)`` and ``("status", None, text)`` items on
        it.
    """

    def __init__(self, events):
        """Start the thread."""
        self.events = events
        self.jobs = queue.Queue()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def submit(self, job, callback):
        """Queue a job.

        Parameters
        ----------
        job : callable
            Called with no arguments on the worker thread.
        callback : callable
            Called on the window thread with the result.
        """
        self.jobs.put((job, callback))

    def _run(self):
        """Run queued jobs until the program ends."""
        while True:
            job, callback = self.jobs.get()
            try:
                result = job()
            except Exception as exc:  # Shown to the user, not hidden.
                self.events.put(("error", callback, exc))
            else:
                self.events.put(("done", callback, result))


class App:
    """Main window.

    Parameters
    ----------
    root : tkinter.Tk
        Root window.
    """

    def __init__(self, root):
        """Build the window and start polling the worker."""
        self.root = root
        self.events = queue.Queue()
        self.worker = Worker(self.events)
        self.port = None
        self.bus = None
        self.cancel = threading.Event()
        self.busy = False
        self.found = []
        # (servo_id, baud_rate) of the servo shown in the table.
        self.current = None
        # (servo_id, baud_rate) of the servo holding torque, and its goal.
        self.held = None
        self.goal = None
        root.title(f"Bus Servo Tool {__version__}")
        root.minsize(1000, 700)
        self._build()
        self.refresh_ports()
        self._update_state()
        root.after(POLL_MS, self._poll)
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ----- layout -------------------------------------------------------

    def _build(self):
        """Create the widgets."""
        self._build_connection()
        self._build_scan()
        # The bar between the main area and the traffic view can be
        # dragged to give the traffic view more room. The classic pane
        # is used because its bar is wide and visible.
        # A flat bar in a plain colour; the raised style drew a dark
        # shadow line at the right end.
        split = tk.PanedWindow(self.root, orient="vertical",
                               sashwidth=SASH_WIDTH, sashrelief="flat",
                               borderwidth=0, background=SASH_COLOR)
        split.pack(fill="both", expand=True, padx=6, pady=6)
        body = ttk.PanedWindow(split, orient="horizontal")
        split.add(body, stretch="always", minsize=MIN_MAIN_HEIGHT)
        self._build_found(body)
        right = ttk.Frame(body)
        body.add(right, weight=3)
        self._build_table(right)
        tools = ttk.Frame(right)
        tools.pack(fill="x", pady=(6, 0))
        self._build_settings(tools)
        self._build_test_move(tools)
        self._build_backup(right)
        self._build_log(split)

    def _build_connection(self):
        """Create the port and baud rate row."""
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Port").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_box = ttk.Combobox(top, textvariable=self.port_var,
                                     width=30, state="readonly")
        self.port_box.pack(side="left", padx=4)
        self.refresh_button = ttk.Button(top, text="Refresh",
                                         command=self.refresh_ports)
        self.refresh_button.pack(side="left")
        ttk.Label(top, text="Baud rate").pack(side="left", padx=(12, 0))
        self.baud_var = tk.StringVar(value=str(DEFAULT_BAUD_RATE))
        self.baud_box = ttk.Combobox(
            top, textvariable=self.baud_var, width=10, state="readonly",
            values=[str(r) for r in protocol.BAUD_RATES.values()])
        self.baud_box.pack(side="left", padx=4)
        self.baud_box.bind("<<ComboboxSelected>>", self._baud_changed)
        self.connect_button = ttk.Button(top, text="Connect",
                                         command=self.toggle_connection)
        self.connect_button.pack(side="left", padx=4)

    def _build_scan(self):
        """Create the scan row."""
        scan = ttk.Frame(self.root, padding=(6, 0))
        scan.pack(fill="x")
        ttk.Label(scan, text="IDs").pack(side="left")
        self.first_id = tk.IntVar(value=DEFAULT_FIRST_ID)
        self.last_id = tk.IntVar(value=DEFAULT_LAST_ID)
        for var in (self.first_id, self.last_id):
            ttk.Spinbox(scan, from_=0, to=protocol.MAX_ID, width=5,
                        textvariable=var).pack(side="left", padx=2)
        self.scan_button = ttk.Button(scan, text="Scan",
                                      command=self.scan_current)
        self.scan_button.pack(side="left", padx=4)
        self.scan_all_button = ttk.Button(scan, text="Scan all baud rates",
                                          command=self.scan_all)
        self.scan_all_button.pack(side="left")
        self.cancel_button = ttk.Button(scan, text="Cancel",
                                        command=self.cancel.set)
        self.cancel_button.pack(side="left", padx=4)
        self.status_var = tk.StringVar(value="Not connected.")
        ttk.Label(scan, textvariable=self.status_var).pack(side="left",
                                                           padx=8)

    def _build_found(self, body):
        """Create the list of found servos.

        Parameters
        ----------
        body : ttk.PanedWindow
            Parent pane.
        """
        left = ttk.Frame(body)
        body.add(left, weight=1)
        ttk.Label(left, text="Found servos").pack(anchor="w")
        self.found_list = tk.Listbox(left, exportselection=False, height=10)
        self.found_list.pack(fill="both", expand=True)
        self.found_list.bind("<<ListboxSelect>>", self._servo_selected)
        self.read_button = ttk.Button(left, text="Read",
                                      command=self.read_selected)
        self.read_button.pack(fill="x", pady=(4, 0))

    def _build_table(self, parent):
        """Create the register table.

        Parameters
        ----------
        parent : ttk.Frame
            Parent frame.
        """
        self.target_var = tk.StringVar(value="No servo selected.")
        ttk.Label(parent, textvariable=self.target_var).pack(anchor="w")
        columns = ("address", "value", "kept", "description")
        self.table = ttk.Treeview(parent, columns=columns, height=12,
                                  show="tree headings")
        self.table.heading("#0", text="Register")
        self.table.heading("address", text="Address")
        self.table.heading("value", text="Value")
        self.table.heading("kept", text="Kept after power off")
        self.table.heading("description", text="Description")
        self.table.column("#0", width=150)
        self.table.column("address", width=60, anchor="e")
        self.table.column("value", width=120, anchor="e")
        self.table.column("kept", width=130, anchor="center")
        self.table.column("description", width=220)
        self.table.pack(fill="both", expand=True)
        for name, reg in REGISTERS.items():
            self.table.insert("", "end", iid=name, text=name, values=(
                reg.address, "", "yes" if reg.eeprom else "no",
                reg.label))

    def _build_settings(self, parent):
        """Create the fields for settings kept after power off.

        Parameters
        ----------
        parent : ttk.Frame
            Parent frame.
        """
        box = ttk.LabelFrame(parent, text="Settings (kept after power off)",
                             padding=6)
        box.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.new_id = tk.IntVar(value=1)
        self.new_baud = tk.StringVar(value=str(DEFAULT_BAUD_RATE))
        self.min_angle = tk.IntVar(value=0)
        self.max_angle = tk.IntVar(value=4095)
        self.max_torque = tk.IntVar(value=1000)
        ttk.Label(box, text="New ID").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(box, from_=0, to=protocol.MAX_ID, width=8,
                    textvariable=self.new_id).grid(row=0, column=1)
        self.id_button = ttk.Button(box, text="Change ID",
                                    command=self.change_id)
        self.id_button.grid(row=0, column=2, sticky="ew", padx=4)
        ttk.Label(box, text="Baud rate").grid(row=1, column=0, sticky="w")
        ttk.Combobox(box, textvariable=self.new_baud, width=9,
                     state="readonly",
                     values=[str(r) for r in protocol.BAUD_RATES.values()]
                     ).grid(row=1, column=1)
        self.baud_button = ttk.Button(box, text="Change baud rate",
                                      command=self.change_baud_rate)
        self.baud_button.grid(row=1, column=2, sticky="ew", padx=4)
        for row, (text, var, high) in enumerate((
                ("Min angle", self.min_angle, 4095),
                ("Max angle", self.max_angle, 4095),
                ("Max torque", self.max_torque, 1000)), start=2):
            ttk.Label(box, text=text).grid(row=row, column=0, sticky="w")
            ttk.Spinbox(box, from_=0, to=high, width=8,
                        textvariable=var).grid(row=row, column=1)
        self.limits_button = ttk.Button(box, text="Write limits",
                                        command=self.write_limits)
        self.limits_button.grid(row=2, column=2, rowspan=3, sticky="nsew",
                                padx=4)
        self.center_button = ttk.Button(
            box, text="Set present position as center",
            command=self.set_center)
        self.center_button.grid(row=5, column=0, columnspan=3,
                                sticky="ew", pady=(6, 0))

    def _build_test_move(self, parent):
        """Create the test move fields.

        Parameters
        ----------
        parent : ttk.Frame
            Parent frame.
        """
        box = ttk.LabelFrame(parent, text="Test move", padding=6)
        box.pack(side="left", fill="both", expand=True)
        self.torque_limit = tk.IntVar(value=DEFAULT_TORQUE_LIMIT)
        self.speed = tk.IntVar(value=DEFAULT_SPEED)
        self.acceleration = tk.IntVar(value=DEFAULT_ACCELERATION)
        self.step_deg = tk.DoubleVar(value=DEFAULT_STEP_DEG)
        for row, (text, var, high) in enumerate((
                ("Torque limit (0.1 %)", self.torque_limit, 1000),
                ("Speed (step/s)", self.speed, 0x7FFF),
                ("Acceleration", self.acceleration, 254),
                ("Step (deg)", self.step_deg, 90))):
            ttk.Label(box, text=text).grid(row=row, column=0, sticky="w")
            ttk.Spinbox(box, from_=0, to=high, width=8,
                        textvariable=var).grid(row=row, column=1, padx=4)
        buttons = ttk.Frame(box)
        buttons.grid(row=0, column=2, rowspan=4, sticky="nsew", padx=4)
        self.hold_button = ttk.Button(buttons, text="Hold (torque on)",
                                      command=self.hold)
        self.minus_button = ttk.Button(buttons, text="Move -",
                                       command=self.move_minus)
        self.plus_button = ttk.Button(buttons, text="Move +",
                                      command=self.move_plus)
        self.middle_button = ttk.Button(buttons, text="Go to center",
                                        command=self.move_center)
        self.off_button = ttk.Button(buttons, text="Torque off",
                                     command=self.torque_off)
        for button in (self.hold_button, self.minus_button,
                       self.plus_button, self.middle_button,
                       self.off_button):
            button.pack(fill="x", pady=1)
        self.held_var = tk.StringVar(value="Torque: off")
        ttk.Label(box, textvariable=self.held_var).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _build_backup(self, parent):
        """Create the backup row.

        Parameters
        ----------
        parent : ttk.Frame
            Parent frame.
        """
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(6, 0))
        self.save_button = ttk.Button(row, text="Save backup of found "
                                      "servos...", command=self.save_backup)
        self.save_button.pack(side="left")
        self.restore_button = ttk.Button(row, text="Restore from backup...",
                                         command=self.restore_backup)
        self.restore_button.pack(side="left", padx=4)

    def _build_log(self, split):
        """Create the traffic view.

        Parameters
        ----------
        split : tkinter.PanedWindow
            Vertical pane that holds the main area and this view.
        """
        log = ttk.Frame(split, padding=(0, 4, 0, 0))
        split.add(log, stretch="never", minsize=MIN_LOG_HEIGHT)
        head = ttk.Frame(log)
        head.pack(fill="x")
        ttk.Label(head, text="Traffic").pack(side="left")
        ttk.Button(head, text="Clear",
                   command=self.clear_log).pack(side="right")
        self.log_text = tk.Text(log, height=7, state="disabled",
                                font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)

    # ----- helpers ------------------------------------------------------

    def _update_state(self):
        """Enable or disable widgets for the present state."""
        connected = self.bus is not None
        idle = not self.busy
        has_target = connected and self.current is not None

        def state(enabled):
            """Return the ttk state flag for a condition.

            Parameters
            ----------
            enabled : bool
                True if the widget should accept input.

            Returns
            -------
            list of str
                ``["!disabled"]`` or ``["disabled"]``.
            """
            return ["!disabled"] if enabled else ["disabled"]

        self.connect_button.state(state(idle))
        self.connect_button.config(
            text="Disconnect" if connected else "Connect")
        self.refresh_button.state(state(idle and not connected))
        # "readonly" alone does not clear "disabled", so both flags are
        # set explicitly.
        self.port_box.state(
            ["!disabled", "readonly"] if idle and not connected
            else ["disabled"])
        self.baud_box.state(
            ["!disabled", "readonly"] if idle and self.held is None
            else ["disabled"])
        for button in (self.scan_button, self.scan_all_button,
                       self.read_button, self.save_button):
            button.state(state(idle and connected and self.held is None))
        for button in (self.id_button, self.baud_button,
                       self.limits_button, self.center_button,
                       self.restore_button):
            button.state(state(idle and has_target and self.held is None))
        self.hold_button.state(state(idle and has_target
                                     and self.held is None))
        for button in (self.minus_button, self.plus_button,
                       self.middle_button, self.off_button):
            button.state(state(idle and self.held is not None))
        self.cancel_button.state(state(self.busy))
        if self.held is None:
            self.held_var.set("Torque: off")
        else:
            self.held_var.set(
                f"Torque: on (ID {self.held[0]}, goal {self.goal})")

    def _run(self, job, callback, message):
        """Start a bus job on the worker thread.

        Parameters
        ----------
        job : callable
            Work to run.
        callback : callable
            Called with the result on the window thread.
        message : str
            Status text while the job runs.
        """
        self.busy = True
        self.cancel.clear()
        self.status_var.set(message)
        self._update_state()
        self.worker.submit(job, callback)

    def _poll(self):
        """Handle finished jobs and log lines from the worker."""
        try:
            while True:
                kind, callback, value = self.events.get_nowait()
                if kind == "log":
                    self._append_log(value)
                    continue
                if kind == "status":
                    self.status_var.set(value)
                    continue
                self.busy = False
                if kind == "error":
                    self._show_error(value)
                else:
                    callback(value)
                self._update_state()
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll)

    def _show_error(self, error):
        """Report a failed job.

        Parameters
        ----------
        error : Exception
            The error raised by the job.
        """
        if isinstance(error, ScanCancelled):
            self.status_var.set("Scan cancelled.")
            return
        if isinstance(error, serial.SerialException):
            text = ("The port stopped responding. Check the connection "
                    "and connect again.")
        elif isinstance(error, (BusError, ValueError, OSError)):
            text = str(error)
        else:
            text = f"Unexpected error: {error!r}"
        self.status_var.set("Error.")
        messagebox.showerror("Error", text, parent=self.root)

    def _error(self, text):
        """Show an error message without running a job.

        Parameters
        ----------
        text : str
            Message to show.
        """
        messagebox.showerror("Error", text, parent=self.root)

    def _log(self, direction, data):
        """Queue a traffic line from the worker thread.

        Parameters
        ----------
        direction : str
            ``"TX"`` or ``"RX"``.
        data : bytes
            Raw bytes.
        """
        self.events.put(("log", None, f"{direction} {format_bytes(data)}"))

    def _append_log(self, line):
        """Add one line to the traffic view.

        Parameters
        ----------
        line : str
            Text to add.
        """
        self.log_text.config(state="normal")
        self.log_text.insert("end", line + "\n")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self.log_text.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _selected_baud(self):
        """Return the baud rate chosen in the window.

        Returns
        -------
        int
            Bits per second.
        """
        return int(self.baud_var.get())

    @staticmethod
    def _int_field(var, text, low, high):
        """Read a whole number from an entry field.

        Parameters
        ----------
        var : tkinter.Variable
            Variable of the field.
        text : str
            Field name used in the error message.
        low : int
            Smallest allowed value.
        high : int
            Largest allowed value.

        Returns
        -------
        int
            The value.
        """
        try:
            value = var.get()
        except tk.TclError:
            raise ValueError(f"{text} must be a number.")
        if int(value) != value or not low <= value <= high:
            raise ValueError(
                f"{text} must be a whole number from {low} to {high}.")
        return int(value)

    def _id_range(self):
        """Return the IDs to scan.

        Returns
        -------
        range
            IDs from the first to the last field, inclusive.
        """
        first = self._int_field(self.first_id, "The first ID", 0,
                                protocol.MAX_ID)
        last = self._int_field(self.last_id, "The last ID", 0,
                               protocol.MAX_ID)
        if first > last:
            raise ValueError(
                "The first ID must not be larger than the last ID.")
        return range(first, last + 1)

    def _set_found(self, found):
        """Show a list of servos.

        Parameters
        ----------
        found : list of tuple
            ``(servo_id, baud_rate)`` pairs.
        """
        self.found = list(found)
        self.found_list.delete(0, "end")
        for servo_id, rate in self.found:
            self.found_list.insert("end", f"ID {servo_id}  ({rate} bps)")

    def _replace_found(self, old, new):
        """Update one entry of the servo list after a change.

        Parameters
        ----------
        old : tuple
            ``(servo_id, baud_rate)`` before the change.
        new : tuple
            ``(servo_id, baud_rate)`` after the change.
        """
        found = [new if entry == old else entry for entry in self.found]
        self._set_found(found)
        if new in self.found:
            self.found_list.selection_set(self.found.index(new))

    def _confirm(self, title, text):
        """Ask the user to confirm a change.

        Parameters
        ----------
        title : str
            Dialog title.
        text : str
            Question.

        Returns
        -------
        bool
            True if the user agreed.
        """
        return messagebox.askyesno(title, text, parent=self.root,
                                   icon="warning")

    # ----- connection and scanning ----------------------------------------

    def refresh_ports(self):
        """Fill the port list with the serial ports found."""
        ports = [p.device for p in list_ports.comports()]
        self.port_box.config(values=ports)
        if self.port_var.get() not in ports:
            self.port_var.set(ports[0] if ports else "")

    def toggle_connection(self):
        """Open or close the selected port."""
        if self.bus is not None:
            if not self._release_torque():
                return
            self.port.close()
            self.port = None
            self.bus = None
            self.current = None
            self.status_var.set("Not connected.")
            self._update_state()
            return
        name = self.port_var.get()
        if not name:
            self._error("Select a port.")
            return
        try:
            self.port = serial.Serial(name, self._selected_baud(),
                                      timeout=PORT_READ_TIMEOUT_S)
        except serial.SerialException:
            self._error(PORT_OPEN_ERROR)
            return
        self.bus = ServoBus(self.port, timeout=READ_TIMEOUT_S, log=self._log)
        self.status_var.set(f"Connected to {name}.")
        self._update_state()

    def _release_torque(self):
        """Turn the torque off now if a servo is holding.

        Only called while no job is running.

        Returns
        -------
        bool
            True if no servo holds torque any more.
        """
        if self.held is None:
            return True
        servo_id, rate = self.held
        try:
            self.bus.baudrate = rate
            self.bus.torque_off(servo_id)
        except (BusError, serial.SerialException) as exc:
            self._error(f"Could not turn the torque off: {exc}")
            return False
        self.held = None
        self.goal = None
        return True

    def _baud_changed(self, _event):
        """Apply a new baud rate to the open port.

        Parameters
        ----------
        _event : tkinter.Event
            Selection event (unused).
        """
        if self.bus is not None:
            self.bus.baudrate = self._selected_baud()

    def _scan_progress(self, rate, servo_id):
        """Report scan progress and stop when cancelled.

        Parameters
        ----------
        rate : int
            Baud rate being scanned.
        servo_id : int
            ID about to be tried.
        """
        if self.cancel.is_set():
            raise ScanCancelled()
        if servo_id % 16 == 0:
            text = f"Scanning {rate} bps, ID {servo_id}..."
            self.events.put(("status", None, text))

    def _scan_rates(self, rates, ids):
        """Scan the given baud rates on the worker thread.

        Parameters
        ----------
        rates : list of int
            Baud rates to try.
        ids : range
            IDs to try at each rate.

        Returns
        -------
        list of tuple
            ``(servo_id, baud_rate)`` for each servo found.
        """
        found = []
        original = self.bus.baudrate
        old_timeout = self.bus.timeout
        self.bus.timeout = SCAN_TIMEOUT_S
        try:
            for rate in rates:
                self.bus.baudrate = rate
                progress = functools.partial(self._scan_progress, rate)
                for servo_id in self.bus.scan(ids, progress):
                    found.append((servo_id, rate))
        finally:
            self.bus.timeout = old_timeout
            self.bus.baudrate = original
        return found

    def scan_current(self):
        """Scan the ID range at the selected baud rate."""
        try:
            ids = self._id_range()
        except ValueError as exc:
            self._error(str(exc))
            return
        job = functools.partial(self._scan_rates, [self._selected_baud()],
                                ids)
        self._run(job, self._scan_done, "Scanning...")

    def scan_all(self):
        """Scan the ID range at every baud rate."""
        try:
            ids = self._id_range()
        except ValueError as exc:
            self._error(str(exc))
            return
        job = functools.partial(self._scan_rates,
                                list(protocol.BAUD_RATES.values()), ids)
        self._run(job, self._scan_done, "Scanning...")

    def _scan_done(self, found):
        """Show the scan result.

        Parameters
        ----------
        found : list of tuple
            ``(servo_id, baud_rate)`` pairs.
        """
        self._set_found(found)
        if found:
            self.status_var.set(f"Found {len(found)} servo(s).")
        else:
            self.status_var.set(
                "No servo answered. Check the wiring, power and baud "
                "rate.")

    # ----- reading ----------------------------------------------------------

    def _selected_servo(self):
        """Return the servo chosen in the list.

        Returns
        -------
        tuple or None
            ``(servo_id, baud_rate)``, or None if nothing is chosen.
        """
        selection = self.found_list.curselection()
        if not selection:
            return None
        return self.found[selection[0]]

    def _servo_selected(self, _event):
        """Read the servo chosen in the list.

        Parameters
        ----------
        _event : tkinter.Event
            Selection event (unused).
        """
        if not self.busy and self.bus is not None and self.held is None:
            self.read_selected()

    def read_selected(self):
        """Read every register of the chosen servo."""
        chosen = self._selected_servo()
        if chosen is None:
            messagebox.showinfo("Read", "Select a servo in the list.",
                                parent=self.root)
            return
        self._read(chosen)

    def _read(self, target):
        """Read every register of a servo and show it.

        Parameters
        ----------
        target : tuple
            ``(servo_id, baud_rate)``.
        """
        servo_id, rate = target
        self.baud_var.set(str(rate))
        self.bus.baudrate = rate
        job = functools.partial(self.bus.read_all, servo_id)
        callback = functools.partial(self._read_done, target)
        self._run(job, callback, f"Reading ID {servo_id}...")

    def _read_done(self, target, values):
        """Show the values read from a servo.

        Parameters
        ----------
        target : tuple
            ``(servo_id, baud_rate)`` that was read.
        values : dict
            Register name -> value.
        """
        self.current = target
        for name, value in values.items():
            self.table.set(name, "value",
                           format_value(REGISTERS[name], value))
        self.new_id.set(values["id"])
        self.new_baud.set(str(protocol.BAUD_RATES[values["baud_rate"]]))
        self.min_angle.set(values["min_angle"])
        self.max_angle.set(values["max_angle"])
        self.max_torque.set(values["max_torque"])
        self.target_var.set(f"ID {target[0]}  ({target[1]} bps)")
        self.status_var.set(f"Read ID {target[0]}.")

    # ----- changing settings ------------------------------------------------

    def _auto_backup(self, servo_id, rate, action):
        """Save the present settings of one servo to a backup file.

        Runs on the worker thread before a change.

        Parameters
        ----------
        servo_id : int
            Servo to save.
        rate : int
            Its baud rate.
        action : str
            Short word for the change that follows.

        Returns
        -------
        pathlib.Path
            The backup file.
        """
        values = self.bus.read_all(servo_id)
        data = backup.make_backup([(servo_id, rate, values)])
        name = backup.backup_file_name(servo_id=servo_id, action=action)
        return backup.save_backup(backup.default_backup_dir() / name, data)

    def _require_single_servo(self, servo_id):
        """Check that only the given servo answers at this baud rate.

        Runs on the worker thread.

        Parameters
        ----------
        servo_id : int
            The servo that must be alone on the bus.
        """
        old_timeout = self.bus.timeout
        self.bus.timeout = SCAN_TIMEOUT_S
        progress = functools.partial(self._scan_progress, self.bus.baudrate)
        try:
            self.bus.require_only(servo_id, progress=progress)
        finally:
            self.bus.timeout = old_timeout

    def _changed(self, old, new, path):
        """Update the window after a change and read the servo again.

        Parameters
        ----------
        old : tuple
            ``(servo_id, baud_rate)`` before the change.
        new : tuple
            ``(servo_id, baud_rate)`` after the change.
        path : pathlib.Path
            Backup file saved before the change.
        """
        self._replace_found(old, new)
        self.baud_var.set(str(new[1]))
        self.status_var.set(f"Done. Backup: {path.name}")
        self._read(new)

    def change_id(self):
        """Change the ID of the servo shown in the table."""
        old_id, rate = self.current
        try:
            new_id = self._int_field(self.new_id, "The new ID", 0,
                                     protocol.MAX_ID)
        except ValueError as exc:
            self._error(str(exc))
            return
        if new_id == old_id:
            self._error("The new ID is the same as the present ID.")
            return
        if not self._confirm("Change ID", KEPT_WARNING +
                             f"Change the ID from {old_id} to {new_id}?\n"
                             "Only this servo may be connected."):
            return

        def job():
            """Check the bus, save a backup and change the ID.

            Returns
            -------
            pathlib.Path
                Backup file.
            """
            self._require_single_servo(old_id)
            path = self._auto_backup(old_id, rate, "id")
            self.bus.change_id(old_id, new_id)
            return path

        callback = functools.partial(self._changed, (old_id, rate),
                                     (new_id, rate))
        self._run(job, callback, "Changing the ID...")

    def change_baud_rate(self):
        """Change the baud rate of the servo shown in the table."""
        servo_id, rate = self.current
        new_rate = int(self.new_baud.get())
        if new_rate == rate:
            self._error("The servo already uses this baud rate.")
            return
        code = next(c for c, r in protocol.BAUD_RATES.items()
                    if r == new_rate)
        if not self._confirm("Change baud rate", KEPT_WARNING +
                             f"Change the baud rate of ID {servo_id} "
                             f"from {rate} to {new_rate} bps?"):
            return

        def job():
            """Save a backup and change the baud rate.

            Returns
            -------
            pathlib.Path
                Backup file.
            """
            path = self._auto_backup(servo_id, rate, "baud")
            self.bus.change_baud_rate(servo_id, code)
            return path

        callback = functools.partial(self._changed, (servo_id, rate),
                                     (servo_id, new_rate))
        self._run(job, callback, "Changing the baud rate...")

    def write_limits(self):
        """Write the angle limits and maximum torque."""
        servo_id, rate = self.current
        try:
            low = self._int_field(self.min_angle, "Min angle", 0, 4095)
            high = self._int_field(self.max_angle, "Max angle", 0, 4095)
            torque = self._int_field(self.max_torque, "Max torque", 0,
                                     1000)
        except ValueError as exc:
            self._error(str(exc))
            return
        if low > high:
            self._error("Min angle must not be larger than max angle.")
            return
        if not self._confirm("Write limits", KEPT_WARNING +
                             f"Write to ID {servo_id}:\n"
                             f"Min angle {low}, max angle {high}, "
                             f"max torque {torque}?"):
            return

        def job():
            """Save a backup and write the limits.

            Returns
            -------
            pathlib.Path
                Backup file.
            """
            path = self._auto_backup(servo_id, rate, "limits")
            self.bus.write_eeprom(servo_id, "min_angle", low)
            self.bus.write_eeprom(servo_id, "max_angle", high)
            self.bus.write_eeprom(servo_id, "max_torque", torque)
            return path

        callback = functools.partial(self._changed, self.current,
                                     self.current)
        self._run(job, callback, "Writing limits...")

    def set_center(self):
        """Store the present position of the servo as the center."""
        servo_id, rate = self.current
        if not self._confirm("Set center", KEPT_WARNING +
                             f"Store the present position of ID "
                             f"{servo_id} as the center position?"):
            return

        def job():
            """Save a backup and store the center.

            Returns
            -------
            pathlib.Path
                Backup file.
            """
            path = self._auto_backup(servo_id, rate, "center")
            self.bus.calibrate_center(servo_id)
            return path

        callback = functools.partial(self._changed, self.current,
                                     self.current)
        self._run(job, callback, "Setting the center...")

    # ----- backup and restore -----------------------------------------------

    def save_backup(self):
        """Save the settings of every found servo to a chosen file."""
        if not self.found:
            self._error("Scan first; no servo is listed.")
            return
        folder = backup.default_backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Save backup", initialdir=folder,
            initialfile=backup.backup_file_name(),
            defaultextension=".json",
            filetypes=[("Backup", "*.json")])
        if not path:
            return
        found = list(self.found)

        def job():
            """Read every listed servo and write the file.

            Returns
            -------
            pathlib.Path
                The written file.
            """
            original = self.bus.baudrate
            servos = []
            try:
                for servo_id, rate in found:
                    self.bus.baudrate = rate
                    servos.append((servo_id, rate,
                                   self.bus.read_all(servo_id)))
            finally:
                self.bus.baudrate = original
            return backup.save_backup(path, backup.make_backup(servos))

        self._run(job, self._backup_saved, "Saving backup...")

    def _backup_saved(self, path):
        """Report a saved backup.

        Parameters
        ----------
        path : pathlib.Path
            The written file.
        """
        self.status_var.set(f"Backup saved: {path.name}")

    def restore_backup(self):
        """Restore the settings of the servo shown from a backup."""
        path = filedialog.askopenfilename(
            parent=self.root, title="Restore from backup",
            initialdir=backup.default_backup_dir(),
            filetypes=[("Backup", "*.json")])
        if not path:
            return
        try:
            data = backup.load_backup(path)
        except ValueError as exc:
            self._error(str(exc))
            return
        entries = data["servos"]
        if len(entries) == 1:
            entry = entries[0]
        else:
            ids = ", ".join(str(e["id"]) for e in entries)
            chosen = simpledialog.askinteger(
                "Restore from backup",
                f"This backup holds IDs {ids}.\n"
                "Which saved ID should be written to the selected servo?",
                parent=self.root)
            matches = [e for e in entries if e["id"] == chosen]
            if chosen is None:
                return
            if not matches:
                self._error(f"ID {chosen} is not in this backup.")
                return
            entry = matches[0]
        servo_id, rate = self.current
        job = functools.partial(self.bus.read_all, servo_id)
        callback = functools.partial(self._restore_planned, entry)
        self._run(job, callback, "Comparing with the backup...")

    def _restore_planned(self, entry, current_values):
        """Ask the user to confirm a restore and run it.

        Parameters
        ----------
        entry : dict
            Backup entry of one servo.
        current_values : dict
            Register values read from the servo now.
        """
        plan = backup.restore_plan(entry["registers"], current_values)
        if not plan:
            messagebox.showinfo("Restore", "The servo already matches "
                                "the backup.", parent=self.root)
            return
        servo_id, rate = self.current
        if not self._confirm("Restore from backup", KEPT_WARNING +
                             f"Write these settings to ID {servo_id}?\n\n"
                             + backup.describe_plan(plan)):
            return
        new_id = servo_id
        new_rate = rate
        for name, _now, value in plan:
            if name == "id":
                new_id = value
            elif name == "baud_rate":
                new_rate = protocol.BAUD_RATES[value]
        changes_id = new_id != servo_id

        def job():
            """Check the bus if needed, save a backup and restore.

            Returns
            -------
            pathlib.Path
                Backup file.
            """
            if changes_id:
                self._require_single_servo(servo_id)
            path = self._auto_backup(servo_id, rate, "restore")
            self.bus.restore(servo_id, plan)
            return path

        callback = functools.partial(self._changed, (servo_id, rate),
                                     (new_id, new_rate))
        self._run(job, callback, "Restoring...")

    # ----- test move --------------------------------------------------------

    def _move_settings(self):
        """Read the test move fields.

        Returns
        -------
        tuple
            ``(torque_limit, speed, acceleration, step)`` with the step
            in encoder steps.
        """
        torque = self._int_field(self.torque_limit, "Torque limit", 0, 1000)
        speed = self._int_field(self.speed, "Speed", 1, 0x7FFF)
        accel = self._int_field(self.acceleration, "Acceleration", 0, 254)
        try:
            step = degrees_to_steps(self.step_deg.get())
        except tk.TclError:
            raise ValueError("Step must be a number.")
        return torque, speed, accel, step

    def hold(self):
        """Turn the torque on at the present position."""
        try:
            torque, speed, accel, _step = self._move_settings()
        except ValueError as exc:
            self._error(str(exc))
            return
        servo_id, rate = self.current
        job = functools.partial(self.bus.hold, servo_id, torque, accel,
                                speed)
        callback = functools.partial(self._held, self.current)
        self._run(job, callback, "Turning the torque on...")

    def _held(self, target, position):
        """Record that a servo holds torque.

        Parameters
        ----------
        target : tuple
            ``(servo_id, baud_rate)``.
        position : int
            Held position.
        """
        self.held = target
        self.goal = position
        self.status_var.set(f"ID {target[0]} holds position {position}.")

    def _move(self, position):
        """Move the holding servo.

        Parameters
        ----------
        position : int
            Goal position in encoder steps.
        """
        try:
            _torque, speed, _accel, _step = self._move_settings()
        except ValueError as exc:
            self._error(str(exc))
            return
        servo_id, _rate = self.held
        job = functools.partial(self.bus.move_to, servo_id, position,
                                speed)
        callback = functools.partial(self._moved, position)
        self._run(job, callback, f"Moving to {position}...")

    def _moved(self, position, _result):
        """Record a new goal.

        Parameters
        ----------
        position : int
            Goal position.
        _result : None
            Result of the job (unused).
        """
        self.goal = position
        self.status_var.set(f"Goal {position}.")

    def move_plus(self):
        """Move the holding servo by one step forward."""
        try:
            step = self._move_settings()[3]
        except ValueError as exc:
            self._error(str(exc))
            return
        self._move(self.goal + step)

    def move_minus(self):
        """Move the holding servo by one step back."""
        try:
            step = self._move_settings()[3]
        except ValueError as exc:
            self._error(str(exc))
            return
        self._move(self.goal - step)

    def move_center(self):
        """Move the holding servo to the center position."""
        self._move(protocol.POSITION_CENTER)

    def torque_off(self):
        """Turn the torque of the holding servo off."""
        servo_id, _rate = self.held
        job = functools.partial(self.bus.torque_off, servo_id)
        self._run(job, self._torque_released, "Turning the torque off...")

    def _torque_released(self, _result):
        """Record that no servo holds torque.

        Parameters
        ----------
        _result : None
            Result of the job (unused).
        """
        self.held = None
        self.goal = None
        self.status_var.set("Torque off.")

    # ----- other ------------------------------------------------------------

    def clear_log(self):
        """Empty the traffic view."""
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def close(self):
        """Turn the torque off, close the port and the window."""
        if self.busy:
            self._error("Wait until the present operation finishes.")
            return
        if self.bus is not None and not self._release_torque():
            if not messagebox.askyesno(
                    "Close", "Close the window anyway?", parent=self.root):
                return
        if self.port is not None:
            self.port.close()
        self.root.destroy()


def main():
    """Open the window and run until it is closed."""
    root = tk.Tk()
    App(root)
    root.mainloop()
