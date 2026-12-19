# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Ensure the published CycloneDX file covers every locked runtime package."""

from __future__ import annotations

import json
from pathlib import Path

from check_licenses import locked_runtime

ROOT = Path(__file__).parents[1]


def check() -> None:
    sbom = json.loads((ROOT / "sbom" / "runtime.cdx.json").read_text(encoding="utf-8"))
    if sbom.get("bomFormat") != "CycloneDX" or sbom.get("specVersion") != "1.5":
        raise ValueError("Unexpected SBOM format")
    actual = {item["name"]: item["version"] for item in sbom["components"]}
    expected = locked_runtime()
    if actual != expected:
        raise ValueError(f"SBOM inventory differs from uv.lock: {actual!r}")


if __name__ == "__main__":
    check()
    print("CycloneDX inventory verified")
