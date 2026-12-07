"""Checks for saved.py, which writes a library article (or one section of it) as a text file the person keeps.
No library and no Ollama: the article is a dict shaped like Library.document()'s.

Usage: .venv/bin/python tests/saved_test.py"""
import datetime
import os
import sys
import tempfile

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
check("more Windows device names: COM¹, CONIN$, and a space before the dot",
      saved.file_name("COM¹") == "Article COM¹.txt" and saved.file_name("CONIN$") == "Article CONIN$.txt"
      and saved.file_name("con .x").startswith("Article "), (saved.file_name("COM¹"), saved.file_name("con .x")))
check("a section's file name holds its heading",
      saved.file_name("Burns", "WikEM", "When to get help") == "Burns - When to get help (WikEM).txt")

# ---------- the folder ----------

files = os.path.join(TMP, "home", "Survival LLM Files")
folder = saved.folder_for(files)
check("the saved folder is beside Your files, not inside it",
      os.path.dirname(folder) == os.path.dirname(files) and not folder.startswith(files + os.sep)
      and os.path.basename(folder) == "Survival LLM Saved Articles", folder)
check("a trailing slash on the files folder changes nothing", saved.folder_for(files + os.sep) == folder)
same = os.path.join(TMP, "x", "Survival LLM Saved Articles")
check("Your files named like the saved folder: saves still go beside it, not into it",
      saved.folder_for(same) != same and os.path.dirname(saved.folder_for(same)) == os.path.dirname(same))
root = os.path.abspath(os.sep)
check("Your files at the top of a drive: the saved folder goes in the home folder",
      saved.folder_for(root) == os.path.join(os.path.expanduser("~"), "Survival LLM Saved Articles"), saved.folder_for(root))

# ---------- sections ----------

check("a section runs from the passage with its heading to the next heading", saved.section(DOC, 12) == [11, 12]
      and saved.section(DOC, 11) == [11, 12] and saved.section(DOC, 13) == [13], [saved.section(DOC, i) for i in (11, 12, 13)])
check("text before the first heading is a section of its own", saved.section(DOC, 10) == [10])
try:
    saved.section(DOC, 99)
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
part = saved.text(DOC, [11, 12], today=DAY)
check("a section's file names its article and holds only that section",
      part.startswith("Burns: first aid: What to do\n") and "A section of “Burns: first aid”" in part
      and "Cool the burn" in part and "Don't pop blisters" in part and "common at home" not in part
      and "bigger than your palm" not in part, part[:400])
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
p1, _ = saved.save(folder, DOC, [11, 12], today=DAY)
p2, _ = saved.save(folder, DOC, [13], today=DAY)
p3, _ = saved.save(folder, DOC, [10], today=DAY)
check("each section is its own file, named by its heading",
      [os.path.basename(p) for p in (p1, p2, p3)] == ["Burns first aid - What to do (MedlinePlus (NIH)).txt",
                                                       "Burns first aid - When to get help (MedlinePlus (NIH)).txt",
                                                       "Burns first aid - section (MedlinePlus (NIH)).txt"], (p1, p2, p3))

blocked = os.path.join(TMP, "blocked")
with open(blocked, "w") as f:
    f.write("a file where the folder should be")
try:
    saved.save(blocked, DOC, today=DAY)
    check("a folder that can't be made raises OSError", False)
except OSError:
    check("a folder that can't be made raises OSError", True)
check("a failed save leaves no temporary file", not [n for n in os.listdir(folder) if n.endswith(".tmp")],
      os.listdir(folder))

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all saved-file checks passed'}")
sys.exit(1 if FAILS else 0)
