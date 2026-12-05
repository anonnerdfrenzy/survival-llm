# Accessibility

A person who uses a keyboard, a screen reader, zoom or reduced motion must be able to do everything in Survival LLM that anyone else can do. This file sets the standard, the rules a change must meet, and the checks before each release.

## Scope

| Page | Files |
|---|---|
| The app (primary) | `app/static/index.html`, `app/static/app.css`, `app/static/app.js`, and the window options in `app/server.py` |
| The project web page | `docs/index.html`. `docs/` is live, so a fix goes out with a release publish |

Not covered: the words of library articles and AI answers (the app controls their layout, not their text), and the system's own windows (the folder picker, the WebView2 installer).

## The standard: WCAG 2.2, Level AA

- The whole app is a web page inside a web view, so the W3C's Web Content Accessibility Guidelines (WCAG) apply to it directly.
- 2.2 is the current version.
- AA is the level most laws and policies ask for. W3C does not recommend AAA for a whole site, because some content cannot meet every AAA rule.
- WCAG alone does not prove that a screen reader can follow a streaming chat. Only a screen reader pass can check that, so the release checklist has one.

The app must work in each of these:

| System | Web view | Screen reader |
|---|---|---|
| Mac | WKWebView (Safari's engine) | VoiceOver |
| Windows | WebView2 (Chromium) | NVDA, and a quick check with Narrator |

A pass in one web view does not prove the other. A pass in a web browser (`app/server.py --browser`) does not prove the app window, because the window has its own zoom and key handling.

## Priorities

WCAG sorts its rules into four areas. They are W3C's four principles, given here in plain words:

| Area | WCAG name | The question |
|---|---|---|
| Visible | Perceivable | Can the person see and read everything, at any zoom and in any theme? |
| Keyboard | Operable | Can the person do everything with the keyboard alone? |
| Understandable | Understandable | Does each control say what it does, and each error say what to do? |
| Screen reader | Robust | Does a screen reader name each control and announce each change? |

The areas have no rank. WCAG's levels set the order of work:

1. **Level A.** The minimum. Without it, some people cannot use the app at all.
2. **Level AA.** The target. Without it, some people can use the app only with difficulty.
3. **Beyond AA.** Features a current app is expected to have. Not required, but planned.

## Rules

A new change must meet every Level A and AA rule. "Level" is the WCAG level, and the number is the WCAG success criterion.

### Visible

| Rule | Level | WCAG |
|---|---|---|
| Every image that carries meaning has alt text | A | 1.1.1 |
| Structure is in the markup, not only in the look: headings, lists, and who wrote each chat message | A | 1.3.1 |
| Color is never the only sign of a state (an error, a limit, a choice) | A | 1.4.1 |
| Nothing blinks or moves for more than 5 seconds unless the person can stop it | A | 2.2.2 |
| Text is 4.5:1 or more against its background (3:1 for large text), in both themes | AA | 1.4.3 |
| The person can zoom the app window to 200% with the keyboard, and no text is cut off | AA | 1.4.4 |
| At 320 CSS px wide (400% zoom) nothing needs a sideways scroll | AA | 1.4.10 |
| Edges of fields, focus outlines and icons are 3:1 or more against what is around them | AA | 1.4.11 |

### Keyboard

| Rule | Level | WCAG |
|---|---|---|
| Every action works with the keyboard, and focus never gets stuck | A | 2.1.1, 2.1.2 |
| Nothing times out on the person. A "click again to confirm" stays until the person answers or leaves it | A | 2.2.1 |
| Focus stays where the person put it. A redraw must not move it. When a control goes away, focus moves to a named place (the question box, the note that replaced it) | A | 2.4.3 |
| Focus is always visible | AA | 2.4.7 |
| Focus is never hidden under other content. While a panel covers the page, Tab stays in the panel | AA | 2.4.11 |
| Click targets are 24 by 24 CSS px or more, or spaced as far apart | AA | 2.5.8 |

### Understandable

| Rule | Level | WCAG |
|---|---|---|
| The page language is set | A | 3.1.1 |
| Every field has a visible label | A | 3.3.2 |
| An error says what went wrong in words | A | 3.3.1 |
| An error says what the person can do next | AA | 3.3.3 |

### Screen reader

| Rule | Level | WCAG |
|---|---|---|
| Every control has a name and a role. Icon buttons have an `aria-label` | A | 4.1.2 |
| A control's spoken name contains its visible label, and changes when the label changes | A | 2.5.3 |
| Status changes are announced without moving focus: answer ready, a stop or failure, download done or stopped, a confirmation question, a search result count. Announce each change once, not each token or percent | AA | 4.1.3 |

### Beyond AA

| Feature |
|---|
| A screen reader reads the finished answer, or one key moves to it |
| Esc stops a streaming answer, and closes any panel or window |
| Reduced motion turns off every animation and smooth scroll |
| Windows contrast themes (`forced-colors`) keep choices and focus visible |
| No fact lives only in a hover tooltip |
| Repeated buttons name their target ("Remove manual.pdf", not "Remove") |
| Links that leave the app say so ("opens in your browser") |

## Checks

### Automated: `tests/a11y_test.py`

A plain script in the style of the other tests (standard library only, `check(name, ok, detail)`). `tests/run_all.py` runs it with the rest. It reads files and starts nothing.

It checks:
- `<html>` has `lang`. No duplicate `id`. No positive `tabindex`.
- Every button has text or an `aria-label`. Every field has a label.
- Every `<dialog>` has an `aria-labelledby` that points at a real id.
- Each text and background pair of CSS variables is 4.5:1 or more, in the light and the dark theme.
- Every animation has a `prefers-reduced-motion` rule that turns it off.
- The window is created with `zoomable=True`.

Most of the page is built in `app.js`, and this test does not run it. It cannot see focus or announcements. The manual checklist covers those.

### Manual: before each release

Run it in the app window, not a web browser. On the Mac, use `bin/dev --release`, and `bin/dev --new-user` for the setup screens. Run it on Mac and on Windows.

| Pass | Steps | Pass when |
|---|---|---|
| Keyboard | Without a mouse: go through setup, ask a question, stop an answer, open a source, search the library, add and remove a file, edit memory, switch model, quit | Every step works. Focus is always visible and never lands on something hidden |
| Screen reader | The same steps with VoiceOver (Mac) and NVDA (Windows) | Each control has a name. The person hears each status change in the Screen reader rules |
| Zoom | Zoom to 200%. Ask a question and open a source | No cut-off or overlapping text, no sideways scroll |
| Reduced motion | Turn on the system setting. Ask a question | Nothing blinks, spins or glides |
| Themes | Dark mode on both systems, and one Windows contrast theme | All text is readable. The picked option and the focus outline are visible |

### Who and when

- Anyone who runs `python3 tests/run_all.py` runs the automated test.
- The person who runs `packaging/build.sh` runs the manual checklist after the build and before `gh release create` (README, "Package the apps").
- A new failure blocks the release, or goes in the release notes as a known problem.
- After a change to `docs/index.html`, run the Keyboard and Zoom passes on that page in a web browser.
