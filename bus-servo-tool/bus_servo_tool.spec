# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller settings for the Bus Servo Tool executable.

Build from this folder with::

    pyinstaller bus_servo_tool.spec --noconfirm

The program is written to ``dist/BusServoTool/``, together with the
README and the license files. Copy that whole folder; the executable does
not run on its own.
"""

import shutil
from pathlib import Path

DOCUMENTS = ["README.md", "LICENSE", "THIRD_PARTY_NOTICES.txt"]
LICENSE_DIR = "licenses"

a = Analysis(
    ["src/bus_servo_tool/__main__.py"],
    pathex=["src"],
    excludes=["pytest", "unittest", "pydoc"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BusServoTool",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="BusServoTool")

# Place the README and the license texts next to the executable.
source_dir = Path(SPECPATH)
target_dir = Path(DISTPATH) / "BusServoTool"
for name in DOCUMENTS:
    shutil.copy2(source_dir / name, target_dir / name)
shutil.copytree(source_dir / LICENSE_DIR, target_dir / LICENSE_DIR,
                dirs_exist_ok=True)
