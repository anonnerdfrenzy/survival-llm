"""Checks for saving an article from the reader (POST /api/save and /api/saved/open in app/server.py): the file goes
beside Your files, never inside it, holds the article's header and text, and isn't written twice.
No Ollama: a tiny library is built in a temporary folder, and the server runs on a free port.

Usage: .venv/bin/python tests/save_route_test.py"""
import contextlib
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from unittest import mock

TMP = tempfile.mkdtemp(prefix="save-route-test-")
LIB = os.path.join(TMP, "library")
FILES = os.path.join(TMP, "home", "Survival LLM Files")
SAVED = os.path.join(TMP, "home", "Survival LLM Saved Articles")
# The home folder too: a save that falls back to it must land in the test folder (Windows reads USERPROFILE).
os.environ.update(HOME=os.path.join(TMP, "home"), USERPROFILE=os.path.join(TMP, "home"))
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_FILES=FILES,
                  SURVIVAL_LLM_LIBRARY=LIB, LIBRARY_OUT=LIB, OLLAMA_HOST="127.0.0.1:9")
sys.argv = sys.argv[:1]  # build_library.py reads its options from the command line at import
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "app"))
os.makedirs(os.path.join(LIB, "text"))
os.makedirs(FILES)
try:
    import fcntl  # noqa: F401
except ImportError:  # Windows has no fcntl; build_library.py needs it only for the build lock, which this test never takes
    import types
    sys.modules["fcntl"] = types.ModuleType("fcntl")
from library import build_library, myfiles  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


STEPS = ("Cool the burn under cool running water for 20 minutes. " * 30).strip()  # more than one passage
BURNS = ("Burns are common at home.\n\n# What to do\n\n" + STEPS + "\n\n# When to get help\n\n"
         "Get help for a burn bigger than your palm.")
db = build_library.open_db()
source_id = db.execute("INSERT INTO sources(key, label, topic, origin, done) VALUES('medlineplus','MedlinePlus (NIH)',"
                       "'medical','',1)").lastrowid
writer = build_library.SourceWriter(db, source_id, "medlineplus", "MedlinePlus (NIH)")
writer.add("Burns: first aid", "https://medlineplus.gov/burns.html", BURNS)
writer.close()
db.execute("UPDATE sources SET docs=1 WHERE id=?", (source_id,))
try:
    db.execute("UPDATE sources SET license='Public domain' WHERE id=?", (source_id,))
except Exception:  # a build without the license column: the line is left out
    pass
db.commit()
db.close()

import server  # noqa: E402

opened = []
server.open_folder = opened.append
httpd = server.make_server(0)
server.PORT = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def post(path, body, token=True):
    req = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{path}", method="POST", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"X-Token": server.TOKEN} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


lib = server.library()
parts = lib.document(lib.search("burn")[0]["id"])["parts"]
ids = [p["id"] for p in parts]
check("the test article has several passages", len(ids) >= 3, ids)


def probes_during_sync():
    """How many times the Your files sync checked a folder for writing: on Windows each check writes a test file."""
    with mock.patch.object(server.saved, "writable", wraps=server.saved.writable) as probe:
        server.sync_my_files()
    return probe.call_count


check("before the first save, the Your files sync checks no folder for writing", probes_during_sync() == 0)
code, out = post("/api/save", {"id": ids[-1]})
path = out.get("path", "")
check("saving a library article answers 200 with the file's path", code == 200 and os.path.isfile(path), (code, out))
check("the file is in the Saved Articles folder beside Your files, not inside it",
      os.path.dirname(path) == SAVED and not path.startswith(FILES + os.sep) and out.get("folder") == SAVED, path)
with open(path, encoding="utf-8") as f:
    text = f.read()
check("the file has the title, source, web address and the whole article",
      text.startswith("Burns: first aid\n") and "MedlinePlus (NIH)" in text and "https://medlineplus.gov/burns.html" in text
      and "common at home" in text and "bigger than your palm" in text, text[:300])
check("Your files stays empty, so search never shows the copy", os.listdir(FILES) == [], os.listdir(FILES))
code, again = post("/api/save", {"id": ids[0]})
check("saving it again (from another passage) writes no second file", code == 200 and again.get("already") is True
      and again.get("path") == path and len(os.listdir(SAVED)) == 1, (again, os.listdir(SAVED)))

check("an id from the person's own files is refused", post("/api/save", {"id": myfiles.ID_OFFSET + 1})[0] == 400)
check("the library changed since the page opened the article: 409, nothing saved",
      post("/api/save", {"id": ids[0], "doc_id": -5})[0] == 409 and len(os.listdir(SAVED)) == 1)
check("a number too big for an id is 400, not a dropped connection", post("/api/save", {"id": 1e400})[0] == 400)
check("an unknown id is 404", post("/api/save", {"id": 999999})[0] == 404)
check("a missing or bad id is 400", post("/api/save", {})[0] == 400 and post("/api/save", {"id": "x"})[0] == 400)
check("no token: 403", post("/api/save", {"id": ids[0]}, token=False)[0] == 403)

# ---------- one passage ----------

texts = {p["id"]: p["text"] for p in parts}
steps = next(i for i in ids if "Cool the burn" in texts[i])
code, out = post("/api/save", {"id": steps, "passage": True})
with open(out.get("path", os.devnull), encoding="utf-8") as f:
    one = f.read()
number = ids.index(steps) + 1
check("saving a passage writes only that passage, named by its heading and number",
      code == 200 and out["name"] == f"Burns first aid - What to do, passage {number} (MedlinePlus (NIH)).txt"
      and out["heading"] == "What to do" and out["number"] == number
      and one.split("\n---\n", 1)[1].strip() == texts[steps].strip(), (code, out, one[:200]))
