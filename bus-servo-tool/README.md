# Bus Servo Tool

A small Windows program for checking and changing the settings of serial
bus servos that use the `FF FF` packet protocol (for example the ST3215
family), through a USB bus servo adapter.

With it you can:

- find the servos on the bus,
- read all of their settings and their present state,
- change the ID, the baud rate, the angle limits and the maximum torque,
- store the present shaft position as the center position,
- move a servo by small steps to check it,
- save the settings to a backup file and write them back later.

## Starting the program

Keep the whole `BusServoTool` folder together and run
`BusServoTool.exe` inside it. The executable does not work if it is
moved out of the folder.

Windows may show a warning the first time, because the program is not
signed. Choose **More info** and then **Run anyway** if you trust the
copy you have.

## Before you connect

- Connect the adapter to the PC with USB and supply power to the servos.
- Close any other program that uses the same serial port. Only one
  program can open a port at a time.

## Finding servos

1. Choose the **Port** of the adapter. Press **Refresh** if it is not
   listed.
2. Choose the **Baud rate** and press **Connect**. The default is 1000000,
   which new servos usually use.
3. Press **Scan** to look for servos with IDs in the range shown (0 to 5
   by default). Widen the range, up to 253, if a servo may have a larger
   ID; a full range takes several seconds per baud rate. If you do not
   know the baud rate, press **Scan all baud rates**; it can be stopped
   with **Cancel**.
4. The servos found are listed on the left as `ID n (rate bps)`.

## Reading settings

Select a servo in the list (or press **Read**). Every register is shown in
the table. The column *Kept after power off* tells whether a value is
stored in the servo or reset at power on.

## Changing settings

The **Settings (kept after power off)** box changes values that stay in
the servo after it is switched off. Every change asks for confirmation
first, and the present settings of that servo are saved to the
`backups` folder next to the program before anything is written.

| Button | What it does |
| --- | --- |
| Change ID | Gives the servo a new ID. Connect **only this servo** to the bus; the program refuses if another servo answers or if the new ID is in use. |
| Change baud rate | Changes the servo's baud rate. The program follows the servo to the new rate. |
| Write limits | Writes the minimum angle, maximum angle and maximum torque. |
| Set present position as center | Stores the present shaft position as the center (2048). The torque must be off. |

After each change the program reads the servo again so you can check the
result.

## Backups and restoring

- **Save backup of found servos...** saves the settings of every listed
  servo to one file. Do this before you change anything.
- Each change also saves a backup of that servo automatically, named
  `backup_<date>_<time>_id<n>_before_<change>.json`.
- **Restore from backup...** compares a backup with the selected servo,
  lists the settings that differ and, after you confirm, writes the saved
  values back. If the ID differs, only that servo may be connected.

## Test move

Use **Test move** to check that a servo turns.

1. Select the servo and set **Torque limit**, **Speed**, **Acceleration**
   and **Step**. Small values are safer.
2. Press **Hold (torque on)**. The servo holds its present position
   without jumping.
3. Use **Move -**, **Move +** and **Go to center**. Positions outside the
   angle limits are refused.
4. Press **Torque off** when you are done.

While a servo holds torque, scanning, reading other servos and changing
settings are disabled. Make sure nothing is attached that could be hit
when the servo turns.

## Closing

Closing the window turns the torque off if a servo is holding, then
closes the port. You do not need to press **Disconnect** first.

## Traffic

The **Traffic** view at the bottom shows every packet sent (`TX`) and
received (`RX`) in hexadecimal. Drag the bar above it to make it larger.

## Troubleshooting

| Message | What to check |
| --- | --- |
| Cannot open the port | The adapter is connected and no other program uses the port. |
| No reply from the servo | Wiring, power, baud rate and ID. |
| Several servos answered | Disconnect the other servos before changing the ID. |
| Could not confirm the written value | Read the servo again; restore from a backup if needed. |

## License

Bus Servo Tool is released under the MIT License (see `LICENSE`).

The program also contains software made by others (Python, pySerial,
Tcl/Tk, PyInstaller and others), each under its own license. See
`THIRD_PARTY_NOTICES.txt` and the `licenses` folder.
