"""Accessibility checks that are plain to see in the page files (ACCESSIBILITY.md, "Automated"). They read
app/static/index.html and app/static/app.css as text; nothing here runs the page or imports the server. Focus,
announcements and the markup that app.js builds need the page to run, so the manual check covers those.

Usage: .venv/bin/python tests/a11y_test.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "app", "static")
FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def rules(css):
    """(selector, declarations) for each plain rule in the text. Rules inside an @media block are found too,
    because the pattern takes the innermost braces."""
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def blocks(css, at_rule):
    """The text inside each block that starts with at_rule (an @media query), braces matched."""
    found = []
    for m in re.finditer(re.escape(at_rule) + r"\s*\{", css):
        depth, i = 1, m.end()
        while depth and i < len(css):
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        found.append(css[m.end():i - 1])
    return found


def tag(html, element_id):
    """The opening tag of the element with this id, or "" when there is none."""
    found = re.search(r"<[a-z]+\b[^>]*\bid=\"" + re.escape(element_id) + r"\"[^>]*>", html)
    return found.group(0) if found else ""


css = re.sub(r"/\*.*?\*/", "", read(STATIC, "app.css"), flags=re.S)
html = read(STATIC, "index.html")

# ---- nothing blinks or moves for more than 5 seconds (WCAG 2.2.2) ----
# An animation that never ends is allowed only with a reduced-motion rule that turns it off (the setup spinner).
endless = [sel for sel, body in rules(css) if re.search(r"animation[^;]*\binfinite\b", body)]
calm = [sel for block in blocks(css, "@media (prefers-reduced-motion: reduce)")
        for sel, body in rules(block) if re.search(r"animation\s*:\s*none", body)]
check("the page has a reduced-motion rule", bool(calm), "no @media (prefers-reduced-motion: reduce) rule")
for sel in endless:
    check(f"endless animation stops for reduced motion: {sel}", sel in calm, "no animation: none rule for it")
check("the typing cursor does not animate",
      not any(".cursor" in sel and "animation" in body for sel, body in rules(css)), "a .cursor rule animates")
check("no blink animation is defined", not re.search(r"@keyframes\s+blink\b", css), "@keyframes blink")

# ---- focus moves to a named place when its control goes away (WCAG 2.4.3) ----
# app.js focuses the status line when the button in it goes away ("Start it"). Without a tabindex it can't take focus.
check("the status line can take focus", 'tabindex="-1"' in tag(html, "status"), tag(html, "status") or "no #status")

# ---- focus is always visible in the reader (WCAG 2.4.7) ----
# The article title takes focus when an article opens, and the scrolling text is a Tab stop so the arrow keys can
# scroll it. Both must show the app's focus outline. Text boxes have their own focus style and are not checked here.
OUTLINE = r"outline\s*:\s*2px solid var\(--accent\)"
reader_rules = [(sel, body) for sel, body in rules(css) if ".reader" in sel or ".doc-head" in sel]
hidden = [sel for sel, body in reader_rules if re.search(r"outline\s*:\s*(none|0)\b", body)]
check("no rule removes a focus outline in the reader", not hidden, "; ".join(hidden))
for what, part in (("the article title", ".doc-head h2:focus-visible"), ("the reader's scrolling text", ".reader-body:focus-visible")):
    check(f"{what} shows the focus outline",
          any(part in [s.strip() for s in sel.split(",")] and re.search(OUTLINE, body) for sel, body in rules(css)),
          f"no {part} rule with the outline")
check("the reader's scrolling text is a Tab stop", 'tabindex="0"' in tag(html, "reader-body"), tag(html, "reader-body"))

print(f"\n{'all passed' if not FAILS else str(len(FAILS)) + ' failed'}")
sys.exit(1 if FAILS else 0)
