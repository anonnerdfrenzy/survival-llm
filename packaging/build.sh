#!/bin/bash
# Build the downloadable apps (run on a Mac with Xcode's command-line tools): a Mac app for Apple Silicon, a Windows
# folder and Linux folders for Intel/AMD and ARM processors. Each bundles a portable Python (python-build-standalone), pywebview for the app window,
# and the app code. The Mac app also carries Ollama (the AI engine); the others download it on first use, since
# Ollama for them is 1.5 GB. The AI model and the library are downloaded from inside the app.
# Output: dist/Survival-LLM-mac.zip, dist/Survival-LLM-windows.zip and dist/Survival-LLM-linux-{x86_64,aarch64}.tar.gz
#   build.sh mac   only the Mac app (dist/mac and its zip), as bin/dev --release runs it
#   build.sh linux only the Linux downloads; runs on Linux too
#   build.sh dev   only "Survival LLM Dev" in ~/Applications: the Mac app running the code in this folder (bin/dev)
set -euo pipefail
TARGET="${1:-all}"
case "$TARGET" in all|mac|linux|dev) ;; *) echo "usage: packaging/build.sh [mac|linux|dev]" >&2; exit 2 ;; esac

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(dirname "$HERE")"
CACHE="$HERE/cache"
DIST="$REPO/dist"
VERSION="$(cat "$HERE/VERSION")"
PBS_TAG="20261021"
PBS_PY="3.12.15"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG"
OLLAMA_VERSION="v0.40.11"
OLLAMA_URL="https://github.com/ollama/ollama/releases/download/$OLLAMA_VERSION"
PYWEBVIEW="pywebview==6.2.1"
PYPDF="pypdf==6.19.0"  # reads the PDFs people add to their own files (pure Python, same for Mac and Windows)
TRUSTSTORE="truststore==0.10.4"  # checks web certificates with the system's own store (pure Python)
ZSTANDARD="zstandard==0.26.0"  # unpacks Ollama for Linux, a .tar.zst
PYSIDE="6.12.1" PYSIDE_WEB="6.12.1.140"  # Qt (LGPL), the Linux app's window on a system without WebKitGTK

mkdir -p "$CACHE" "$DIST"

fetch_python() {  # $1 = target triple
  local file="cpython-$PBS_PY+$PBS_TAG-$1-install_only_stripped.tar.gz"
  [ -f "$CACHE/$file" ] || curl -L --fail -sS -o "$CACHE/$file" "$PBS_URL/$file"
  echo "$CACHE/$file"
}

copy_app() {  # $1 = destination folder for the app code
  mkdir -p "$1/library" "$1/app/static"
  cp "$REPO/core.py" "$REPO/memory.py" "$1/"
  cp "$REPO/library/search.py" "$REPO/library/passages.py" "$REPO/library/myfiles.py" "$1/library/"
  cp "$REPO/app/server.py" "$REPO/app/linux_window.py" "$1/app/"
  cp "$REPO/app/static/"* "$1/app/static/"
  cp "$REPO/LICENSE" "$REPO/README.md" "$REPO/SOURCES.md" "$1/"
  echo "$VERSION" > "$1/version.txt"  # the app compares it with the published update.json
}

fetch_ollama() {  # $1 = release file name; checked against Ollama's published checksums
  local file="ollama-$OLLAMA_VERSION-$1"
  [ -f "$CACHE/ollama-sha256-$OLLAMA_VERSION.txt" ] || curl -L --fail -sS -o "$CACHE/ollama-sha256-$OLLAMA_VERSION.txt" "$OLLAMA_URL/sha256sum.txt"
  [ -f "$CACHE/$file" ] || curl -L --fail -sS -o "$CACHE/$file" "$OLLAMA_URL/$1"
  local want; want="$(grep " \./$1\$" "$CACHE/ollama-sha256-$OLLAMA_VERSION.txt" | cut -d' ' -f1)"
  [ "$(shasum -a 256 "$CACHE/$file" | cut -d' ' -f1)" = "$want" ] || { echo "checksum mismatch: $file" >&2; exit 1; }
  echo "$CACHE/$file"
}

