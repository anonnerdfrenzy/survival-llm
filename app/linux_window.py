"""The app's window on Linux, in a process of its own (server.py starts it).

There are two kinds. "gtk" is WebKitGTK, which comes with most desktops, and so do its Python bindings: they only work
in the system's own Python, not in the one the app carries, so server.py runs this file with the system's Python and
this file loads the app's copy of pywebview (plain Python, so any version runs it). "qt" is the Qt the app carries,
run by the app's Python, for a system without WebKitGTK.

Usage: python3 linux_window.py '{"gui": "gtk" or "qt", "url", "title", "storage", "packages"}'
It prints {"shown": true} once the window is up, then answers the requests that come in on stdin, one JSON line each:
{"folder": START} shows the system's folder picker and prints {"folder": PATH or null}. It ends when the window is
closed, or when stdin does (the app quit or crashed).
"""
import json
import os
import sys
import threading

# WebKitGTK's faster drawing path shows an empty window with some graphics drivers (NVIDIA's above all), and this page
# has nothing that needs it.
os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")


def say(message):
    print(json.dumps(message), flush=True)


def main(options):
    sys.path.insert(0, options["packages"])
    # What each kind can't do without fails here, before any window. The name ties the window to survival-llm.desktop,
    # for its icon.
    sys.argv = ["survival-llm"]
    if options["gui"] == "gtk":
        from gi.repository import GLib
        from webview.platforms import gtk  # noqa: F401
        GLib.set_prgname("survival-llm")
    else:
        os.environ["QT_API"] = "pyside6"
        from webview.platforms import qt  # noqa: F401
        from qtpy.QtGui import QGuiApplication
        QGuiApplication.setDesktopFileName("survival-llm")
    import webview
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # source links go to the browser, not this window
    window = webview.create_window(options["title"], options["url"], width=1280, height=860, min_size=(420, 520),
                                   text_select=True)

    def requests():
        for line in sys.stdin:
            start = json.loads(line)["folder"]
            picked = window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
            say({"folder": picked[0] if picked else None})
        window.destroy()

    def shown():
        say({"shown": True})
        threading.Thread(target=requests, daemon=True).start()

    window.events.shown += shown
    webview.start(gui=options["gui"], private_mode=False, storage_path=options["storage"])


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))
