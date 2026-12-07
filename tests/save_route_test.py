"""Checks for saving an article from the reader (POST /api/save and /api/saved/open in app/server.py): the file goes
beside Your files, never inside it, holds the article's header and text, and isn't written twice.
No Ollama: a tiny library is built in a temporary folder, and the server runs on a free port.

Usage: .venv/bin/python tests/save_route_test.py"""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

TMP = tempfile.mkdtemp(prefix="save-route-test-")
LIB = os.path.join(TMP, "library")
FILES = os.path.join(TMP, "home", "Survival LLM Files")
SAVED = os.path.join(TMP, "home", "Survival LLM Saved Articles")
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_FILES=FILES,
                  SURVIVAL_LLM_LIBRARY=LIB, LIBRARY_OUT=LIB, OLLAMA_HOST="127.0.0.1:9")
sys.argv = sys.argv[:1]  # build_library.py reads its options from the command line at import
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "app"))
os.makedirs(os.path.join(LIB, "text"))
os.makedirs(FILES)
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

blocked = os.path.join(TMP, "blocked", "Survival LLM Files")
os.makedirs(blocked)
with open(os.path.join(TMP, "blocked", "Survival LLM Saved Articles"), "w") as f:
    f.write("a file where the folder should be")
server.MY_DIR = blocked
code, out = post("/api/save", {"id": ids[0]})
check("a folder that can't be written: a plain message, no traceback", code == 500 and out.get("error", "").startswith(
    "Couldn't save") and "Traceback" not in out["error"], (code, out))

httpd.shutdown()
print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all save-route checks passed'}")
sys.exit(1 if FAILS else 0)
