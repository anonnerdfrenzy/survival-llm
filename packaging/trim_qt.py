"""Leave only what the Linux app's window uses of Qt, which is a fifth of PySide6's files. build.sh runs this.

Usage: python3 packaging/trim_qt.py .../site-packages/PySide6
KEEP was worked out from what pywebview imports and what those files, QtWebEngineProcess and PLUGINS link to (readelf
-d); check it again when PYSIDE changes in build.sh, by opening the window with it.
"""
import os
import shutil
import sys

MODULES = {"QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtWebChannel", "QtWebEngineCore", "QtWebEngineWidgets",
           "QtPrintSupport"}
LIBRARIES = {"Core", "DBus", "Gui", "Network", "OpenGL", "Positioning", "PrintSupport", "Qml", "QmlMeta", "QmlModels",
             "QmlWorkerScript", "Quick", "QuickWidgets", "Svg", "WaylandClient", "WebChannel", "WebEngineCore",
             "WebEngineWidgets", "Widgets", "WlShellIntegration", "XcbQpa"}
PLUGINS = {"platforms", "xcbglintegrations", "wayland-shell-integration", "wayland-decoration-client",
           "wayland-graphics-integration-client", "platforminputcontexts", "platformthemes", "imageformats",
           "iconengines", "tls", "networkinformation"}


def keep(path):
    """Whether to keep a file, by its path inside PySide6/."""
    folder, name = os.path.split(path)
    if folder == "":
        return name.endswith(".py") or name.startswith("libpyside6.") or name.split(".")[0] in MODULES and ".so" in name
    if folder == "Qt/lib":
        return name.startswith("libicu") or name.removeprefix("libQt6").split(".")[0] in LIBRARIES
    if folder.startswith("Qt/plugins/"):  # not the on-screen keyboard, nor screens without a desktop
        return folder.split("/")[2] in PLUGINS and "virtualkeyboard" not in name and "eglfs" not in name
    if folder == "Qt/resources":
        return "devtools" not in name and "debug" not in name
    return path in ("Qt/libexec/QtWebEngineProcess", "Qt/translations/qtwebengine_locales/en-US.pak") \
        or folder.split("/")[0] in ("support", "shibokensupport")


root = sys.argv[1]
if not os.path.exists(os.path.join(root, "Qt", "libexec", "QtWebEngineProcess")):
    sys.exit(f"no Qt web engine in {root}: has PySide6 changed how it is packaged?")
for folder, _, names in os.walk(root, topdown=False):
    for name in names:
        full = os.path.join(folder, name)
        if not keep(os.path.relpath(full, root).replace(os.sep, "/")):
            os.remove(full)
    if not os.listdir(folder):
        shutil.rmtree(folder)
os.chmod(os.path.join(root, "Qt", "libexec", "QtWebEngineProcess"), 0o755)
