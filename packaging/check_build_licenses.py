# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Match pinned build tools to the upstream license copies we distribute."""

from __future__ import annotations

import sys
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).parents[1]
PACKAGES = {
    "altgraph": ("0.17.5", {"LICENSE": "altgraph-0.17.5-LICENSE"}),
    "packaging": ("26.4", {
        "LICENSE": "packaging-26.4-LICENSE",
        "LICENSE.APACHE": "packaging-26.4-LICENSE.APACHE",
        "LICENSE.BSD": "packaging-26.4-LICENSE.BSD",
    }),
    "pyinstaller": ("6.22.3", {"COPYING.txt": "pyinstaller-6.22.3-COPYING.txt"}),
    "pyinstaller-hooks-contrib": ("2026.11", {"LICENSE": "pyinstaller-hooks-contrib-2026.11-LICENSE"}),
    "setuptools": ("84.2.1", {"LICENSE": "setuptools-84.2.1-LICENSE"}),
}
if sys.platform == "win32":
    PACKAGES.update({
        "pefile": ("2024.8.26", {"LICENSE": "pefile-2024.8.26-LICENSE"}),
        "pywin32-ctypes": ("0.2.3", {"LICENSE.txt": "pywin32-ctypes-0.2.3-LICENSE.txt"}),
    })
elif sys.platform == "darwin":
    PACKAGES["macholib"] = ("1.16.4", {"LICENSE": "macholib-1.16.4-LICENSE"})


def check() -> None:
    for name, (version, license_files) in PACKAGES.items():
        installed = distribution(name)
        if installed.version != version:
            raise ValueError(f"{name} is {installed.version}, expected {version}")
        for wheel_name, notice_name in license_files.items():
            candidates = [file for file in installed.files or []
                          if str(file).split("/", 1)[0].endswith(".dist-info")
                          and str(file).endswith("/" + wheel_name)]
            if len(candidates) != 1:
                raise ValueError(f"Expected one {name} {wheel_name}, found {candidates!r}")
            wheel_bytes = Path(installed.locate_file(candidates[0])).read_bytes()
            notice_bytes = (ROOT / "licenses" / notice_name).read_bytes()
            if wheel_bytes.replace(b"\r\n", b"\n") != notice_bytes.replace(b"\r\n", b"\n"):
                raise ValueError(f"{name} license differs from licenses/{notice_name}")


if __name__ == "__main__":
    check()
    print("Pinned build tool licenses verified")
