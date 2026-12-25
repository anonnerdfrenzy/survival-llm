"""Checks for saved.py, which writes a library article (or one passage of it) as a text file the person keeps.
No library and no Ollama: the article is a dict shaped like Library.document()'s.

Usage: .venv/bin/python tests/saved_test.py"""
import datetime
import os
import sys
import tempfile
import threading
import time
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import saved  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


TMP = tempfile.mkdtemp(prefix="saved-test-")
DAY = datetime.date(2026, 12, 5)
DOC = {"doc_id": 7, "title": "Burns: first aid", "source": "MedlinePlus (NIH)", "url": "https://medlineplus.gov/burns.html",
       "official": True, "license": "Public domain (U.S. government work)", "focus": 11,
       "parts": [{"id": 10, "text": "Burns are common at home."},
                 {"id": 11, "text": "# What to do\n\n1. Cool the burn under running water."},
                 {"id": 12, "text": "2. Cover it loosely with a clean cloth.\n3. Don't pop blisters."},
                 {"id": 13, "text": "## When to get help\n\nGet help for a burn bigger than your palm."}]}

# ---------- file names ----------

names = {
    ('Cuts: "deep" <or> shallow? / a|b \\ c*', ""): "Cuts deep or shallow a b c.txt",
    ("  spaces   inside \t and\nlines  ", ""): "spaces inside and lines.txt",
    ("CON", ""): "Article CON.txt",
    ("nul.x", ""): "Article nul.x.txt",
    ("", ""): "Article.txt",
    ("...", ""): "Article.txt",
    ("Title ending in dots...", ""): "Title ending in dots.txt",
    ("Burns", "WikEM emergency medicine"): "Burns (WikEM emergency medicine).txt",
    ("Burns", "MedlinePlus (NIH)"): "Burns (MedlinePlus (NIH)).txt",
}
for (title, source), want in names.items():
    got = saved.file_name(title, source)
    check(f"file name for {title!r} from {source!r}", got == want, got)
long = saved.file_name("word " * 60, "source " * 20, "heading " * 20)
check("a long title, heading and source still make a short name", len(long) <= 160 and long.endswith(").txt"), long)
emoji = saved.file_name("🔥" * 200, "Source 🔥" * 10, "Heading 🔥" * 10)
check("the name is short in bytes, not only in characters (some disks count bytes)",
      len(emoji.encode("utf-8")) <= 160 and "\ufffd" not in emoji, (len(emoji.encode("utf-8")), emoji[:40]))
deep = "C:\\" + "\\".join(["a long folder name"] * 10)
check("a deep folder leaves room for the name under Windows' 260-character limit",
      len(deep) + 1 + len(saved.file_name("word " * 60, "MedlinePlus (NIH)", "When to get help", deep)) + 4 <= 260,
      saved.file_name("word " * 60, "MedlinePlus (NIH)", "When to get help", deep))
deeper = "C:\\" + "a" * 205
tight = saved.file_name("word " * 60, "MedlinePlus (NIH)", "When to get help", deeper, number=12)
check("a deeper folder with a passage's heading and number: the title gives way, the name stays short",
      len(deeper) + 1 + len(tight) + 4 <= 260 and "passage 12" in tight, tight)
check("more Windows device names: COM¹, CONIN$, and a space before the dot",
      saved.file_name("COM¹") == "Article COM¹.txt" and saved.file_name("CONIN$") == "Article CONIN$.txt"
      and saved.file_name("con .x").startswith("Article "), (saved.file_name("COM¹"), saved.file_name("con .x")))
check("a passage's file name holds its heading and its number",
      saved.file_name("Burns", "WikEM", "When to get help", number=4) == "Burns - When to get help, passage 4 (WikEM).txt"
      and saved.file_name("Burns", "WikEM", number=1) == "Burns - passage 1 (WikEM).txt")

# ---------- the folder ----------

files = os.path.join(TMP, "home", "Survival LLM Files")
folder = saved.folder_for(files)
check("the saved folder is beside Your files, not inside it",
      os.path.dirname(folder) == os.path.dirname(files) and not folder.startswith(files + os.sep)
      and os.path.basename(folder) == "Survival LLM Saved Articles", folder)
