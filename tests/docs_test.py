"""The two live files under docs/ pass the checks that installed copies run on them. Installed copies read
docs/update.json and docs/library-packs.json from the project's web page; a file that fails valid_update or
valid_packs makes the update or pack check fail for every copy, and nothing tells the maintainer. No network: the
test reads the files in this repo.

Usage: .venv/bin/python tests/docs_test.py"""
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="docs-test-")
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_FILES=os.path.join(TMP, "files"),
                  SURVIVAL_LLM_LIBRARY=os.path.join(TMP, "library"), OLLAMA_HOST="127.0.0.1:9")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import server  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


UNREADABLE = object()  # not None: a file that holds JSON null must still reach the checks below and fail them


def load(name):
    """The parsed file, or UNREADABLE after a FAIL line that names it, so a broken file reads as a failed check."""
    try:
        with open(os.path.join(ROOT, "docs", name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        check(f"docs/{name} is readable JSON", False, e)
        return UNREADABLE


update = load("update.json")
packs = load("library-packs.json")
with open(os.path.join(ROOT, "packaging", "VERSION"), encoding="utf-8") as f:
    own = f.read().strip()

if update is not UNREADABLE:
    ok = server.valid_update(update)
    check("docs/update.json passes valid_update", ok, "installed copies would reject it; compare it with "
          "valid_update in app/server.py, or write it again with packaging/make_update.py")
    if ok:
        # valid_update also takes http://127.0.0.1 so a self-update can be tried on one computer; the published
        # file must not send every copy to its own computer.
        for key in ("mac", "windows"):
            if update.get(key):
                check(f"docs/update.json {key} url is https", update[key]["url"].startswith("https://"),
                      update[key]["url"])
        # "Not above", not "equal": packaging/VERSION moves to the next version one commit before the update
        # is published.
        check("docs/update.json is not ahead of packaging/VERSION",
              server.version_tuple(update["version"]) <= server.version_tuple(own), (update["version"], own))
if packs is not UNREADABLE:
    check("docs/library-packs.json passes valid_packs", isinstance(packs, dict) and server.valid_packs(packs.get("packs")),
          "installed copies would reject it; compare it with valid_packs in app/server.py")

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all passed'}")
sys.exit(1 if FAILS else 0)
