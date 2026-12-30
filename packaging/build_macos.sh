#!/usr/bin/env bash
# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail

cd "$(dirname "$0")/.."

if [ "$(uname -s)" != "Darwin" ]; then
    echo "This script must run on macOS." >&2
    exit 1
fi

arch="$(uname -m)"
case "$arch" in
    arm64|x86_64) ;;
    *)
        echo "Unsupported macOS architecture: $arch" >&2
        exit 1
        ;;
esac

uv sync --frozen --group build
version="$(uv run --frozen --group build python packaging/prepare_release.py prepare --allow-empty-thumbprints)"
uv run --frozen --group build python packaging/check_licenses.py
uv run --frozen --group build python packaging/check_build_licenses.py
uv run --frozen --group build python -m PyInstaller --clean --noconfirm packaging/lang_checker.spec
uv run --frozen --group build python packaging/verify_release.py --pyinstaller dist/LangChecker

if [ "$(dist/LangChecker --version)" != "Lang Checker $version" ]; then
    echo "Built executable version does not match $version." >&2
    exit 1
fi
classification="$(dist/LangChecker --check sghl)"
case "$classification" in
    *CORRECT*) ;;
    *)
        echo "Built executable failed the classification check: $classification" >&2
        exit 1
        ;;
esac

stage="dist/macos/LangChecker-$version-macOS-$arch"
rm -rf "$stage"
mkdir -p "$stage/sbom" "$stage/licenses"
install -m755 dist/LangChecker "$stage/LangChecker"
install -m644 LICENSE NOTICE THIRD_PARTY_NOTICES.md PRIVACY.md "$stage/"
cp -R licenses/. "$stage/licenses/"
chmod -R u=rwX,go=rX "$stage/licenses"
install -m644 sbom/runtime.cdx.json "$stage/sbom/runtime.cdx.json"

cat > "$stage/README.txt" <<EOF
Lang Checker $version for macOS ($arch)

This package contains the command-line detector and the experimental native
macOS automatic backend (Quartz event tap, Text Input Sources, and Accessibility
permission):

  LangChecker --check sghl
  LangChecker --stdin
  LangChecker --doctor
  LangChecker

Automatic correction requires Accessibility permission in System Settings >
Privacy & Security > Accessibility and an enabled Persian input source. The
native macOS backend has not been live-validated on physical hardware in this
repository's CI; verify it on your macOS version before relying on it.

To install the commands for the current user, open this disk image in Finder or
run in Terminal (replace the volume path if macOS mounted it elsewhere):

  mkdir -p ~/.local/bin
  cp "/Volumes/Lang Checker $version/LangChecker" ~/.local/bin/langchecker
  chmod +x ~/.local/bin/langchecker

Make sure ~/.local/bin is on your PATH, or copy the binary to a directory that
is already on your PATH, such as /usr/local/bin.

To remove it later, delete that langchecker file. Lang Checker keeps no user
data. License and third-party notices are in this volume.
EOF

mkdir -p dist/release
dmg="dist/release/LangChecker-$version-macOS-$arch.dmg"
rm -f "$dmg"
hdiutil create \
    -volname "Lang Checker $version" \
    -srcfolder "$stage" \
    -ov \
    -format UDZO \
    "$dmg"
uv run --frozen --group build python packaging/verify_release.py --dmg "$dmg"

echo "Release artifact:"
echo "  $dmg"
