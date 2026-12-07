"""Saved articles: a library article, or one passage of it, written as a text file the person keeps, to read without
the app or copy to a USB stick. Standard library only. app/server.py reads the article and calls save()."""
import datetime
import os
import re
import uuid

FOLDER_NAME = "Survival LLM Saved Articles"
# Names Windows keeps for devices: a file called "CON.txt" or "nul.x.txt" can't be made there.
DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$",
           *(f"{port}{n}" for port in ("com", "lpt") for n in [*"123456789", "¹", "²", "³"])}
# Windows refuses a path over 260 characters unless long paths are turned on, and many disks refuse a name over
# 255 bytes: keep the whole name well under both.
NAME_BYTES = 150


class Unreachable(OSError):
    """Your files isn't there and can't be made: its drive is unplugged, most likely."""


def home_folder():
    """The saved folder when it can't go beside Your files. It is the only one that can be inside Your files (Your
    files is the home folder), so the sync of Your files skips it (app/server.py) without looking at the disk."""
    return os.path.join(os.path.expanduser("~"), FOLDER_NAME)


def folder_for(files_dir):
    """The saved folder: beside Your files, never inside it when that can be helped. The Your files sync reads every
    subfolder, and a copy there would rank above the Official sources and show twice in search. Your files at the top
    of a drive (a USB stick, E:\\) has no "beside", and Your files as the home folder has a "beside" that can't be
    written to (/Users), so the saved folder goes in the home folder then. Your files on a drive that isn't plugged
    in raises Unreachable instead: saves would land in the home folder now and beside Your files later, in two
    places."""
    files_dir = os.path.abspath(files_dir)
    if not os.path.isdir(files_dir) and not can_make(files_dir):
        raise Unreachable(f"Couldn't save: Your files ({files_dir}) isn't there. If it's on a drive, plug the drive in, "
                          "then save again.")
    parent = os.path.dirname(files_dir)
    if parent == files_dir or os.path.ismount(files_dir) or not can_make(os.path.join(parent, FOLDER_NAME)):
        parent = os.path.expanduser("~")
    folder = os.path.join(parent, FOLDER_NAME)
    # Your files is a folder with this name: not inside it. Mac and Windows disks ignore case in names.
    return folder + " 2" if folder.lower() == files_dir.lower() else folder


def can_make(folder):
    """folder, or the nearest folder above it that is there, can be written to."""
    there = folder
    while not os.path.isdir(there) and os.path.dirname(there) != there:  # a missing drive (Z:\\) is its own parent
        there = os.path.dirname(there)
    return writable(there)


def writable(folder):
    if os.name != "nt":
        return os.access(folder, os.W_OK)
    try:  # Windows folder permissions only show when you try
        probe = os.path.join(folder, f".survival-llm-{uuid.uuid4().hex[:8]}")
        open(probe, "w").close()
        os.remove(probe)
        return True
    except OSError:
        return False


