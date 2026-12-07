"""Saved articles: a library article, or one section of it, written as a text file the person keeps, to read without
the app or copy to a USB stick. Standard library only. app/server.py reads the article and calls save()."""
import datetime
import os
import re
import tempfile

FOLDER_NAME = "Survival LLM Saved Articles"
# Names Windows keeps for devices: a file called "CON.txt" or "nul.x.txt" can't be made there.
DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$",
           *(f"{port}{n}" for port in ("com", "lpt") for n in [*"123456789", "¹", "²", "³"])}
# Windows refuses a path over 260 characters unless long paths are turned on, and many disks refuse a name over
# 255 bytes: keep the whole name well under both.
NAME_BYTES = 150


def folder_for(files_dir):
    """The saved folder: beside Your files, never inside it. The Your files sync reads every subfolder, and a copy
    there would rank above the Official sources and show twice in search. Your files at the top of a drive (a USB
    stick, E:\\) has no "beside" that can be written to, so the saved folder goes in the home folder then."""
    files_dir = os.path.abspath(files_dir)
    parent = os.path.dirname(files_dir)
    if parent == files_dir or os.path.ismount(files_dir):
        parent = os.path.expanduser("~")
    folder = os.path.join(parent, FOLDER_NAME)
    return folder + " 2" if folder == files_dir else folder  # Your files is a folder with this name: not inside it


def _clean(text, limit):
    """text without characters Mac or Windows refuse in a file name, at most limit bytes in UTF-8."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text or "")
    text = re.sub(r"\s+", " ", text).strip(" .")
    text = text.encode("utf-8")[:limit].decode("utf-8", "ignore")  # cut on a whole character
    return text.strip(" .")


def file_name(title, source="", heading="", folder=""):
    """A file name that works on Mac and Windows: "<title> - <heading> (<source>).txt", with no characters either
    refuses, no device name, never empty, and short enough for any disk (and, with folder, for a Windows path).
    The title gives way first, then the heading and the source."""
    budget = max(24, min(NAME_BYTES, 250 - len(folder))) - len(" (999).txt") - len("Article ")
    heading = _clean(heading, min(35, budget // 4))
    source = _clean(source, min(30, budget // 4))
    tail = (f" - {heading}" if heading else "") + (f" ({source})" if source else "")
    name = (_clean(title, budget - len(tail.encode("utf-8"))) or "Article") + tail
    if name.split(".")[0].strip().lower() in DEVICES:
        name = "Article " + name
    return name + ".txt"


def _heading(text):
    """The heading a passage starts with ("" if it starts with text)."""
    first = text.lstrip().split("\n", 1)[0]
    return first.lstrip("#").strip() if first.startswith("#") else ""


def section(doc, part_id):
    """The ids of the section holding part_id: back to the passage that starts with a heading, then on until the next
    one. Passages break at headings (library/passages.py), so a section is whole passages; a passage alone can stop
    in the middle of a list of steps."""
    ids = [p["id"] for p in doc["parts"]]
    if part_id not in ids:
        raise ValueError(f"part {part_id} is not in this article")
    i = ids.index(part_id)
    start = next((j for j in range(i, -1, -1) if _heading(doc["parts"][j]["text"])), 0)
    end = next((j for j in range(i + 1, len(ids)) if _heading(doc["parts"][j]["text"])), len(ids))
    return ids[start:end]


def text(doc, part_ids=None, today=None):
    """The file's text: a header (title, source, web address, license, the date it was saved) and then the article,
    or only the parts in part_ids (a section). doc is shaped like Library.document()'s."""
    parts = doc["parts"]
    title = doc["title"] or "Article"
    if part_ids:
        parts = [p for p in parts if p["id"] in part_ids]
        if not parts:
            raise ValueError("those parts are not in this article")
        heading = _heading(parts[0]["text"])
        lines = [f"{title}: {heading}" if heading else f"{title} (a section)", "", f"A section of “{title}”.", ""]
    else:
        lines = [title, ""]
    lines.append(f"Source: {doc['source']}" + (" (Official)" if doc.get("official") else ""))
    if doc.get("url"):
        lines.append(f"Web address: {doc['url']}")
    if doc.get("license"):
        lines.append(f"License: {doc['license']}")
    day = today or datetime.date.today()
    lines += [f"Saved from Survival LLM's offline library on {day:%B} {day.day}, {day.year}. Advice changes: check the "
              "source for a newer version when you can.", "", "---", ""]
    return "\n".join(lines) + "\n" + "\n\n".join(p["text"].strip() for p in parts) + "\n"


def _body(content):
    """The text after the header, which holds the date: the same article saved on another day is the same file."""
    return content.split("\n---\n", 1)[-1]


def save(folder, doc, part_ids=None, today=None):
    """Write the article (or the section in part_ids) into folder. Returns (path, already): already is True when a
    file with this name and this text was there, so nothing was written. Another text under the same name gets
    " (2)", " (3)"..."""
    content = text(doc, part_ids, today)
    heading = (_heading(next(p["text"] for p in doc["parts"] if p["id"] in part_ids)) or "section") if part_ids else ""
    base = file_name(doc["title"], doc.get("source", ""), heading, folder)[:-4]
    os.makedirs(folder, exist_ok=True)
    for n in range(1, 1000):
        path = os.path.join(folder, base + (f" ({n})" if n > 1 else "") + ".txt")
        try:
            with open(path, encoding="utf-8") as f:
                if _body(f.read()) == _body(content):
                    return path, True
        except FileNotFoundError:
            break
        except (IsADirectoryError, PermissionError, UnicodeDecodeError):
            pass  # something else under that name: try the next one
    else:
        raise OSError(f"too many saved files named {base}")
    # A temporary file, then a rename: a full disk leaves no half-written article behind.
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path, False