engine_json() {  # $1 = where to write it, $2 = a Python that runs here, $3 = Ollama release file name,
                 # $4 = the one with its libraries for AMD cards, if they come separately
  # Where the app fetches Ollama on first use (checked against Ollama's published checksum).
  local sums="$CACHE/ollama-sha256-$OLLAMA_VERSION.txt"
  [ -f "$sums" ] || curl -L --fail -sS -o "$sums" "$OLLAMA_URL/sha256sum.txt"
  "$2" - "$sums" "$OLLAMA_URL" "$1" "$3" "${4:-}" <<'PY'
import json, sys, urllib.request
sums, base, out, main, amd = sys.argv[1:]
def release(name):
    url = f"{base}/{name}"
    sha = next(line.split()[0] for line in open(sums) if line.split()[1] == "./" + name)
    size = int(urllib.request.urlopen(urllib.request.Request(url, method="HEAD")).headers["Content-Length"])
    return {"url": url, "bytes": size, "sha256": sha}
info = {**release(main), "version": base.rsplit("/", 1)[1]}
if amd:
    info["amd"] = release(amd)
json.dump(info, open(out, "w"), indent=1)
PY
}

host_python() {  # a Python that runs on this computer, for pip when building for another system
  local triple
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) triple=aarch64-apple-darwin ;;
    Linux-x86_64) triple=x86_64-unknown-linux-gnu ;;
    Linux-aarch64) triple=aarch64-unknown-linux-gnu ;;
    *) echo "can't build on $(uname -sm)" >&2; exit 1 ;;
  esac
  rm -rf "$CACHE/host-python"
  mkdir -p "$CACHE/host-python"
  tar -xzf "$(fetch_python "$triple")" -C "$CACHE/host-python"
  echo "$CACHE/host-python/python/bin/python3"
}

# ---------- Linux (x64 and ARM) ----------
# The window uses the system's WebKitGTK through the system's own Python, or else the Qt in here (app/linux_window.py).
# Nothing is compiled, so both build anywhere: the packages are plain Python, or ready-made for the named processor.
trim_python() {  # $1 = the python folder. Removes what the app never uses: libpython (the python3.12 program has
                 # Python built in), Tcl/Tk and IDLE, pip, zstandard's CFFI backend (it loads the C one), and what
                 # building C extensions needs.
  local lib="$1/lib/python3.12"
  [ -f "$1/bin/python3.12" ] && [ -d "$lib/site-packages/zstandard" ] || { echo "no Python in $1" >&2; exit 1; }
  rm -rf "$1"/lib/libpython3* "$1"/lib/libtcl* "$1"/lib/tcl[0-9]* "$1"/lib/tk[0-9]* "$1"/lib/itcl[0-9]* \
    "$1"/lib/thread[0-9]* "$1/lib/pkgconfig" "$1/include" "$1/share" \
    "$1"/bin/2to3* "$1"/bin/idle3* "$1"/bin/pip* "$1"/bin/pydoc3* "$1"/bin/python3*-config \
    "$lib/tkinter" "$lib/idlelib" "$lib/turtledemo" "$lib/lib2to3" "$lib/pydoc_data" "$lib/ensurepip" \
    "$lib"/config-3.12-* "$lib"/lib-dynload/_tkinter.* "$lib"/site-packages/pip "$lib"/site-packages/pip-* \
    "$lib"/site-packages/zstandard/_cffi.*
}
build_linux() {  # $1 = x86_64 or aarch64, $2 = a Python that runs here
  local lin="$DIST/linux-$1/survival-llm" py="$2" site glibc=34 engine=(ollama-linux-arm64.tar.zst)
  if [ "$1" = x86_64 ]; then engine=(ollama-linux-amd64.tar.zst ollama-linux-amd64-rocm.tar.zst); else glibc=39; fi
  rm -rf "$DIST/linux-$1"
  mkdir -p "$lin"
  tar -xzf "$(fetch_python "$1-unknown-linux-gnu")" -C "$lin"
  site="$lin/python/lib/python3.12/site-packages"
  "$py" -m pip install -q --no-compile --disable-pip-version-check --target "$site" --no-deps \
    "$PYWEBVIEW" "$PYPDF" "$TRUSTSTORE" proxy_tools bottle typing_extensions QtPy packaging
  "$py" -m pip install -q --no-compile --disable-pip-version-check --target "$site" --no-deps --upgrade \
    --platform "manylinux2014_$1" --platform "manylinux_2_${glibc}_$1" --python-version 3.12 --implementation cp \
    --abi cp312 --abi abi3 --only-binary=:all: \
    "$ZSTANDARD" "PySide6-Essentials==$PYSIDE" "PySide6-Addons==$PYSIDE" \
    "PySide6-WebEngine==$PYSIDE_WEB" "shiboken6==$PYSIDE"
  "$py" "$HERE/trim_qt.py" "$site/PySide6"
  trim_python "$lin/python"
  copy_app "$lin/app"
  engine_json "$lin/app/engine.json" "$py" "${engine[@]}"
  cp "$HERE/survival-llm.sh" "$lin/survival-llm"
  chmod +x "$lin/survival-llm"
  rm -f "$DIST/Survival-LLM-linux-$1.tar.gz"
  COPYFILE_DISABLE=1 tar -czf "$DIST/Survival-LLM-linux-$1.tar.gz" -C "$DIST/linux-$1" survival-llm  # no Mac ._ files
}
build_linuxes() {
  local py sums="$CACHE/ollama-sha256-$OLLAMA_VERSION.txt"
  [ -f "$sums" ] || curl -L --fail -sS -o "$sums" "$OLLAMA_URL/sha256sum.txt"  # before both builds want it
  py="$(host_python)"
  build_linux x86_64 "$py" & local first=$!
  build_linux aarch64 "$py" & local second=$!
  wait "$first" && wait "$second"
}
if [ "$TARGET" = linux ]; then
  build_linuxes
  ls -lh "$DIST"/Survival-LLM-linux-*.tar.gz
  exit 0