def _clean(text, limit):
    """text without characters Mac or Windows refuse in a file name, at most limit bytes in UTF-8."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text or "")
    text = re.sub(r"\s+", " ", text).strip(" .")
    text = text.encode("utf-8")[:limit].decode("utf-8", "ignore")  # cut on a whole character
    return text.strip(" .")


def file_name(title, source="", heading="", folder="", number=0):
    """A file name that works on Mac and Windows: "<title> - <heading>, passage <number> (<source>).txt" (a whole
    article has no heading and no number), with no characters either refuses, no device name, never empty, and short
    enough for any disk (and, with folder, for a Windows path). The title gives way first, then the heading and the
    source. The number keeps two passages under one heading apart."""
    budget = max(24, min(NAME_BYTES, 250 - len(folder))) - len(" (999).txt") - len("Article ")
    heading = _clean(heading, min(35, budget // 4))
    source = _clean(source, min(30, budget // 4))
    which = ", ".join(x for x in (heading, f"passage {number}" if number else "") if x)
    tail = (f" - {which}" if which else "") + (f" ({source})" if source else "")
    # Never below 0: a negative limit would cut from the end of the title and keep nearly all of it.
    name = (_clean(title, max(0, budget - len(tail.encode("utf-8")))) or "Article") + tail
    if name.split(".")[0].strip().lower() in DEVICES:
        name = "Article " + name
    return name + ".txt"


_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)")


def _headings(lines):
    """For each line, its heading level (0 for text). A "#" line inside a ``` code block is text, as md() in app.js
    shows it."""
    levels, fenced = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else _HEADING.match(line)
        levels.append(len(m.group(1)) if m else 0)
    return levels


def passage(doc, part_id):
    """The passage part_id of the article, as (heading, number, text): the heading its text is under, its place in
    the article counting from 1, and its text, nothing added. The search index cuts articles into passages that can
    hold the short end of one section and then all of the next (library/passages.py), so the heading is the one over
    the passage's longest run of text between headings; "" before the article's first heading."""
    lines, span, number = [], None, 0
    for n, p in enumerate(doc["parts"], 1):
        if p["id"] == part_id:
            span, number, body = (len(lines), len(lines) + len(p["text"].splitlines())), n, p["text"].strip()
        lines += p["text"].splitlines() + [""]
    if span is None:
        raise ValueError(f"part {part_id} is not in this article")
    levels = _headings(lines)
    best, best_size, size, run = span[0], -1, 0, None
    for i in range(span[0], span[1] + 1):  # the passage's runs of text, split at headings
        if i == span[1] or levels[i]:
            if run is not None and size > best_size:
                best, best_size = run, size
            run, size = None, 0
        elif lines[i].strip():
            run = i if run is None else run
            size += len(lines[i].strip())
    top = next((i for i in range(best, -1, -1) if levels[i]), None)
    return ("" if top is None else _HEADING.match(lines[top]).group(2)), number, body


def text(doc, passage=None, today=None):
    """The file's text: a header (title, source, web address, license, the date it was saved) and then the article,
    or only passage, a (heading, number, text) triple from passage(). doc is shaped like Library.document()'s."""
    title = doc["title"] or "Article"
    if passage:
        heading, number, body = passage
        lines = [f"{title}: {heading}" if heading else title, "",
                 f"Passage {number} of {len(doc['parts'])} from “{title}”.", ""]
    else:
        body = "\n\n".join(p["text"].strip() for p in doc["parts"])
        lines = [title, ""]
    lines.append(f"Source: {doc['source']}" + (" (Official)" if doc.get("official") else ""))
    if doc.get("url"):
        lines.append(f"Web address: {doc['url']}")
    if doc.get("license"):
        lines.append(f"License: {doc['license']}")
    day = today or datetime.date.today()
    lines += [f"Saved from Survival LLM's offline library on {day:%B} {day.day}, {day.year}. Advice changes: check the "
              "source for a newer version when you can.", "", "---", ""]
    return "\n".join(lines) + "\n" + body + "\n"


def _body(content):
    """The text after the header, which holds the date: the same article saved on another day is the same file."""
    return content.split("\n---\n", 1)[-1]


def save(folder, doc, passage=None, today=None):
    """Write the article (or a passage from passage()) into folder. Returns (path, already): already is True when a
    file with this name and this text was there, so nothing was written. Another text under the same name gets
    " (2)", " (3)"..."""
    content = text(doc, passage, today)
    want = _body(content)
    heading, number = passage[:2] if passage else ("", 0)
    base = file_name(doc["title"], doc["source"], heading, folder, number)[:-4]
    os.makedirs(folder, exist_ok=True)
    for n in range(1, 1000):
        path = os.path.join(folder, base + (f" ({n})" if n > 1 else "") + ".txt")
        try:
            with open(path, encoding="utf-8", newline="") as f:  # as written: a "\r" in the text stays a "\r"
                if _body(f.read()) == want:
                    return path, True
        except FileNotFoundError:
            break
        except (IsADirectoryError, PermissionError, UnicodeDecodeError):
            pass  # something else under that name: try the next one
    else:
        raise OSError(f"too many saved files named {base}")
    # A temporary file, then a rename: a full disk leaves no half-written article behind. A plain open, not
    # tempfile: that makes a file only this account can read, and a saved article is for handing to others.
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path, False
