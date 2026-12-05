# Accessibility spec for Survival LLM

Status: draft for review, December 5, 2026. Audited at commit `7d1fe29` (version 0.4.1) by reading the files. Nobody has run a screen reader against the app for this spec.

## 1. Scope

| Page | Files | Rule |
|---|---|---|
| The app (primary) | `app/static/index.html`, `app/static/app.css`, `app/static/app.js`, and the window options in `app/server.py` | Meet everything in this spec |
| The project web page (secondary) | `docs/index.html` | Same standard. `docs/` is live, so a fix goes out with a release publish |

Not covered: the text of library articles and of AI answers (the app controls their structure, not their words), and the system's own windows (the folder picker, the WebView2 installer).

## 2. The standard

**Target: WCAG 2.2, Level AA.**

- The whole UI is a web page inside a web view, so WCAG applies to it directly.
- 2.2 is the current W3C version. It adds three AA rules that this UI touches: Focus Not Obscured (2.4.11), Dragging Movements (2.5.7, which the Choose files button meets) and Target Size (2.5.8).
- AA and not AAA: W3C does not recommend AAA as a general policy for a whole site, because some content cannot meet every AAA rule.
- WCAG alone does not prove the app works with a screen reader. A streaming chat is the main risk, and only a screen reader pass can check it (section 8).

The app must work with these:

| System | Web view | Screen reader | Required |
|---|---|---|---|
| Mac | WKWebView | VoiceOver | Yes |
| Windows | WebView2 | NVDA | Yes |
| Windows | WebView2 | Narrator | Quick check only |