if not folder.startswith(TMP):  # the saves below would land in the real home folder
    sys.exit("FAILED: the saved folder is outside the test folder: " + folder)
check("a trailing slash on the files folder changes nothing", saved.folder_for(files + os.sep) == folder)
same = os.path.join(TMP, "x", "Survival LLM Saved Articles")
check("Your files named like the saved folder: saves still go beside it, not into it",
      saved.folder_for(same) != same and os.path.dirname(saved.folder_for(same)) == os.path.dirname(same))
check("the same in other letter case (Mac and Windows disks ignore case): still not into it",
      saved.folder_for(same.lower()).lower() != same.lower())
root = os.path.abspath(os.sep)
check("Your files at the top of a drive: the saved folder goes in the home folder",
      saved.folder_for(root) == os.path.join(os.path.expanduser("~"), "Survival LLM Saved Articles"), saved.folder_for(root))
# Windows doesn't refuse a write by a folder's mode, and root may write anywhere.
MODES_REFUSE = os.name != "nt" and os.geteuid() != 0
if MODES_REFUSE:
    locked = os.path.join(TMP, "locked")
    os.makedirs(os.path.join(locked, "me"))
    os.chmod(locked, 0o555)
    try:
        got = saved.folder_for(os.path.join(locked, "me"))
    finally:
        os.chmod(locked, 0o755)
    check("no folder can be made beside Your files (Your files is the home folder): the saved folder goes in the home folder",
          got == os.path.join(os.path.expanduser("~"), "Survival LLM Saved Articles"), got)
    # The saved folder is already there, but read-only: the same as one that can't be made.
    ro_files = os.path.join(TMP, "ro", "Survival LLM Files")
    ro_saved = os.path.join(TMP, "ro", "Survival LLM Saved Articles")
    ro_home = os.path.join(TMP, "ro-home")
    os.makedirs(ro_files)
    os.makedirs(ro_saved)
    os.chmod(ro_saved, 0o555)
    try:
        with mock.patch.dict(os.environ, {"HOME": ro_home, "USERPROFILE": ro_home}):
            got = saved.folder_for(ro_files)
    finally:
        os.chmod(ro_saved, 0o755)
    check("the saved folder beside Your files is there but read-only: the saved folder goes in the home folder",
          got == os.path.join(ro_home, "Survival LLM Saved Articles"), got)
    # Your files on a drive that isn't plugged in: it isn't there, and nothing above it can be written to.
    volumes = os.path.join(TMP, "Volumes")
    os.makedirs(volumes)
    os.chmod(volumes, 0o555)
    try:
        saved.folder_for(os.path.join(volumes, "USB", "Survival LLM Files"))
        got = "no error"
    except saved.Unreachable as exc:
        got = str(exc)
    finally:
        os.chmod(volumes, 0o755)
    check("Your files on a drive that isn't plugged in: Unreachable, which says to plug the drive in",
          "plug the drive in" in got, got)
fresh = os.path.join(TMP, "fresh-home", "Survival LLM Files")
check("Your files not made yet (a new install), with a folder above it to make it in: no error",
      saved.folder_for(fresh) == os.path.join(TMP, "fresh-home", "Survival LLM Saved Articles"), saved.folder_for(fresh))

# The saved folder inside Your files (Your files is the home folder): the sync of Your files leaves it out.
from library import myfiles
mine = os.path.join(TMP, "inside")
inside = os.path.join(mine, "Survival LLM Saved Articles")
os.makedirs(inside)
os.makedirs(os.path.join(mine, "notes"))
for path in (os.path.join(inside, "Burns.txt"), os.path.join(mine, "notes", "well.txt")):
    with open(path, "w", encoding="utf-8") as f:
        f.write("text")
if MODES_REFUSE:  # and Windows takes the home folder from USERPROFILE
    os.chmod(TMP, 0o555)
    try:
        with mock.patch.dict(os.environ, {"HOME": mine}):
            got = saved.folder_for(mine)
    finally:
        os.chmod(TMP, 0o755)
    check("Your files is the home folder and nothing beside it can be written to: the saved folder is inside it",
          got == inside, got)
