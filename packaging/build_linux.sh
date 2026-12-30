#!/usr/bin/env bash
# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail

cd "$(dirname "$0")/.."

tools="${LANG_CHECKER_BUILD_TOOLS:-.build-tools}"
mkdir -p "$tools" dist/release

machine="$(uname -m)"
case "$machine" in
  x86_64)
    nfpm_arch="x86_64"
    deb_arch="amd64"
    rpm_arch="x86_64"
    appimage_arch="x86_64"
    nfpm_sha256="494554fc9105c0bcea5c5e8e6cb9b4ac155ff5b22f27501c9e9e8d8803ca1c15"
    appimagetool_sha256="e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03"
    runtime_sha256="617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"
    ;;
  aarch64|arm64)
    nfpm_arch="arm64"
    deb_arch="arm64"
    rpm_arch="aarch64"
    appimage_arch="aarch64"
    nfpm_sha256="c8fbda66464c76d0dff238ac6edbca5d818c14b333a10611f7dd9a492b7cefde"
    appimagetool_sha256="d6a061996de690434996c2a523eafedd0a23780aaf02d69ce364537e71607e94"
    runtime_sha256="9a72a744d221576c9347ec074243acc5c3c7568896b12714e0e82e9f0bf47900"
    ;;
  *)
    echo "Unsupported Linux architecture: $machine" >&2
    exit 1
    ;;
esac

download() {
    local url="$1"
    local output="$2"
    local expected="$3"
    if [ -f "$output" ] && printf '%s  %s\n' "$expected" "$output" | sha256sum --check --status; then
        return
    fi
    local temporary="${output}.download"
    curl --fail --silent --show-error --location "$url" --output "$temporary"
    printf '%s  %s\n' "$expected" "$temporary" | sha256sum --check -
    mv "$temporary" "$output"
}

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

root="dist/linux/root"
appdir="dist/appimage/LangChecker.AppDir"
rm -rf "$root" "$appdir"
install -Dm755 dist/LangChecker "$root/usr/bin/langchecker"
install -Dm644 packaging/linux/langchecker.desktop "$root/usr/share/applications/langchecker.desktop"
install -Dm644 packaging/linux/langchecker.svg "$root/usr/share/icons/hicolor/scalable/apps/langchecker.svg"
install -Dm644 packaging/linux/langchecker.png "$root/usr/share/icons/hicolor/256x256/apps/langchecker.png"
doc="$root/usr/share/doc/langchecker"
install -Dm644 LICENSE "$doc/LICENSE"
install -Dm644 NOTICE "$doc/NOTICE"
install -Dm644 THIRD_PARTY_NOTICES.md "$doc/THIRD_PARTY_NOTICES.md"
install -Dm644 PRIVACY.md "$doc/PRIVACY.md"
mkdir -p "$doc/licenses" "$doc/sbom"
cp -R licenses/. "$doc/licenses/"
chmod -R u=rwX,go=rX "$doc/licenses"
install -Dm644 sbom/runtime.cdx.json "$doc/sbom/runtime.cdx.json"

mkdir -p "$appdir/usr"
cp -R "$root/usr/." "$appdir/usr/"
install -m644 packaging/linux/langchecker.desktop "$appdir/langchecker.desktop"
install -m644 packaging/linux/langchecker.svg "$appdir/langchecker.svg"
install -m644 packaging/linux/langchecker.png "$appdir/langchecker.png"
cat > "$appdir/AppRun" <<'EOF'
#!/bin/sh
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/usr/bin/langchecker" "$@"
EOF
chmod +x "$appdir/AppRun"

nfpm_version="2.49.2"
nfpm_archive="$tools/nfpm_${nfpm_version}.tar.gz"
download \
    "https://github.com/goreleaser/nfpm/releases/download/v${nfpm_version}/nfpm_${nfpm_version}_Linux_${nfpm_arch}.tar.gz" \
    "$nfpm_archive" \
    "$nfpm_sha256"
rm -rf "$tools/nfpm-extract"
mkdir -p "$tools/nfpm-extract"
tar -xzf "$nfpm_archive" -C "$tools/nfpm-extract" nfpm
install -m755 "$tools/nfpm-extract/nfpm" "$tools/nfpm-bin"

release_dir="$PWD/dist/release"
deb="$release_dir/LangChecker-$version-linux-$deb_arch.deb"
rpm="$release_dir/LangChecker-$version-linux-$rpm_arch.rpm"
appimage="$release_dir/LangChecker-$version-linux-$appimage_arch.AppImage"
rm -f "$deb" "$rpm" "$appimage"

sed \
    -e "s|__ARCH__|$deb_arch|g" \
    -e "s|__VERSION__|$version|g" \
    -e "s|__ROOT__|$PWD|g" \
    packaging/linux/nfpm.yaml > dist/linux/nfpm.yaml
"$tools/nfpm-bin" package --config dist/linux/nfpm.yaml --packager deb --target "$deb"
"$tools/nfpm-bin" package --config dist/linux/nfpm.yaml --packager rpm --target "$rpm"

appimagetool="$tools/appimagetool-$appimage_arch.AppImage"
download \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${appimage_arch}.AppImage" \
    "$appimagetool" \
    "$appimagetool_sha256"
chmod +x "$appimagetool"
runtime="$tools/runtime-$appimage_arch"
download \
    "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-${appimage_arch}" \
    "$runtime" \
    "$runtime_sha256"
chmod +x "$runtime"
ARCH="$appimage_arch" VERSION="$version" APPIMAGE_EXTRACT_AND_RUN=1 \
    "$appimagetool" --runtime-file "$(realpath "$runtime")" "$(realpath "$appdir")" "$appimage"
chmod +x "$appimage"

uv run --frozen --group build python packaging/verify_release.py \
    --deb "$deb" \
    --rpm "$rpm" \
    --appimage "$appimage"

echo "Release artifacts:"
echo "  $deb"
echo "  $rpm"
echo "  $appimage"