fi

info_plist() {  # $1 = app name (also its executable's), $2 = bundle id
  cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$1</string>
  <key>CFBundleDisplayName</key><string>$1</string>
  <key>CFBundleIdentifier</key><string>$2</string>
  <key>CFBundleExecutable</key><string>$1</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
  $( [ -f "$HERE/AppIcon.icns" ] && echo "<key>CFBundleIconFile</key><string>AppIcon</string>" )
</dict></plist>
EOF
}

# ---------- dev copy: the Mac app running the code in this folder, as it is when it starts (bin/dev) ----------
# The same Python, pywebview, launcher and Ollama as the real app, but its code is a link to this folder, and it has
# its own name, settings, memory and files, so an installed Survival LLM stays as it is. Not signed or sealed: it is
# built on this Mac, so macOS runs it as is.
if [ "$TARGET" = dev ]; then
  DEV_APP="$HOME/Applications/Survival LLM Dev.app"
  DEV_RES="$DEV_APP/Contents/Resources"
  PROFILE="$HOME/Library/Application Support/Survival LLM Dev"
  rm -rf "$DEV_APP"
  mkdir -p "$DEV_APP/Contents/MacOS" "$DEV_RES/ollama"
  tar -xzf "$(fetch_python aarch64-apple-darwin)" -C "$DEV_RES"
  "$DEV_RES/python/bin/python3" -m pip install -q --no-compile --disable-pip-version-check "$PYWEBVIEW" "$PYPDF" "$TRUSTSTORE"
  rm -rf "$DEV_RES/python/lib/python3.12/site-packages/PyObjCTest"
  tar -xzf "$(fetch_ollama ollama-darwin.tgz)" -C "$DEV_RES/ollama"
  ln -s "$REPO" "$DEV_RES/app"
  clang -O2 -arch arm64 -mmacosx-version-min=14.0 -DSURVIVAL_LLM_DEV "$HERE/launcher.c" \
    -o "$DEV_APP/Contents/MacOS/Survival LLM Dev" -I"$DEV_RES/python/include/python3.12" -L"$DEV_RES/python/lib" \
    -lpython3.12 -Wl,-rpath,@executable_path/../Resources/python/lib
  printf '%s\n' "SURVIVAL_LLM_DEV=1" "SURVIVAL_LLM_APP_DIR=$PROFILE" "SURVIVAL_LLM_FILES=$PROFILE/files" > "$DEV_RES/dev.env"
  info_plist "Survival LLM Dev" org.survival-llm.dev > "$DEV_APP/Contents/Info.plist"
  [ -f "$HERE/AppIcon.icns" ] && cp "$HERE/AppIcon.icns" "$DEV_RES/"
  echo "Built $DEV_APP"
  exit 0
fi