found = sorted(myfiles._on_disk(mine, saved.FOLDER_NAME))
check("the sync of Your files skips the saved folder inside it, and nothing else", found == ["notes/well.txt"], found)
if os.name != "nt":  # making a link needs extra rights on Windows
    link = os.path.join(TMP, "link-to-inside")
    os.symlink(mine, link)
    found = sorted(myfiles._on_disk(link, saved.FOLDER_NAME))
    check("Your files and the home folder named two ways (one through a link): the saved folder is still skipped",
          found == ["notes/well.txt"], found)

# ---------- passages ----------

check("a passage is its own text, with the heading it is under and its place in the article",
      saved.passage(DOC, 11) == ("What to do", 2, "# What to do\n\n1. Cool the burn under running water."), saved.passage(DOC, 11))
check("a passage that starts mid-list is saved as it is, under the heading from the passage before",
      saved.passage(DOC, 12) == ("What to do", 3, "2. Cover it loosely with a clean cloth.\n3. Don't pop blisters."),
      saved.passage(DOC, 12))
check("a subsection's passage takes the subsection's heading",
      saved.passage(DOC, 13) == ("When to get help", 4, "## When to get help\n\nGet help for a burn bigger than your palm."),
      saved.passage(DOC, 13))
check("text before the first heading has no heading", saved.passage(DOC, 10) == ("", 1, "Burns are common at home."))
GLUED = {**DOC, "parts": [{"id": 1, "text": "A short opening.\n\n# Steps"}, {"id": 2, "text": "1. Do this.\n2. Then that."},
                          {"id": 3, "text": "More steps for the person.\n\n# Next part\n\nOther."}]}
check("a heading glued to the end of the passage before is still the heading (library/passages.py does that)",
      saved.passage(GLUED, 2) == ("Steps", 2, "1. Do this.\n2. Then that."), saved.passage(GLUED, 2))
check("a passage whose longest text is before a heading is under the heading above it",
      saved.passage(GLUED, 3)[0] == "Steps", saved.passage(GLUED, 3))
TAIL = {**DOC, "parts": [{"id": 1, "text": "## A\n\nFirst part of A."},
                        {"id": 2, "text": "Short tail of A.\n\n## B\n\n" + "Purify water by boiling it. " * 20}]}
check("a passage with a short tail of one section and all of the next: the next one's heading, the whole passage's text",
      saved.passage(TAIL, 2)[0] == "B" and saved.passage(TAIL, 2)[2].startswith("Short tail of A."), saved.passage(TAIL, 2)[0])
CODE = {**DOC, "parts": [{"id": 1, "text": "## Setup\n\nRun:\n\n```\n# install\nmake\n```\n\nThen boil water."}]}
check("a # line inside a code block is not a heading", saved.passage(CODE, 1)[0] == "Setup", saved.passage(CODE, 1))
MARKED = {**DOC, "parts": [{"id": 1, "text": "## **Boiling** `water` with [a pot](https://example.org/pot)\n\nBoil it."}]}
check("a heading's bold, code marks and link addresses are left out, as the reader shows it",
      saved.passage(MARKED, 1)[0] == "Boiling water with a pot", saved.passage(MARKED, 1))
try:
    saved.passage(DOC, 99)
    check("a part id that isn't in the article raises ValueError", False)
except ValueError:
    check("a part id that isn't in the article raises ValueError", True)

# ---------- the text ----------

whole = saved.text(DOC, today=DAY)
head = whole.split("\n---\n", 1)[0]
check("the header has title, source with Official, web address, license and the date in words",
      head.startswith("Burns: first aid\n") and "MedlinePlus (NIH) (Official)" in head
      and "https://medlineplus.gov/burns.html" in head and "Public domain (U.S. government work)" in head
      and "December 5, 2026" in head, head)
check("the whole article follows the header", "common at home" in whole and "bigger than your palm" in whole)
part = saved.text(DOC, saved.passage(DOC, 12), today=DAY)
check("a passage's file names its article, heading and place, and holds only that passage",
      part.startswith("Burns: first aid: What to do\n") and "Passage 3 of 4 from “Burns: first aid”." in part
      and "Don't pop blisters" in part and "Cool the burn" not in part and "common at home" not in part, part[:400])
