# Wheretago's Macros

**Automate the boring clicks.** A free, open-source macro app for Windows: record what you do, edit it as a
step list or a node graph, and let it run by itself. The core handles mouse and keyboard; everything else is an
optional pack, so the app is only as heavy as the features you turn on.

https://github.com/user-attachments/assets/c8544ecb-f858-4ea9-b142-baa0ddf25a6c

![Wheretago's Macros](reports/v3.3.jpg)

## Download
Get `WheretagoMacros-Setup-<version>.exe` from [Releases](../../releases). It installs per user (no admin),
adds shortcuts and an uninstaller, and brings WebView2 if the PC needs it. No Python needed.

> **Windows may warn about the installer.** The app isn't code-signed yet, and it watches the keyboard and
> mouse and sends input, which antivirus heuristics dislike. The full source is here, so you can read it or
> build it yourself (below).

## What it does
- **Record and replay** clicks, drags (with their real path and speed), scrolls and keys. Speed 0.5×–4×,
  repeat 1–∞, start delay, per-macro hotkeys (Toggle / Hold / Restart), play from any step.
- **Two editors:** a step list, or a node graph with loops, If, variables, math and wires.
- **Exact timing:** a fixed timeline, so 200 steps don't drift; keys and clicks go out as hardware scan codes.
- **Reliable runs:** clicks and search areas follow their window, focus guard (pauses if another app takes
  focus), humanize (timing/position variance, curved paths), corner fail-safe, emergency-stop hotkey, held keys
  always released, a screenshot saved when a run fails.
- **Run it your way:** hotkeys, triggers, or the command line:
  `WheretagoMacro.exe --play "My macro" --minutes 20 --loops 3`.

### Packs (turn on in *DLC packs*)
| Pack | Adds |
|------|------|
| Workflow | Loops, labels, run another macro, open apps/links, focus/place/wait for windows, clipboard, variables, files |
| Vision | Wait for / branch on colors, find an image (also turned or resized), find a color patch, screen snapshots. Downloads numpy + OpenCV when enabled |
| Text Reader (OCR) | Find, wait for, branch on and read text on screen (free Tesseract engine) |
| Web & AI | Ask AI (ChatGPT, Claude), **AI fill form**, info banks, Pushover / Discord / Telegram messages, web requests |
| Office (Excel) | Read and write cells, next empty row, run Excel macros |
| Triggers | Start macros at a time, every N minutes, when a window appears, when idle, from a web signal or feed |
| Gaming | Auto clicker, key spam, hold key, combos, scan codes for DirectInput games |
| Text Typer, Media, Python | Type text; media keys and volume; your own Python block |

Core also has **Move to text cursor** and **For each spreadsheet row** (run steps once per row of a .csv or .xlsx).

### AI fill form
Looks at the window in front, fills text fields, ticks boxes and picks dropdowns, scrolls, and repeats until the
form is done. It **stops before Submit** by default so you review. Personal details come only from your
**info bank** (a folder of .txt / .md files on your PC). It never types passwords, card, bank or ID numbers: the
AI is told so, and the app also refuses to type anything that looks like a card or IBAN number.
API keys stay on your PC (`data/keys.json`) and never go inside macros.

## Safety
- Python code from someone else's macro only runs after you read it and click Trust.
- Importing a macro that opens programs, or that reads your data and sends to the web, asks first and drops its
  triggers.
- Web signals listen on this PC only unless you set a secret key; without one, web pages can't trigger them.

## Build from source
1. Windows 10/11 and Python 3.12 on PATH.
2. Double-click `Start.bat` (creates `.venv` the first time and runs the app).
3. Tests (headless; they move the mouse briefly and press F24, nothing else):
   `.venv\Scripts\python tools\test_core.py` and `.venv\Scripts\python tools\test_nodes.py`.
4. Package: `powershell -ExecutionPolicy Bypass -File tools\build.ps1`; installer: `tools\release.ps1`
   (needs Inno Setup).

## Make your own pack
1. Create `dlc/<id>/dlc.json` with `{"id", "name", "version", "description", "icon", "requires": {"import_name": "pip-package"}}`.
2. In `dlc/<id>/__init__.py`, write `register(registry)`, which adds `ActionType(id, label, icon, group, run, fields, summary)`.
3. `run(step, ctx)` performs the step: use `ctx.stop`, `ctx.speed`, `ctx.vars`, `ctx.expand(text)`, `ctx.cleanup[...]`.
4. Field types (`number`, `text`, `select`, `key`, `point`, `pixel`, `image`, `area`, `macro`...) build the editor: no UI code needed.
5. Optional: `registry.add_trigger(TriggerType(...))` starts macros automatically.

## Layout
```
app.py      window, API the UI calls, CLI (--play, --install-dlc)
core/       registry, inputs, screen capture, recorder, player, node graph, windows, triggers, packs loader
dlc/        the optional packs
ui/         index.html, styles.css, app.js, nodes.js (vanilla JS, no build step)
tools/      tests, build, release
reports/    a screenshot for every version (see CHANGELOG.md)
```

## License
[MIT](LICENSE)