check("its header names the article and the passage's place",
      f"Passage {number} of {len(ids)} from “Burns: first aid”." in one, one[:300])
code, again = post("/api/save", {"id": steps, "passage": True})
check("the same passage again is the same file", again.get("already") is True and again.get("path") == out["path"], again)
last = next(i for i in ids if "bigger than your palm" in texts[i] and i != steps)
code, other = post("/api/save", {"id": last, "passage": True})
check("another passage is another file", code == 200 and other["path"] != out["path"] and other.get("already") is False
      and other["number"] == ids.index(last) + 1, other)

code, out = post("/api/saved/open", {})
check("Open folder opens the Saved Articles folder", code == 200 and opened == [SAVED], opened)
check("Open folder with no token: 403, nothing opened",
      post("/api/saved/open", {}, token=False)[0] == 403 and opened == [SAVED], opened)


class Unplugged:
    """A library whose drive is gone: its index can't be read."""
    def document(self, pid):
        raise server.sqlite3.OperationalError("disk I/O error")


real_library, server.library = server.library, Unplugged
code, out = post("/api/save", {"id": ids[0]})
server.library = real_library
check("a library that can't be read: 503 with what to do, not a dropped connection",
      code == 503 and "plug the drive in" in out.get("error", ""), (code, out))

check("after a save too, the Your files sync checks no folder for writing", probes_during_sync() == 0)

# Your files is the home folder: the sync leaves out the saved folder inside it.
as_home = os.path.join(TMP, "as-home")
os.makedirs(os.path.join(as_home, "Survival LLM Saved Articles"))
for name in ("Survival LLM Saved Articles/Burns.txt", "well.txt"):
    with open(os.path.join(as_home, *name.split("/")), "w", encoding="utf-8") as f:
        f.write("Boil water for one minute before drinking it.")
with mock.patch.dict(os.environ, {"HOME": as_home, "USERPROFILE": as_home}):
    server.MY_DIR = as_home
    server.sync_my_files()
    server.MY_DIR = FILES
names = [i["name"] for i in myfiles.items(server.MY_DB)]
check("Your files is the home folder: its sync leaves out the home folder's saved articles", names == ["well.txt"], names)
server.sync_my_files()  # back to the test's own Your files



@contextlib.contextmanager
def read_only_with(files, home, locked):
    """Your files at files, the home folder at home, and the folder locked made and read-only, for the block."""
    os.makedirs(locked)
    os.chmod(locked, 0o555)
    try:
        with mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            server.MY_DIR = files
            yield
    finally:
        server.MY_DIR = FILES
        os.chmod(locked, 0o755)


# Windows doesn't refuse a write by a folder's mode, and root may write anywhere.
if os.name != "nt" and os.geteuid() != 0:
    # Your files on a drive that isn't plugged in: it isn't there, and nothing above it can be written to.
    volumes = os.path.join(TMP, "Volumes")
    elsewhere = os.path.join(TMP, "home-unplugged")
    with read_only_with(os.path.join(volumes, "USB", "Survival LLM Files"), elsewhere, volumes):
        code, out = post("/api/save", {"id": ids[0]})
        open_code, open_out = post("/api/saved/open", {})
    check("Your files on an unplugged drive: 503, saying to plug it in, and no save in the home folder instead",
          code == 503 and "plug the drive in" in out.get("error", "") and not os.path.exists(elsewhere), (code, out))
    check("Open folder then: 503, nothing opened", open_code == 503 and opened == [SAVED], (open_code, open_out, opened))

    # The saved folder beside Your files is there but read-only: the save goes to the home folder, and says so.
    ro_home = os.path.join(TMP, "ro-home")
    with read_only_with(os.path.join(TMP, "ro", "Survival LLM Files"), ro_home,
                        os.path.join(TMP, "ro", "Survival LLM Saved Articles")):
        code, out = post("/api/save", {"id": ids[0]})
    home_saved = os.path.join(ro_home, "Survival LLM Saved Articles")
    check("a read-only saved folder beside Your files: saved in the home folder, and the answer names it",
          code == 200 and out.get("folder") == home_saved and os.path.dirname(out.get("path", "")) == home_saved,
          (code, out))

    # Your files in the home folder, and the saved folder there read-only: nowhere else to go, a plain message.
    home = os.path.join(TMP, "h-ro")
    h_saved = os.path.join(home, "Survival LLM Saved Articles")
    with read_only_with(os.path.join(home, "Survival LLM Files"), home, h_saved):
        code, out = post("/api/save", {"id": ids[0]})
    check("the saved folder in the home folder is read-only: 500, naming the folder and that it can't be written to",
          code == 500 and h_saved in out.get("error", "") and "can't be written to" in out.get("error", "")
          and not os.listdir(h_saved), (code, out))

blocked = os.path.join(TMP, "blocked", "Survival LLM Files")
os.makedirs(blocked)
with open(os.path.join(TMP, "blocked", "Survival LLM Saved Articles"), "w") as f:
    f.write("a file where the folder should be")
server.MY_DIR = blocked
code, out = post("/api/save", {"id": ids[0]})
check("a folder that can't be written: a plain message, no traceback", code == 500 and out.get("error", "").startswith(
    "Couldn't save") and "Traceback" not in out["error"], (code, out))


def no_folder(path):
    raise FileExistsError(17, "File exists", path)


with mock.patch.object(server, "open_folder", no_folder):
    code, out = post("/api/saved/open", {})
check("Open folder where a file has the folder's name: 500 with a plain message, not a dropped connection",
      code == 500 and out.get("error", "").startswith("Couldn't open"), (code, out))

httpd.shutdown()
print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all save-route checks passed'}")
sys.exit(1 if FAILS else 0)