# ---------- macOS (Apple Silicon) ----------
APP="$DIST/mac/Survival LLM.app"
RES="$APP/Contents/Resources"
rm -rf "$DIST/mac"
mkdir -p "$APP/Contents/MacOS" "$RES"
tar -xzf "$(fetch_python aarch64-apple-darwin)" -C "$RES"
"$RES/python/bin/python3" -m pip install -q --no-compile --disable-pip-version-check "$PYWEBVIEW" "$PYPDF" "$TRUSTSTORE"
rm -rf "$RES/python/lib/python3.12/site-packages/PyObjCTest"  # pyobjc's own test suite
copy_app "$RES/app"
clang -O2 -arch arm64 -mmacosx-version-min=14.0 "$HERE/launcher.c" -o "$APP/Contents/MacOS/Survival LLM" \
  -I"$RES/python/include/python3.12" -L"$RES/python/lib" -lpython3.12 \
  -Wl,-rpath,@executable_path/../Resources/python/lib
info_plist "Survival LLM" org.survival-llm.app > "$APP/Contents/Info.plist"
[ -f "$HERE/AppIcon.icns" ] && cp "$HERE/AppIcon.icns" "$APP/Contents/Resources/"
xattr -cr "$APP"  # no stray extended attributes in the zip (other unzippers turn them into files that break the seal)
codesign --force --deep --sign - "$APP" 2>/dev/null   # ad-hoc signature; Apple Silicon refuses unsigned code
# Ollama goes in after that, keeping its own Developer ID signature: macOS then runs it without a prompt even from
# a downloaded copy. Re-sealing the app (not --deep) records its files without re-signing them.
mkdir -p "$RES/ollama"
tar -xzf "$(fetch_ollama ollama-darwin.tgz)" -C "$RES/ollama"
codesign --force --sign - "$APP"
rm -f "$DIST/Survival-LLM-mac.zip"
(cd "$DIST/mac" && ditto -c -k --norsrc --noextattr --keepParent "Survival LLM.app" "$DIST/Survival-LLM-mac.zip")
if [ "$TARGET" = mac ]; then
  ls -lh "$DIST/Survival-LLM-mac.zip"
  exit 0
fi

# ---------- Windows (x64) ----------
WIN="$DIST/windows/Survival LLM"
rm -rf "$DIST/windows"
mkdir -p "$WIN"
tar -xzf "$(fetch_python x86_64-pc-windows-msvc)" -C "$WIN"
# pip judges dependencies by the computer it runs on, so the Windows ones are named here; proxy_tools only exists
# as source, and it is plain Python, so the copy pip just made for the Mac is reused.
"$RES/python/bin/python3" -m pip install -q --no-compile --disable-pip-version-check --target "$WIN/python/Lib/site-packages" \
  --platform win_amd64 --python-version 3.12 --implementation cp --only-binary=:all: --no-deps \
  "$PYWEBVIEW" "$PYPDF" "$TRUSTSTORE" pythonnet==3.2.1 clr_loader==0.3.1 cffi==2.1.1 pycparser bottle typing_extensions
cp -R "$RES/python/lib/python3.12/site-packages/proxy_tools" "$WIN/python/Lib/site-packages/"
copy_app "$WIN/app"
# Microsoft's WebView2 installer (about 2 MB, free to ship with apps): the app runs it on a PC without WebView2, which
# the app window needs (issue #17). It fetches the current WebView2 itself, so this file rarely needs refreshing.
WV2="$CACHE/MicrosoftEdgeWebview2Setup.exe"
[ -f "$WV2" ] || curl -L --fail -sS -o "$WV2" "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
[ "$(head -c 2 "$WV2")" = "MZ" ] || { echo "not a Windows program: $WV2" >&2; rm -f "$WV2"; exit 1; }
cp "$WV2" "$WIN/app/"
engine_json "$WIN/app/engine.json" "$RES/python/bin/python3" ollama-windows-amd64.zip
# pythonw runs without a console window; this .bat only starts it and closes.
printf '%s\r\n' \
  '@echo off' \
  'start "" /D "%USERPROFILE%" "%~dp0python\pythonw.exe" "%~dp0app\app\server.py"' > "$WIN/Survival LLM.bat"
(cd "$DIST/windows" && rm -f "$DIST/Survival-LLM-windows.zip" && zip -qr "$DIST/Survival-LLM-windows.zip" "Survival LLM")

build_linuxes

ls -lh "$DIST"/*.zip "$DIST"/*.tar.gz
