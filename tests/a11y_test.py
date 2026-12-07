"""Accessibility checks that are plain to see in the page files (ACCESSIBILITY.md, "Automated"). They read
app/static/index.html and app/static/app.css as text, and run the server's window code with a stand-in pywebview.
Focus, announcements and the markup that app.js builds need the page to run, so the manual check covers those.

Usage: .venv/bin/python tests/a11y_test.py"""
import os
import re
import sys
import tempfile
import types

TMP = tempfile.mkdtemp(prefix="a11y-test-")
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_FILES=os.path.join(TMP, "files"),
                  SURVIVAL_LLM_LIBRARY=os.path.join(TMP, "library"), OLLAMA_HOST="127.0.0.1:9")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import server  # noqa: E402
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

# ---- focus moves to a named place when its control goes away (WCAG 2.4.3) ----
# app.js focuses the status line when the button in it goes away ("Start it"). Without a tabindex it can't take focus.
check("the status line can take focus", 'tabindex="-1"' in tag(html, "status"), tag(html, "status") or "no #status")

# ---- focus is always visible in the reader (WCAG 2.4.7) ----
# The article title takes focus when an article opens, and the scrolling text is a Tab stop so the arrow keys can
# scroll it. Both must show the app's focus outline.
# Both have a tabindex, so the [tabindex] rule below gives them the outline.
OUTLINE = r"outline\s*:\s*2px solid var\(--focus\)"
check("the article title can take focus", '<h2 id="doc-title" tabindex="-1">' in read(STATIC, "app.js"),
      'app.js builds the title without tabindex="-1"')
# Every kind of control takes the app's outline. One left out gets the system's own focus ring, in a color the app
# does not choose; and a rule that removes an outline leaves that control with no visible focus.
focus_rule = [sel for sel, body in rules(css) if re.search(OUTLINE, body)]
covered = {s.strip() for sel in focus_rule for s in sel.split(",")}
for kind in ("a", "button", "select", "summary", "input", "textarea", "[tabindex]"):
    check(f"{kind} shows the app's focus outline", f"{kind}:focus-visible" in covered, f"no {kind}:focus-visible rule with the outline")
removed = [sel for sel, body in rules(css) if re.search(r"outline\s*:\s*(none|0)\b", body)]
check("no rule removes a focus outline", not removed, "; ".join(removed))
check("the focus outline's color is one variable", bool(re.search(r"--focus\s*:", css)), "no --focus variable")
check("the reader's scrolling text is a Tab stop", 'tabindex="0"' in tag(html, "reader-body"), tag(html, "reader-body"))
check("that Tab stop has a role and a name for a screen reader",
      "role=" in tag(html, "reader-body") and "aria-label=" in tag(html, "reader-body"), tag(html, "reader-body"))

# ---- Tab reaches links in the Mac app window (WCAG 2.1.1) ----
# The Mac's web view skips links on Tab unless a preference is on, and the window code turns it on.
asked = []


class Preferences:
    def setValue_forKey_(self, value, key):
        asked.append((key, value))


class Part:  # stands in for the web view and its configuration
    def configuration(self):
        return self

    def preferences(self):
        return Preferences()


class Window:
    uid = "main"

    def __init__(self, instances):
        self.gui = type("Gui", (), {"BrowserView": type("BrowserView", (), {"instances": instances})})


server.tab_reaches_links(Window({"main": type("Instance", (), {"webview": Part()})}))
check("it turns on the web view's Tab-to-links preference", asked == [("tabFocusesLinks", True)], repr(asked))
try:
    server.tab_reaches_links(Window({}))  # no web view for this window, as on another pywebview version
    server.tab_reaches_links(object())
    check("it never raises, so the window still opens", True)
except Exception as exc:
    check("it never raises, so the window still opens", False, repr(exc))


class Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


server.ensure_webview2 = lambda: True  # a Windows run of this test must not touch the real registry


def open_on(platform, with_events=True):
    """Run open_window with a stand-in pywebview as if on platform. Returns (opened, the before_show handlers)."""
    window = types.SimpleNamespace(destroy=lambda: None)
    if with_events:
        window.events = types.SimpleNamespace(before_show=Event())
    sys.modules["webview"] = types.SimpleNamespace(settings={}, create_window=lambda *a, **k: window,
                                                    start=lambda *a, **k: None)
    real, sys.platform = sys.platform, platform
    try:
        opened = server.open_window("http://127.0.0.1:9/")
    finally:
        sys.platform = real
    return opened, window.events.before_show.handlers if with_events else None


opened, handlers = open_on("darwin")
check("the Mac window turns it on before it shows", opened and handlers == [server.tab_reaches_links], repr(handlers))
opened, handlers = open_on("linux")
check("other systems leave the window as it was", opened and handlers == [], repr(handlers))
opened, _ = open_on("darwin", with_events=False)
check("a pywebview without that event still gets its window", opened is True, repr(opened))

print(f"\n{'all passed' if not FAILS else str(len(FAILS)) + ' failed'}")
sys.exit(1 if FAILS else 0)
