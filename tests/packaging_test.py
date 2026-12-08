"""Every module of this repo that the shipped app imports is named in copy_app in packaging/build.sh. bin/dev links
the whole repo, so a new module works there; the released app is built from copy_app alone, and without the module it
stops at start with an import error. The check reads the code with ast and runs none of it.

Usage: .venv/bin/python tests/packaging_test.py"""
import ast
import os
import posixpath
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)
    return ok


def repo_file(path):
    """The module's path in the forward-slash form copy_app uses, when the repo has that file (on Windows too)."""
    for p in (path + ".py", path + "/__init__.py"):
        if os.path.isfile(os.path.join(ROOT, *p.split("/"))):
            return p
    return None


def imported_files(f):
    """The repo files that f imports. A module resolves against the repo root (server.py puts it on sys.path) and
    against f's own folder, since Python puts a script's folder on the path too."""
    with open(os.path.join(ROOT, *f.split("/")), encoding="utf-8") as src:
        tree = ast.parse(src.read(), f)
    here = posixpath.dirname(f)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names, bases = [a.name for a in node.names], ["", here]
        elif isinstance(node, ast.ImportFrom) and node.level:
            # "from . import x" or "from ..m import x": the base is f's folder, one level up for each dot past the first
            base = here
            for _ in range(node.level - 1):
                base = posixpath.dirname(base)
            mod = [node.module] if node.module else []
            names = mod + [".".join(mod + [a.name]) for a in node.names]
            names, bases = names or [""], [base]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            bases = ["", here]
        else:
            continue
        for name in names:
            for base in bases:
                path = repo_file(posixpath.join(base, name.replace(".", "/")) if name else base)
                if path:
                    found.add(path)
    return found


with open(os.path.join(ROOT, "packaging", "build.sh"), encoding="utf-8") as f:
    build = f.read()
start = build.find("copy_app() {")
body = build[start:build.find("\n}", start)] if start >= 0 else ""
# Each cp line names its sources and ends with the destination folder; the module must land in its own folder there,
# or "from library import x" fails in the shipped app just as a missing file would.
shipped = {}
for line in body.splitlines():
    dest = re.search(r'"\$1/([\w/]*)"\s*$', line)
    for src in re.findall(r"\$REPO/([\w/]+\.py)", line):
        shipped[src] = dest.group(1).strip("/") if dest else None
# If build.sh changes shape and the parse finds nothing, every check below would pass on an empty list.
check("copy_app is found in packaging/build.sh and names app/server.py", "app/server.py" in shipped,
      f"found {sorted(shipped)}; update the parse in this test to match build.sh")

seen, todo = set(), ["app/server.py"]
while todo:
    f = todo.pop()
    if f not in seen:
        seen.add(f)
        todo += imported_files(f) - seen
for f in sorted(seen):
    if check(f"copy_app ships {f}", f in shipped, f"the app imports it; add \"$REPO/{f}\" to copy_app in packaging/build.sh"):
        folder = posixpath.dirname(f)
        check(f"copy_app puts {f} in {folder or 'the top folder'}", shipped[f] == folder,
              f"copy_app copies it to \"$1/{shipped[f] or ''}\"; the app imports it from \"$1/{folder}\"")

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all passed'}")
sys.exit(1 if FAILS else 0)