bare = saved.text({**DOC, "url": "", "license": "", "official": False}, today=DAY)
check("no web address or license: those lines are left out, not printed empty",
      "Web address" not in bare and "License" not in bare and "(Official)" not in bare, bare[:300])

# ---------- writing ----------

path, already = saved.save(folder, DOC, today=DAY)
check("save writes the file in the folder", os.path.isfile(path) and os.path.dirname(path) == folder and not already
      and os.path.basename(path) == "Burns first aid (MedlinePlus (NIH)).txt", path)
with open(path, encoding="utf-8") as f:
    check("the file holds the text", f.read() == saved.text(DOC, today=DAY))
again, already = saved.save(folder, DOC, today=DAY)
check("saving the same article again writes no second file", again == path and already
      and len(os.listdir(folder)) == 1, os.listdir(folder))
later, already = saved.save(folder, DOC, today=DAY + datetime.timedelta(days=3))
check("the same article on another day is still the same file", later == path and already, later)
other = {**DOC, "parts": [{"id": 10, "text": "Other text under the same title."}], "focus": 10}
second, already = saved.save(folder, other, today=DAY)
check("other text under the same title and source gets (2)",
      os.path.basename(second) == "Burns first aid (MedlinePlus (NIH)) (2).txt" and not already, second)
p1, _ = saved.save(folder, DOC, saved.passage(DOC, 11), today=DAY)
p2, _ = saved.save(folder, DOC, saved.passage(DOC, 12), today=DAY)
p3, _ = saved.save(folder, DOC, saved.passage(DOC, 10), today=DAY)
check("each passage is its own file, named by its heading and number, two under one heading included",
      [os.path.basename(p) for p in (p1, p2, p3)] == ["Burns first aid - What to do, passage 2 (MedlinePlus (NIH)).txt",
                                                       "Burns first aid - What to do, passage 3 (MedlinePlus (NIH)).txt",
                                                       "Burns first aid - passage 1 (MedlinePlus (NIH)).txt"], (p1, p2, p3))
p2again, already = saved.save(folder, DOC, saved.passage(DOC, 12), today=DAY)
check("the same passage again writes no second file", p2again == p2 and already)
RETURNS = {**DOC, "title": "Line ends", "parts": [{"id": 1, "text": "Line one.\r\nLine two.\rLine three."}]}
r1, _ = saved.save(folder, RETURNS, today=DAY)
r2, already = saved.save(folder, RETURNS, today=DAY)
check("text with carriage returns saved again is the same file", r2 == r1 and already, r2)
if os.name == "posix":
    mask = os.umask(0)
    os.umask(mask)
    check("another account may read a saved file, as far as the person's settings allow",
          os.stat(path).st_mode & 0o777 == 0o666 & ~mask, oct(os.stat(path).st_mode))

SAME_A = {**DOC, "title": "Same name", "parts": [{"id": 1, "text": "First text."}]}
SAME_B = {**DOC, "title": "Same name", "parts": [{"id": 1, "text": "Second text."}]}
real_write = saved._write_file


def slow_write(path, content):
    time.sleep(0.2)  # both saves look for a free name before either writes
    real_write(path, content)


both = {}
with mock.patch.object(saved, "_write_file", slow_write):
    runs = [threading.Thread(target=lambda d=d, k=k: both.__setitem__(k, saved.save(folder, d, today=DAY)[0]))
            for k, d in (("a", SAME_A), ("b", SAME_B))]
    for t in runs:
        t.start()
    for t in runs:
        t.join()
check("two saves at once under one name: two files, neither writes over the other", both.get("a") != both.get("b")
      and all(os.path.isfile(p) for p in both.values()), both)

blocked = os.path.join(TMP, "blocked")
with open(blocked, "w") as f:
    f.write("a file where the folder should be")
try:
    saved.save(blocked, DOC, today=DAY)
    check("a folder that can't be made raises OSError", False)
except OSError:
    check("a folder that can't be made raises OSError", True)
check("a failed save leaves no temporary file", not [n for n in os.listdir(folder) if n.endswith((".tmp", ".part"))],
      os.listdir(folder))

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all saved-file checks passed'}")
sys.exit(1 if FAILS else 0)
