"""The page's Markdown renderer (md and inline in app/static/app.js): a multiplication sign stays in the text, and
real emphasis still turns italic. It runs the page's own functions in Node, so it skips when Node is not installed.

Usage: .venv/bin/python tests/markdown_test.py"""
import json
import os
import shutil
import subprocess
import sys

APP_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static", "app.js")
FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


# Text the person would see, and the HTML md() makes from it.
CASES = [
    ("dose arithmetic", "For a 20 kg child: 20 * 15 = 300 mg, at most 5 * 300 = 1500 mg a day.",
     "<p>For a 20 kg child: 20 * 15 = 300 mg, at most 5 * 300 = 1500 mg a day.</p>"),
    ("formula from the library", "Area = 2 * 2 * 0.78540 = 3.14 cm2",
     "<p>Area = 2 * 2 * 0.78540 = 3.14 cm2</p>"),
    ("two lines of one paragraph", "Mix 1 part bleach * 9 parts water.\nFor a gallon: 16 cups * 1/10 = 1.6 cups.",
     "<p>Mix 1 part bleach * 9 parts water.<br>For a gallon: 16 cups * 1/10 = 1.6 cups.</p>"),
    ("emphasis", "Stay *inside* the car.", "<p>Stay <em>inside</em> the car.</p>"),
    ("emphasis of one letter", "Plan *B* is the river.", "<p>Plan <em>B</em> is the river.</p>"),
    ("emphasis of a phrase", "*Do not* move the person.", "<p><em>Do not</em> move the person.</p>"),
    ("bold", "**Call for help** first.", "<p><strong>Call for help</strong> first.</p>"),
    ("list item with emphasis", "- Keep *warm* and dry", "<ul><li>Keep <em>warm</em> and dry</li></ul>"),
]

node = shutil.which("node")
if not node:
    print("SKIP: Node is not installed, so the page's renderer cannot run here")
    sys.exit(0)

# Load the renderer (from esc() to the status section) and render every case in one run.
script = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const start = src.indexOf("function esc("), end = src.indexOf("// ---------- status");
if (start < 0 || end < start) throw new Error("app.js no longer has 'function esc(' before '// ---------- status'");
eval(src.slice(start, end));
const texts = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(texts.map((t) => md(t))));
"""
result = subprocess.run([node, "-e", script, APP_JS], input=json.dumps([text for _, text, _ in CASES]),
                        capture_output=True, text=True)
check("the renderer runs in Node", result.returncode == 0, result.stderr.strip()[-300:])
if result.returncode == 0:
    for (name, text, want), got in zip(CASES, json.loads(result.stdout)):
        check(name, got == want, f"{text!r} -> {got!r}")

print(f"\n{'FAILED: ' + ', '.join(FAILS) if FAILS else 'all checks passed'}")
sys.exit(1 if FAILS else 0)
