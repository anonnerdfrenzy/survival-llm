"""Checks for the Linux app (app/server.py): the memory it counts, its AI engine download (a .tar.zst), replacing
itself with an update, its entry in the applications menu, the Trash, and talking to its window's process.
No Linux needed: the system, the downloads and the window are stand-ins.

Usage: .venv/bin/python tests/linux_test.py"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import types

TMP = os.path.realpath(tempfile.mkdtemp(prefix="linux-test-"))
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_FILES=os.path.join(TMP, "files"),
                  SURVIVAL_LLM_LIBRARY=os.path.join(TMP, "library"), XDG_DATA_HOME=os.path.join(TMP, "data"),
                  OLLAMA_HOST="127.0.0.1:9")
os.makedirs(os.environ["SURVIVAL_LLM_APP_DIR"])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import server  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


def raises(call, kind=Exception):
    try:
        call()
    except kind as exc:
        return str(exc) or type(exc).__name__
    return None


def write(path, text="", mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def tar_of(path, folder, compress=""):
    with tarfile.open(path, "w:" + compress) as tar:
        for name in os.listdir(folder):
            tar.add(os.path.join(folder, name), name)


sys.platform = "linux"  # from here on; the modules above are loaded as this computer needs them

# ---- which models a computer gets: Linux keeps some memory back, and a 32 GB PC must still count as 32 GB ----
BLOCKS = {"block_size_bytes": "8000000\n", **{f"memory{n}/online": "1\n" for n in range(256)}, "memory256/online": "0\n"}
real_open, real_listdir = open, os.listdir


def fake_open(path, *args, **kwargs):
    if str(path).startswith("/sys/devices/system/memory"):
        name = str(path)[len("/sys/devices/system/memory/"):]
        if name not in BLOCKS:
            raise FileNotFoundError(path)
        return io.StringIO(BLOCKS[name])
    return real_open(path, *args, **kwargs)


server.open = fake_open
os.listdir = lambda path=".": sorted({n.split("/")[0] for n in BLOCKS}) if path == "/sys/devices/system/memory" \
    else real_listdir(path)
check("installed memory, without the blocks that are off", server.ram_gb() == 32, server.ram_gb())
BLOCKS.clear()
plain = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
check("no list of memory blocks: the kernel's own figure", server.ram_gb() == plain, server.ram_gb())
del server.open
os.listdir = real_listdir
server.ram_gb, server.disk_free_gb = (lambda: 48), (lambda path=None: 500)
rows = server.machine_catalog([])
check("a PC with 48 GB gets Nemotron Lightning, in the build for PCs",
      [r["model"] for r in rows if r["recommended"]] == ["nemotron-3.5-lightning:30b-a3b"], rows)

# ---- the AI engine: a .tar.zst with links in it, checked before it is unpacked ----
src = os.path.join(TMP, "engine")
write(os.path.join(src, "bin", "ollama"), "#!/bin/sh\n", 0o755)
write(os.path.join(src, "lib", "ollama", "libggml.so.0"), "x")
os.symlink("libggml.so.0", os.path.join(src, "lib", "ollama", "libggml.so"))
packed = os.path.join(TMP, "engine.tar")
tar_of(packed, src)
with open(packed, "rb") as f:
    data = f.read()
sys.modules["zstandard"] = types.SimpleNamespace(  # the test's archive isn't really compressed
    ZstdDecompressor=lambda: types.SimpleNamespace(stream_reader=lambda f: f))
server.ENGINE_DIR = os.path.join(TMP, "settings", "ollama")
server.ENGINE = os.path.join(server.ENGINE_DIR, "bin", "ollama")
info = {"url": "https://example.com/ollama-linux-amd64.tar.zst", "bytes": len(data), "version": "v1",
        "sha256": hashlib.sha256(data).hexdigest()}
server.engine_info = lambda: info
server.start_ollama = lambda: None
server.downloads["engine"] = {}


def fake_download(key, url, path, size, *_):
    with open(path, "wb") as f:
        f.write(data)


server._download = fake_download
server.engine_worker("engine")
check("engine unpacked, and it can run", os.access(server.ENGINE, os.X_OK))
check("engine's links kept", os.path.islink(os.path.join(server.ENGINE_DIR, "lib", "ollama", "libggml.so")))
check("engine found", server.ollama_locations() == (None, server.ENGINE), server.ollama_locations())
check("engine download cleaned up", os.listdir(os.path.join(TMP, "settings")) == ["ollama"],
      os.listdir(os.path.join(TMP, "settings")))
info["sha256"] = "0" * 64
check("a damaged engine is refused", "damaged" in (raises(lambda: server.engine_worker("engine")) or ""))
check("and the one that worked is still there", os.access(server.ENGINE, os.X_OK))

# ---- updates ----
package = {"url": "https://example.com/x.tar.gz", "bytes": 1, "sha256": "0" * 64}
check("update.json with a Linux download", server.valid_update({"version": "9.0", "linux": package}))
check("a broken Linux download is refused", not server.valid_update({"version": "9.0", "linux": {"url": "x"}}))
server.updates["data"] = {"version": "999.0", "mac": package}
check("no Linux download, no update offered", server.newer_app() is None)
server.updates["data"] = {"version": "999.0", "linux": package}
check("a Linux download is offered", server.newer_app() is not None)


def app_folder(folder, version):
    for path in (("survival-llm",), ("python", "bin", "python3")):
        write(os.path.join(folder, *path), "#!/bin/sh\n", 0o755)
    write(os.path.join(folder, "app", "version.txt"), version)
    write(os.path.join(folder, "app", "app", "static", "icon.svg"))


def version_in(folder):
    with open(os.path.join(folder, "app", "version.txt")) as f:
        return f.read()


apps = os.path.join(TMP, "my $apps")
where = os.path.join(apps, "survival-llm")
app_folder(where, "1")
app_folder(os.path.join(TMP, "new", "survival-llm"), "2")
update = os.path.join(TMP, "update.tar.gz")
tar_of(update, os.path.join(TMP, "new"), "gz")
server.ROOT = os.path.join(where, "app")
check("knows where it is installed", server.install_location() == where, server.install_location())
bad = os.path.join(TMP, "bad.tar.gz")
tar_of(bad, src, "gz")
check("an update without the app is refused", "didn't contain" in (raises(lambda: server.install_linux(bad, where)) or ""))
check("and this version stays, with nothing left behind", version_in(where) == "1" and os.listdir(apps) == ["survival-llm"],
      os.listdir(apps))
real_rename = os.rename


def stuck(a, b):  # the first move works, then nothing more does
    if os.path.basename(b) != "old":
        raise OSError("disk trouble")
    real_rename(a, b)


os.rename = stuck
raises(lambda: server.install_linux(update, where))
os.rename = real_rename
left = [n for n in os.listdir(apps) if n.startswith(".survival-llm-update")]
check("a swap that can't be undone never deletes the only copy",
      left and version_in(os.path.join(apps, left[0], "old")) == "1", os.listdir(apps))
os.rename(os.path.join(apps, left[0], "old"), where)
server.shutil.rmtree(os.path.join(apps, left[0]))
helper = server.install_linux(update, where)
check("the new version is in place", version_in(where) == "2", version_in(where))
write(os.path.join(where, "survival-llm"), f'#!/bin/sh\necho started > "{TMP}/started"\n', 0o755)
gone = subprocess.Popen(["true"])
gone.wait()
subprocess.run([str(gone.pid) if a == str(os.getpid()) else a for a in helper["cmd"]], check=True, timeout=30)
check("once this copy has quit, the new one starts and the old one is deleted",
      os.path.exists(os.path.join(TMP, "started")) and os.listdir(apps) == ["survival-llm"], os.listdir(apps))

# ---- the applications menu ----
entry = os.path.join(TMP, "data", "applications", "survival-llm.desktop")
server.add_to_menu()
with open(entry) as f:
    text = f.read()
check("menu entry starts this copy, its path quoted", f'Exec="{apps}/survival-llm/survival-llm"'.replace("$", "\\\\$")
      in text.splitlines(), text)
server.ROOT = ROOT
os.remove(entry)
server.add_to_menu()
check("a copy run from source stays out of the menu", not os.path.exists(entry))

# ---- removing one of their files: to the Trash, and never for good ----
mine = os.path.join(TMP, "files", "-plan.txt")
write(mine)
real_run, ran = subprocess.run, []
subprocess.run = lambda cmd, **kw: ran.append(cmd)
server.to_trash(mine)
check("goes to the Trash", ran == [["gio", "trash", "--", mine]], ran)


def missing(cmd, **kw):
    raise FileNotFoundError(cmd[0])


subprocess.run = missing
check("without a Trash it says so and keeps the file", raises(lambda: server.to_trash(mine)) and os.path.exists(mine))
subprocess.run = real_run

# ---- the window: a process that says when it is up, then answers the folder picker ----
WINDOW = """import json, sys
print("a system library's chatter")
print(json.dumps({"shown": True}), flush=True)
for line in sys.stdin:
    start = json.loads(line)["folder"]
    print(json.dumps({"folder": start + "/picked" if start else None}), flush=True)
"""
real_popen = subprocess.Popen
script = [WINDOW]
subprocess.Popen = lambda cmd, **kw: real_popen([sys.executable, "-c", script[0]], **kw)
real_spec = server.importlib.util.find_spec
server.importlib.util.find_spec = lambda name: types.SimpleNamespace(origin="/packages/webview/__init__.py")
window = server.LinuxWindow("http://127.0.0.1:1/", "Survival LLM")
check("folder picked", window.create_file_dialog(None, directory="/home/me") == ("/home/me/picked",))
check("folder picker cancelled", window.create_file_dialog(None, directory="") is None)
window.destroy()
window.wait()
check("folder picker after the window closed", window.create_file_dialog(None, directory="/home/me") is None)
script[0] = "raise SystemExit('no WebKitGTK')"
check("no web view: says what to install", "gir1.2-webkit2" in (raises(lambda: server.LinuxWindow("x", "y"), OSError) or ""))
subprocess.Popen = real_popen
server.importlib.util.find_spec = real_spec

print("all passed" if not FAILS else f"{len(FAILS)} failed: {FAILS}")
sys.exit(1 if FAILS else 0)