The two web views behave differently (WebView2 is Chromium, WKWebView is Safari's engine). A pass in one does not prove the other. A pass in a web browser (`app/server.py --browser`) does not prove the app window, because the window has its own zoom and key handling.

## 3. What works today (keep it working)

These are the regression list. A change must not break them.

| What | Where |
|---|---|
| Page language is set | `index.html:2` |
| Landmarks: header, main, chat section, reader aside, search form | `index.html:12, 28, 29, 82, 84` |
| Windows are native `<dialog>` opened with `showModal()`, each named by its heading. The browser gives the focus trap, Esc to close, and focus back to the opener | `index.html:94, 102, 117, 146, 164, 171` |
| Every field has a label | `index.html:56, 59-72, 85, 110, 154-156` |
| Icon-only buttons have a name | `index.html:33, 87, 97` |
| Progress bars have a name | `app.js:253, 359, 558` |
| A hidden live region announces: answer ready, model changed, setup done, memory changes | `index.html:179`, `app.js:38, 215, 601, 970, 987` |
| Redraws skip an unchanged screen and put focus back | `app.js:222, 284, 608, 626, 697, 710, 1419` |
| The reader moves focus to the article title, and back to the opener on close | `app.js:1101, 1132` |
| The Send button's name follows its label (Send, Stop) | `app.js:773` |
| Buttons, links, selects and radios show a 2 px focus outline | `app.css:117, 323` |
| The setup spinner stops under reduced motion | `app.css:143` |
| Dark mode follows the system | `app.css:15-30` |
| Drag and drop has a button that does the same | `index.html:127` |
| The chat scrolls on its own only when the person is near the bottom | `app.js:765-768` |
| Body, muted, accent and error text pass 4.5:1 in both themes (computed from the variables in `app.css:1-35`; lowest is muted text on the person's own message bubble, 4.54:1) | `app.css:1-35` |

Keyboard traps: none found.

## 4. Basic failures to fix

One row is one failure. Order is by how much it blocks the person.

| ID | What happens today | Where | WCAG | Required behavior |
|---|---|---|---|---|
| FAIL-1 | The app window blocks zoom gestures. `create_window` does not pass `zoomable`, and pywebview 6.2.1 defaults it to off, then cancels pinch and Ctrl+wheel zoom. Whether the zoom keys work is not known (VER-1) | `app/server.py:2076-2077` | 1.4.4 Resize Text (a failure of this rule only if VER-1 shows the zoom keys fail too) | The person can zoom the app window to 200% with the keyboard on Mac and Windows |
| FAIL-2 | The status line and the "Answering with" line are rebuilt on every status check, with no unchanged test. A focused button in them loses focus: "Start it" every 1.5 s, the article count and "Change model" every 15 s | `app.js:149-150, 153-155, 164, 173, 183-186` | 2.4.3 Focus Order | Focus stays on a control until the person moves it |
| FAIL-3 | Focus drops to the page when the pressed control disappears: an example question, Keep going, Undo, the banner's Not now, the setup Download button | `app.js:808, 967, 1077, 1169, 1445`; `app.js:612, 631` | 2.4.3 Focus Order | When a control goes away, focus moves to a named place (the question box, the note that replaced it, the progress heading) |
| FAIL-4 | "Click again" confirmations last 4 or 5 seconds, then go back without a word. Nothing announces the new label. On model buttons the fixed `aria-label` hides the new label from a screen reader. Used for Quit, Delete all, Remove, model switch, library switch, change download | `app.js:195-202, 207, 246, 345-350` | 2.2.1 Timing Adjustable, 4.1.3 Status Messages, 2.5.3 Label in Name | The confirmation stays until the person answers or leaves the control. A screen reader announces the question |
| FAIL-5 | At 820 px wide or less the reader covers the whole page, but the page under it stays in the Tab order, so focus goes to hidden controls. Esc closes the reader only when focus is inside it | `app.css:296`, `app.js:1186` | 2.4.11 Focus Not Obscured, 2.4.3 Focus Order | While the reader covers the page, Tab stays in the reader and Esc closes it |
| FAIL-6 | Changes to the status line are silent: "Starting the AI engine", "Getting the model ready", "Survival LLM has stopped". The screen after Quit is silent too | `index.html:14`, `app.js:126, 153-155, 1570` | 4.1.3 Status Messages | A screen reader announces each change of state once (not each percent) |
| FAIL-7 | A failed answer and "Stopped." appear as text under the answer and are not announced | `app.js:943, 980, 981` | 4.1.3 Status Messages | A screen reader announces the failure or the stop |
| FAIL-8 | In the reader, "Searching", the result count, "Nothing found" and "Couldn't open that source" are not announced. Focus stays in the search box | `app.js:1107, 1114, 1138, 1143, 1146` | 4.1.3 Status Messages | A screen reader announces the result count or the problem |
| FAIL-9 | In Your files, the "Replace it with this one?" question appears with three buttons. It is not announced and focus does not move to it | `index.html:132`, `app.js:1228-1229` | 4.1.3 Status Messages | A screen reader announces the question, and focus moves to its first button |
| FAIL-10 | Download errors in setup and in the Models window are not announced | `app.js:260, 529-534` | 4.1.3 Status Messages | A screen reader announces a download that stopped, and what the person can do |
| FAIL-11 | Only the look of a message tells who wrote it (a tinted bubble on the right for the person). The markup has no name for the speaker, and the message list has no role | `index.html:35`, `app.js:758-764, 809-814` | 1.3.1 Info and Relationships | Each message names its speaker in text a screen reader reads ("You", the model's name). The person can jump from one answer to the next |
| FAIL-12 | Text boxes have a border of 1.2:1 to 1.3:1 in both themes, and a fill that nearly matches the panel (1.08:1 in light mode). The edge is the only thing that shows where the box is | `app.css:191-193, 212, 268-270` (colors at `app.css:3, 6, 21`) | 1.4.11 Non-text Contrast | The edge of each text box is 3:1 or more against what is around it |
| FAIL-13 | The typing cursor blinks for the whole answer, which is longer than 5 seconds for most answers (`docs/index.html:170` gives 5 to 40 seconds per question). It ignores reduced motion, and only Stop ends it | `app.css:172-173` | 2.2.2 Pause, Stop, Hide | No blink under reduced motion |

## 5. Could not verify by reading the code

These are not counted as failures. Each needs a check in the app window.

One thing looks like a failure and is likely not: the green on `.ready-note` (`app.css:146`) would be 3.64:1 in dark mode, but `.welcome p` (`app.css:85`) outranks it, so the note likely shows in the muted color.

| ID | Question | Where | How to verify |
|---|---|---|---|
| VER-1 | Do the zoom keys (Cmd or Ctrl with plus and minus) work in the app window? pywebview has no zoom code for the Mac window | `app/server.py:2076` | Run `bin/dev`, press the keys. Repeat in the Windows build |
| VER-2 | Does the page still work at 200% and 400% zoom? The 1280 px window becomes 640 and 320 CSS px. The smallest window is 420 by 520 | `app/server.py:2077`, `app.css:51-53, 268, 287, 294-298` | Zoom, or shrink the window. No sideways scroll, no clipped text, and the question box stays in view |
| VER-3 | Are announcements heard while a window is open? The live region sits outside the dialogs, and an open dialog makes the rest of the page inert | `index.html:179`, `app.js:304, 747` | With VoiceOver and NVDA: move the library from the Library window and listen for the result |
| VER-4 | Are the whole-window live regions too noisy? The Library and Updates bodies are rebuilt during a download, and the files notes are rewritten on every refresh | `index.html:131, 169, 176`, `app.js:700, 1226, 1421` | Start a download with a screen reader on. It must not re-read the window every second |
| VER-5 | Is the update banner announced when it appears? It has `role="status"` but shows by losing `hidden` | `index.html:30`, `app.js:1356-1361` | Screen reader, with an update on offer |
| VER-6 | Can the keyboard scroll a long article or a long answer? The scroll areas are not focusable, and an article the AI opens does not take focus | `app.css:79, 213`, `app.js:935` | Keyboard only, mainly in the Mac window |
| VER-7 | Does placeholder text pass 4.5:1? It uses the browser's default color | `index.html:56, 85, 156` | Read the computed color in each web view and compute the ratio |
| VER-8 | Is focus on a text box clear enough? The outline is removed and only a 1 px border changes color | `app.css:193-195` | Keyboard pass in both themes |
| VER-9 | Do Windows contrast themes keep the picked setup option visible? The radio is drawn with background and shadow, which those themes remove | `app.css:111, 114-116` | Turn on a Windows contrast theme and open setup |
| VER-10 | Are small buttons at least 24 by 24 CSS px, or spaced enough? | `app.css:346`, `app.js:1066-1087` | Measure "Show reasoning", "Undo" and "See memory" |
| VER-11 | Does the smooth scroll to setup respect reduced motion? | `app.js:798` | Turn on reduced motion, send a question with no model |
| VER-12 | How does a screen reader handle the answer while it streams? The answer is redrawn on each frame, and the "working on it" timer changes each second | `app.js:821-824` | Screen reader pass. This decides the design for FEAT-1 |

## 6. Modern features to support

Not strict AA failures, but expected of a current app.

| ID | Feature | Today | Where |
|---|---|---|---|
| FEAT-1 | A screen reader reads the finished answer, or one key moves to it. It does not read each token | Only "Answer ready from (model)" is announced | `app.js:970` |
| FEAT-2 | Esc stops a streaming answer | Only the Stop button does | `app.js:1157, 1166` |
| FEAT-3 | Reduced motion covers every animation and scroll | The spinner only | `app.css:143, 172`, `app.js:798` |
| FEAT-4 | Windows contrast themes (`forced-colors`) and `prefers-contrast` | No rules | `app.css` |
| FEAT-5 | Zoom to 400% with reflow (WCAG 1.4.10) | Depends on FAIL-1 and VER-2 | |
| FEAT-6 | No fact lives only in a hover tooltip | The Reasoning and Length limit help, the meaning of "Official", and the speed unit are `title` text | `index.html:59, 67`, `app.js:551, 787, 961` |
| FEAT-7 | Repeated buttons name their target ("Remove generator-manual.pdf") | "Remove", "Use this" and "Undo" repeat with no target | `app.js:279, 1069, 1239` |
| FEAT-8 | Each setup choice group has a name ("The library", "The AI") | Radios have no group. The heading above them carries the name | `app.js:373-381` |
| FEAT-9 | Memory over its limit says so in words | The count turns red and Save turns off | `app.js:1458-1462` |
| FEAT-10 | The reason a choice is unavailable stays readable | It fades to about 2.5:1 with the rest of the option (allowed for a disabled control, but the reason is what the person needs) | `app.css:113` |
| FEAT-11 | One main heading at all times, and a heading or label per answer | The only `h1` hides once a chat starts. Answer headings start at `h3` | `index.html:40`, `app.js:86, 589` |
| FEAT-12 | Links that leave the app say so ("opens in your browser") | No hint | `app.js:63, 457, 538, 1394` |

## 7. The project web page (`docs/index.html`)

Do not edit it outside a release publish.

| ID | Finding | Where | WCAG | Required |
|---|---|---|---|---|
| DOC-1 | In light mode the accent color `#b36b00` fails: links are 3.87:1, button text is 4.18:1, and the download size in a button is about 3.06:1. The app already uses `#8f5400`, which gives 5.66:1 on the same background | `docs/index.html:25, 42, 47-50` | 1.4.3 Contrast (Minimum) | 4.5:1 or more. Use the app's accent |

Checked and fine: page language (`:2`), the screenshot's alt text (`:89`), heading order, table headers (`:104`), dark mode, underlined links, default focus outlines. To verify by hand: keyboard scroll of the wide table on a narrow screen (`:62`).

## 8. Ongoing evaluation

Two parts: one automated test, and one manual checklist per release.

### Automated: `tests/a11y_test.py` (to write)

A plain script in the repo's style: standard library only, `check(name, ok, detail)`, exit 1 on a failure. `tests/run_all.py` picks up any `*_test.py`, so the runner needs no change. It reads files and starts nothing.

| Check | Reads |
|---|---|
| `<html>` has `lang`; no duplicate `id`; no positive `tabindex` | `index.html` |
| Every button has text or `aria-label`; every input, select and textarea has a label | `index.html` |
| Every `<dialog>` has `aria-labelledby` that points at a real id | `index.html` |
| Each listed text and background pair of CSS variables is 4.5:1 or more, in the light and the dark block | `app.css`, `docs/index.html` |
| Every `animation` has a `prefers-reduced-motion` rule that turns it off | `app.css` |
| The window is created with `zoomable=True` | `app/server.py` |

Limit: most of the UI is built from strings in `app.js`, and this test does not run the page. It cannot see focus, announcements, or anything in sections 4 and 5 that happens at run time. The manual pass covers those.

Until DOC-1 is published, the `docs/index.html` contrast check fails. Add that check in the same release that fixes the page.

### Manual: one checklist before each release

Run it in the app window, not a web browser. On the Mac use `bin/dev --release`. Use `bin/dev --new-user` for the setup screens. Estimate, not measured: 30 minutes for each system.

| Pass | Steps | Pass when |
|---|---|---|
| Keyboard only | Unplug the mouse. Go through setup, ask a question, stop an answer, open a source, search the library, add and remove a file, edit memory, switch model, quit | Every step works. Focus is always visible and never lands on something hidden. Section 3 still holds |
| Screen reader | The same steps with VoiceOver (Mac) and NVDA (Windows) | Each control has a name. The person hears: answer started, answer ready, errors, download done, each confirmation question |
| Zoom | Zoom to 200%. Repeat the chat and reader steps | No clipped or overlapping text, no sideways scroll |
| Reduced motion | Turn on the system's reduced motion setting. Ask a question | Nothing blinks, spins or glides |
| Themes | Dark mode on both systems, and one Windows contrast theme | All text is readable. The picked option and the focus outline are visible |

### Who and when

- The automated test runs whenever someone runs `python3 tests/run_all.py`. The repo has no automatic test run.
- The person who runs `packaging/build.sh` runs the manual checklist after the build and before `gh release create`. README's "Package the apps" section points here.
- A new failure blocks the release, or goes in the release notes as a known problem.
- After a change to `docs/index.html`, run the keyboard and zoom passes on that page in a web browser.

## 9. Decisions for the owner

| ID | Question | Decision |
|---|---|---|
| Q1 | Who runs the Windows passes (NVDA, contrast theme)? | Unknown. TBD, owner to fill |
| Q2 | Where does the checklist live once this spec is accepted: README's "Package the apps" section, or a file next to the tests? | Proposed: `ACCESSIBILITY.md` at the repo root, next to `SOURCES.md`. It holds this spec and the checklist; README's release steps link to it |
| Q3 | FAIL-12 reads WCAG 1.4.11 strictly for text boxes. Accept it as a failure, or move it to section 6? | Yes, a failure. FAIL-12 stays in section 4 |
