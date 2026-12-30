# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

# PyInstaller build specification for the end-user Windows executable.
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

project_root = Path(SPECPATH).parent
src_root = project_root / "src"
if sys.platform == "win32":
    hiddenimports = ["lang_checker.windows"]
elif sys.platform == "darwin":
    hiddenimports = ["lang_checker.macos"]
else:
    hiddenimports = ["lang_checker.linux_x11"]

a = Analysis(
    [str(src_root / "main.py")],
    pathex=[str(src_root)],
    binaries=[],
    datas=collect_data_files("wordfreq", includes=["data/small_en.msgpack.gz", "data/small_fa.msgpack.gz"]),
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="LangChecker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
