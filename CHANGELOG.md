# Version reports

Newest first. Each version has a screenshot in `reports/`.

---

## Unreleased: spreadsheet rows, focus guard, snapshot, CLI play, turned images

- **For each spreadsheet row** (Flow): runs steps (or its Loop wire) once per row of a .csv or .xlsx. Each column becomes a variable (`First name` -> `{First_name}`), plus `{row}`. Reads .xlsx without Excel or extra libraries. Pair it with AI fill form to fill one form per row.
- **Snapshot screen** (Vision): one screen grab shared by the color, image and text checks after it, for a set time. 50 pixel reads took 0.1 ms instead of ~350 ms.
- **Focus guard** (playback options): pauses while another app has focus and carries on when the macro's window is back. Focus window and Open app steps move the guard to the new window.
- **Window size check and Set window position & size** (Workflow): the console warns once when a followed window's size changed since setup; the new step puts a window at a fixed spot and size first. Search areas now follow their window like clicks do.
- **Play from the command line:** `WheretagoMacro.exe --play "Cookie Clicker bot" --minutes 20 --loops 3`. Exit code 0 done, 1 failed, 2 no such macro, 3 the app is open.
- **Imported macro warning:** a macro that reads your data (files, spreadsheets, clipboard, info bank, screen text, Python) and also sends to the web asks before it's kept, and loses its triggers.
- **Failure screenshots:** a failed run saves the screen and the error in `data/failures` (newest 20 kept); the console shows the path.
- **Real rate in the console:** Auto clicker and Key spam log their achieved rate and late ticks.
- **Recorded moves keep their speed:** path points store their share of the time, so playback keeps the hand's speed-up and slow-down. Old recordings play as before.
- **Find image / If image: also find it turned (up to 15°, 45°, any angle) and resized (±10%, ±25%).** Slower: give it a search area.
- Playback freezes the Python garbage collector's old objects (shorter pauses mid-macro).
- Fix: AI fill form's empty Form area now reads "The window in front", not "Whole screen".
- Security: web signals without a secret ignore requests made by web pages (a site you visit could fire them before); secrets are checked in constant time and left out of exported macros.
- Security: importing a macro that opens programs or runs Excel macros now warns on its own.
- AI fill form refuses to type anything that looks like a card or IBAN number, and can no longer leave Ctrl held down.
- Find image with turns/resizes checks a shrunk screen first: about 40% faster.

## Unreleased: AI fill form, info banks, move to text cursor

- **New Web & AI step: AI fill form.** It screenshots the window in front (plus the text read from it, if the Text Reader pack is on), asks the AI what to click, type and pick, does it, scrolls, and looks again until every question is answered. It stops before Submit unless you set "At the end" to submit. Personal details come only from an info bank; it never types passwords, card or ID numbers.
- **Info banks:** folders of .txt / .md files in `data/infobank/<name>` that the AI may use as facts about you. Ask AI and AI fill form take a bank name; the new *Info bank* value block outputs a bank's text for any other block.
- **Ask AI can look at screenshots** (Claude and ChatGPT), and has a third choice, **Agent on this PC**: the question and screenshot go to `data/ai_bridge` and any local agent or script writes the answer back. No API key needed.
- **New Mouse step: Move to text cursor.** Finds the blinking text cursor (classic apps, Chrome, Edge, Electron) or at least the focused text field, then moves there or clicks it. x/y also land in `caret_x` / `caret_y`.

---

## Unreleased: exact timing in loops, Find color, Cookie Clicker example

![Cookie Clicker bot](reports/cookie-bot.jpg)

- **Exact timing in auto clickers, key spam, glides, camera turns and Type text.** They now keep a fixed schedule, so the work done on each tick no longer adds up: an auto clicker at 100 clicks/s really clicks 100 times a second (it was 96, and 75 ms late after 2 s), and a 1 s "Move to" takes 1.000 s (it took 1.05 s). Measured with `tools/timing_real.py`, which watches the real input Windows receives.
- **"For N seconds" is exact:** 2 s of key spam at 20/s is 40 presses, never 41.
- **New Vision step: Find color.** Finds the biggest patch of a color on screen and clicks it (or moves there, or just reads x/y). Unlike Find image it doesn't care how the thing is turned or sized: spinning or pulsing buttons, game pickups. Stray pixels of the same color don't count.
- **Example macro: Cookie Clicker bot** (`examples/cookie-clicker.wmacro`): clicks the cookie, catches golden cookies with Find color, buys upgrades and buildings. Import it from the macro list.
- Fixes: an edit made right before opening another macro (within a quarter second) was lost; pressing Play while a macro played left a mouse hook running; a failed mouse-button release could leave playback stuck as "playing"; a click count given as text failed; Find image / Find text double click ignored Stop for 40 ms; the Gaming pack sent Menu and Print Screen as the wrong key.

---

## v3.3: mono logo icon, re-route wires by dragging, pulled-off blocks stay wired, console off by default, resize from any edge

![v3.3](reports/v3.3.jpg)

- **The app icon is now the mono logo** (exe, installer, Start menu and desktop shortcut): the logo on a white circle with a small red "m" badge. Windows may show the old shortcut icon until its icon cache refreshes (sign out and back in, or restart Explorer).
- **Re-route a wire by grabbing it.** Click and drag a wire: the end nearer to where you clicked comes loose and follows the mouse, the other end stays put. Drop it on another block to plug it in there (if the block has several outputs that fit, a menu asks which). Drop it on empty canvas to remove the wire (Ctrl+Z brings it back). A click without dragging changes nothing; Alt+click still deletes a wire.
- **Pulling a block off a stack keeps it connected:** the joint turns into a wire (string), so the flow still runs the same. Dock it onto another block and the old string goes.
- **The console starts closed** every time the app opens. Open it from the Console button when you need it.
- **Resize the window from any edge or corner**: put the mouse on an edge or corner and drag (the handles are hidden in full screen).

---

## v3.2: select & copy blocks, side stacks, Then do, compact & groups, console, search, minimap

![v3.2](reports/v3.2.jpg)
![v3.2 console](reports/v3.2-console.jpg)

- **Black & red is the default theme** (a fresh install, and settings that still had the old default). The mono logo now sits in a white circle so it doesn't melt into dark backgrounds (with a thin ring on light themes).
- **Selecting blocks.**
  - Ctrl+click adds or removes a block. Shift+click selects the blocks on the flow between the last one and this one. Alt+click selects a block and everything under it (its main path and docked bricks). Ctrl+A selects all.
  - **Drag on empty canvas draws a selection box** (Ctrl/Shift keeps what was selected). **Panning moved** to middle-drag, right-drag, or Space+drag.
- **Copy / paste blocks:** Ctrl+C / Ctrl+X / Ctrl+V, also between macros. Paste lands at the mouse (or "Paste here" in the right-click menu), with the wires between the copied blocks. Blocks pasted into the Simple list arrive as steps, and steps copied there paste as a wired chain.
- **Sideways stacks.** A block's main output (Next / Yes / Loop) still stacks a block under it. Each other output (No, Not found, Then do, Timed out...) holds one block to its right, so a block takes as many side bricks as it has extra outputs and no more.
- **Then do** (Find text, Find image): a new output that runs a whole chain of blocks on what was found (`{found_x}`, `{found_y}`...), then Next carries on.
- **Compact blocks:** C (or right-click > Compact) shrinks blocks to a small pill with their icon and name; double-click opens one again. Right-click the canvas for "Compact all / Expand all".
- **Groups:** Ctrl+G folds the selected blocks into one Group block (whole stacks go in). Double-click it to open and edit what's inside, Esc or "← Back" to leave, Ctrl+Shift+G (or right-click > Ungroup) to unfold. Wires into and out of a group attach to its edges. The blocks inside still play exactly where they're wired.
- **Find a block (Ctrl+F):** searches names, settings and notes (inside groups too). Enter / Shift+Enter jump between matches.
- **Minimap** in the corner: click or drag it to move the view. Right-click the canvas to hide it.
- **Console** (button at the bottom right): steps as they run, errors, triggers that fired, warnings (e.g. a feed that couldn't be reached), and a live **Variables** table. **Pause**, **Resume** and **Step** (one block at a time). Right-click a block > **Pause here** to stop before it every time. Closed, the console costs nothing: variables and log lines are only sent while it's open.
- **Open… shows every app** (no 200 limit), now also from your desktops and taskbar pins, with **their icons**. Icons load only for the rows on screen and are kept as small files in `data/iconcache` (1-3 KB each), not in memory.
- `tools/test_nodes.py` runs all 70 block types one by one (fake mouse/keyboard, fake web sends, real screen reading on a test window, Excel on a hidden temp workbook). All pass.

---

## v3.1: more themes, smarter defaults, Open…, Excel & Media packs, web signals and feeds

![v3.1](reports/v3.1.jpg)
![v3.1 open](reports/v3.1-open.jpg)
![v3.1 signals](reports/v3.1-signals.jpg)

- **Themes.** Settings > Appearance is now a grid: Space & purple, White & jade, **Black & red**, **Cherry**, Black & gold, Deep ocean, Forest, Ember, Paper & ink, Sakura, Sky, and **Custom** (dark or light base, plus your own background, text and accent colours). Space and Jade keep the pig logos; every other theme uses the mono logo. The window background and the status pill follow the theme.
- **Smarter defaults for new blocks.**
  - Mouse steps, pixel checks and the auto clicker start with empty X/Y, which means "where the mouse is".
  - Variable, Change variable, Set / If variable use the variable you used last. Compare and Decision start with `{that variable}`.
  - Key up picks the key a Key down left held. Mouse up picks the button of the last Mouse down.
  - Focus window and Wait for window start with the window you were using last.
  - Run macro starts with another of your macros. Open app starts with the last program you picked.
- **Open app: "Open…" button.** Lists every app in your Start menu (desktop and Store apps, e.g. Excel, Chrome, Spotify) with a search box. "Browse files…" opens Program Files and only shows things Windows can run (.exe, .lnk, .url, .bat, .cmd, .appref-ms). New "Arguments" field, and `{variables}` work in both.
- **Text files** (Workflow Pack 1.2): **Write to text file** (add a line, or replace the file) and **Read text file** (whole file, last line or number of lines, into a variable). Good for a to-do list in Notepad.
- **Office Pack (Excel), new DLC:** Open workbook, Read cell, Write cell, Next empty row, Run Excel macro, Save workbook. It drives the Excel on this PC (the workbook in front, or one by name or path). Cells take `{variables}`, e.g. `A{row}`.
- **Media Pack, new DLC:** play/pause, next/previous track, volume up/down/mute, and Set volume (0-100).
- **Signals** (Triggers Pack 1.1):
  - **Web signal:** the macro starts when something opens `http://localhost:8787/<name>`, from a script, a shortcut or another app. Values sent along become variables, e.g. `/todo?title=Essay` gives `{title}` (GET query, form or JSON body). "This PC only" by default. "My network" (e.g. a phone shortcut on the same Wi-Fi) needs a secret key. A "Copy link" button copies the address.
  - **New item in a feed or calendar:** checks an RSS, Atom, iCal or JSON address every N minutes and runs the macro once per new item with `{item_title}`, `{item_link}`, `{item_date}`, `{item_text}`. Items already there are skipped by default. Seen items are remembered (`data/feeds_seen.json`), so a restart doesn't repeat them.
  - Example: Google Classroom puts each class's due dates in a Google Calendar. Paste that calendar's secret iCal address, then add a Write to text file step with `- {item_title} (due {item_date})` to keep a to-do list.
- The Triggers popup opens to the left so it no longer runs off the window.

---

## v3.0: Space & jade themes, the pig, Lego stacks, variables, background mode

![v3.0](reports/v3.0.jpg)
![v3.0 light](reports/v3.0-light.jpg)

- **New look.** Dark theme is now **Space & purple**, light theme **White & jade** (switch in Settings). The pig is the new logo in the title bar and the icon of the exe, shortcut, taskbar and Task Manager (`tools/make_icon.py` draws it from `assets/pig-dark.svg`, still with the small "m").
- **Simple / Node tree tabs.** Bigger tabs at the top right. A node macro that is just one straight line of steps turns back into a classic step list when you pick Simple (Ctrl+Z undoes it). One with branches or value wires keeps its wires and shows them as badges.
- **Tidy up** (button at the bottom, T, or right-click the canvas): lays the blocks out along their wires so wires get short. The main path goes straight down; No / Loop / extra outputs open a lane to the right; value blocks sit to the left of what they feed.
- **"Download more…"** at the bottom of the add-block menu opens DLC packs.
- **Lego stacks.** Drag a block so its top-left corner touches the bottom of another one: it snaps under it (the target glows) and they join with no wire. Dragging the top block moves the whole stack. Pulling a lower block off takes it and the blocks under it away. Duplicate a stack's top block to copy the whole stack with its joints. Dropping into the middle of a stack slots it in. Only a block's Next joins a stack; Yes/No, Loop, Not found etc. still use wires.
- **Click where the mouse is.** Leave X and Y empty on Click, Move, Drag, Mouse down/up or Scroll and the step uses the mouse's position when it runs. New mouse steps start empty.
- **Variables.**
  - The **Variable** block now has a start value and "Each time the macro plays": **reset** or **remember**. Remembered values are saved on this PC (`data/vars.json`) when the macro ends or is stopped, and every macro shares them by name. A remembered "money" keeps counting between runs, with no need to re-read it with OCR.
  - New **Change variable** block (set to / add / subtract / multiply by / divide by, wireable value), with a "value" output.
  - `{name}` in any field still reads a variable, and the Variable block's output can be wired into any field.
- **Background mode.** Pressing × now asks: **Run in background** or **Quit** (remember the choice in Settings > When I close the window).
  - In the background the window closes. A window-less copy (about 20 MB, no WebView) keeps hotkeys, per-macro hotkeys, mouse buttons and triggers working. It has no taskbar button and shows in Task Manager as WheretagoMacro.
  - Opening the app again closes the background copy and brings the window back. Pick Quit then to close everything.
- **Silent macros:** a "Silent" switch in a macro's speed/repeat menu. It plays without hiding the window or showing the status pill.
- **More hotkey buttons:** mouse side buttons (Mouse 4 / Mouse 5) work as hotkeys and are swallowed so the browser doesn't go Back. F13-F24 work too, and so does any key the browser can't name. A gaming keyboard's M-keys (e.g. Razer BlackWidow M1-M5) work once its software maps them to a key such as F13-F17. The mouse hook only runs while some hotkey uses a side button.
- The inspector's "Select a block to edit it" box is sized to its text with even padding.

---

## v2.10: Hotkeys stay out of other apps, Wait until, canvas comments

![v2.10](reports/v2.10.jpg)

- **Fix: F10 / F9 no longer reach the app you're in.** The app's own hotkeys (Record, Play, Stop while playing, and each macro's trigger) are now swallowed by the keyboard hook. F10 is Windows' menu key, so before this Notepad's menu opened and the macro's keys went into that menu. In the app's own window keys still pass, so you can set hotkeys. Letter hotkeys still type, as before.
- **Fix: Repeat in Nodes** shows "3 times" (or "until stopped") instead of a meaningless "steps 1 to 1". A Repeat added from List view of a node macro no longer carries a step range.
- **Fix: steps added in List view** no longer land on top of blocks in Nodes view. They go below the step before them, moved further down until the spot is free.
- **New: Wait until** block (Flow, Nodes only). Wire a Yes/No in (Text on screen?, Compare, And...). It checks every N ms (default 250) and goes on through **Ready** once it's yes. Optional time limit: after it, the **Timed out** wire runs (no wire there = the macro stops with a clear error). No While loop needed.
- **New: comments on the node canvas.** Right-click empty space > Add comment here. Type a note, drag the corner to resize it into a frame, drag its header to move it (blocks inside move with it), × deletes. Comments never run.
- **Undo hint:** deleting a wire, unlinking a value or deleting a comment shows "Ctrl+Z to undo".

---

## v2.9: Web & AI pack, Python block, two-column add menu

- **Web & AI Pack** (new DLC, off until you turn it on in DLC packs). Standard library only, nothing to download.
  - **Phone notification** (Pushover): title, message, priority.
  - **Discord message** (webhook) and **Telegram message** (bot).
  - **Ask AI**: ChatGPT or Claude. Prompt with {vars} plus an "Extra text" field you can wire Read text into. The answer goes to a variable and an "answer" output. Defaults: gpt-5-mini / claude-opus-5-5 (type any model name to change). Claude requests ask for an automatic fallback model if the first one declines.
  - **Web request**: GET/POST/PUT/DELETE any URL, JSON body, take one field out of the JSON answer (`data.items.0.price`), save to a variable and a "response" output.
  - **API keys** are typed in DLC packs under the pack and saved in `data/keys.json` on this PC only. They are never stored inside macros, so sharing a macro never shares your keys. The app never shows a saved key again.
- **Python Code Pack** (new DLC, off until you turn it on, with a warning first).
  - A **Python code** block: inputs `a`, `b`, `c` (wire anything in; numbers stay numbers), `out = ...` becomes the "result" output and a variable, `ok = False` takes the No output.
  - Helpers inside the code: `vars`, `key("openai")` (your saved keys), `get_json(url)`, `post_json(url, data, headers)`, `wait(s)`, `stop()`, `stopped()`, `log(...)`.
  - Errors show on the block with the line number.
  - **Trust check:** code only runs if this PC trusts it (by its SHA-256 in `data/trusted_code.json`). Code you type is trusted as you type. Code that arrives in someone else's macro shows a red "Not trusted on this PC" box and stays blocked until you read it and click Trust. A macro can't mark its own code as trusted.
  - Limit: code runs inside the macro, so an endless loop can't be force-stopped. Check `stopped()` in long loops.
- **Add menu in two columns** when the list is long (nodes and list view).
- Tests: web request GET/POST against a local test server with a JSON field, Ask AI for both providers (prompt, keys, default models), missing-key error, untrusted code blocked, trusted code with out/ok, error line numbers, Python block in a graph with a wired number, Python calling a web API.

![Two-column menu](reports/v2.9-menu.jpg)
![Keys](reports/v2.9-keys.jpg)
![Python block](reports/v2.9-python.jpg)

---

## v2.8: Step list block, If / And / Or / Not, For, While, Break, Text on screen?

- **Step list block** (Flow): one block that holds a plain step list, like an old-style macro, so a long run of steps doesn't become a mess of nodes. Double-click it (or "Open steps") to edit its steps in the list editor: add, record, paste, labels, Repeat, If all work inside. "← Back" or Esc returns. On the canvas it shows "3 steps: Key press, Click, Wait".
- **Conditions** (Values): **Compare** (A > B, is, contains...), **And**, **Or**, **Not**. They give Yes / No and wire into any Yes/No field.
- **If** (Flow): takes a wired Yes/No and follows its Yes or No output.
- **For** (Flow): counts From to To (up or down, Step by), puts the count in a variable (`{i}`) and on an "i" output, and runs the Loop wire each round.
- **While** (Flow): runs the Loop wire while (or until) its wired condition is Yes. The condition is checked again before every round. Optional round limit.
- **Break** (Flow): inside a loop (Repeat, For, While), "exit the loop" carries on from the loop's Done output. "stop the macro" stops everything.
- **Text on screen?** (Text Reader pack): Yes/No if the text is on screen (Tesseract), plus where it is (x, y). Example: While → Step list (farm) → If ← Text on screen? "DIED" → Yes → Click Revive → Break.
- Tests: Step list (with Repeat inside), If with Compare + Not + And, For counting down into a wired field, Break (exit / stop), While re-checking, While round limit, Text on screen? on a rendered image.

![v2.8](reports/v2.8.jpg)

---

## v2.7: Swap freely between List and Nodes

- **List and Nodes are two views of the same macro now.** Switch any time with the List / Nodes buttons; nothing is converted back and nothing is lost.
  - A list macro becomes a node macro the first time you open Nodes. From then on the List view shows its blocks as rows, following the main flow from Start (each block's Next / Yes output).
  - **Editing in the list rewires the plain "next" wires only**: reorder, add, record, paste, duplicate or delete rows and the chain follows the row order.
  - **Every other wire stays** (No, Not found, Loop, split signals, jumps, value wires) and shows as a small badge on its row, e.g. `No → #4`, `x ← #5`, `ends here`. Edit those in Nodes.
  - Fields that wires replace (an If's yes/no "do", Repeat's start/end) are hidden in the list too, and "Play from here" / "Test this step" work on the row's block.
  - Value blocks (Number, Math...) don't appear as rows; they stay in the Nodes view.
  - The view you picked is saved with the macro.
- Removed: converting a node macro back to a step list (the "only while it is one plain chain" limit from v2.6 is gone).

![v2.7](reports/v2.7.jpg)

---

## v2.6: Node editor + exact timing

- **Node editor.** A macro can be blocks joined by wires, like signals, instead of a list (the List / Nodes switch above the steps). New macros start as nodes (Settings > Recording to change).
  - **Flow wires** (bottom to top) say what runs next. Drag from a block's output to another block. Drop on empty space to add a block there, already wired.
  - **One output to several blocks runs them at the same time**, like a signal splitting. **Several Start blocks** run side by side. Wires can loop back.
  - **"If" steps get Yes / No outputs**, detectors (Find text, Find image, Focus window...) get **Next / Not found**, and **Repeat** gets **Loop** (runs that branch N times) and **Done**. An unwired Not found still stops the macro with the error, like before.
  - **Value wires** (dashed, left to right) carry results into another block's fields: Find text's x / y / text, Find image's x / y, Read text, Set variable. For example, Find text's x and y go into a Click's position.
  - **Value blocks:** Number, Variable, Math, Random number, Text, Mouse position. **Decision** compares two values (Yes / No).
  - **Editing:** an inspector on the right edits the selected block, with the same fields as the list. Drag blocks, wheel to zoom, drag the background to pan, F fits the view. Shift-click selects several. Del, Ctrl+D, right-click for Play from here / Test / Disable, right-click or Alt+click a wire to delete it.
  - **The running block glows.** A failing block is outlined red and selected.
  - **Recording into a node macro** adds the recorded steps as a wired chain after the selected block. Pasting works the same way.
  - **Any list macro converts to nodes**, with If skips and labels becoming wires. A node macro converts back while it is one plain chain. "Run macro" can run node macros.
  - Modelled on MacroMagi's "flow goes down, values go across".
- **Timing is exact now (the "Roblox results varied" report).** Measured with `tools/timing_bench.py`, 200 key presses at 80 ms:
  - Before: drifted +289 ms by the end (+3 s when the window was minimized), single gaps up to 105 ms.
  - Now: 0 ms drift, typical jitter ±0.05 ms.
  - Waits run on a fixed timeline, so the few ms each step costs never pile up.
  - The step highlight no longer waits for the window (it was blocking every step while minimized).
  - The last 1.5 ms of each wait is spun for precision, and playback runs at high thread priority.
  - Roblox still reads input once per frame (about 16 ms at 60 FPS), so a press can land up to one frame later in-game. Holds of at least 1 frame (20 ms+) are always seen.
- **Undo** now undoes exactly one edit (it used to need two presses).
- Tests: 105 checks (graph runner: chains, value wires, Yes/No, split signals, Repeat, Not found, two Starts, list/graph conversion; timing drift).

---

## v2.5.1: Pick fixed

- **Pick no longer freezes or misses the click.** Pick used a global mouse hook, and the app trims its memory as it minimizes. Windows silently drops a hook that answers slowly, so the click went nowhere and the app stayed hidden for 30 seconds.
  - Pick now lays an invisible window over every monitor that catches one click (crosshair cursor). There's no hook, so there's nothing to time out, and the click never reaches the app underneath.
  - Esc cancels. It gives up after 60 s.
  - The app no longer trims memory while you're picking.
  - Applies to every Pick: points, pixel colors, areas and template images.

---

## v2.5: Game camera turns + in-place updates

- **Camera turning in games (Roblox and others).** Games lock the cursor while you turn the camera (right-drag, shift lock, first person) and ignore "jump the pointer to x, y" moves. So:
  - **New step "Turn camera (move by)"** moves the mouse *by* an amount (right/left, down/up px) over a duration, optionally holding a button (default: right, which is how Roblox turns the camera).
  - It sends relative mouse motion, the same thing a real mouse sends, which games read as raw input. It works with every input engine (pynput and pyautogui fall back to SendInput for this, since theirs only reposition the pointer).
  - **Recording picks it up by itself:** while recording, the app also listens to raw mouse motion (Windows Raw Input). A right-drag where the pointer stayed put but the mouse moved becomes a Turn camera step with the exact motion recorded. With "Mouse movement" on, first-person / shift-lock turning (no button) is captured too.
  - Normal drags on the desktop are unchanged.
- **New Setups update instead of reinstalling.** Running a newer `WheretagoMacros-Setup-x.exe` on a PC that has the app:
  - Shows "Version 2.4.0 is installed. This updates it to 2.5.0" with one **Update** button: same folder, same shortcuts, no questions.
  - Closes the open app first (politely, then for sure) instead of refusing to continue.
  - Keeps macros, settings and downloaded pack libraries; replaces the program files cleanly so nothing stale from the old version lingers.
  - `Setup.exe /SILENT` updates with no clicks and reopens the app.
  - Tested: 2.4.0 installed with the app open, then 2.5.0 run over it; same folder, macros and libs kept, old files gone, app reopened.
- **Sturdier:** one broken file in the macros folder no longer stops the macro list from loading.
- Tests: 90 checks (camera-turn recording, turn playback, raw input listener).

---

## v2.4: One installer to share

- **`releases\WheretagoMacros-Setup-2.4.0.exe`** (18 MB) is the one file to share.
  - Double-click and it installs for that user without an admin prompt.
  - It adds Start-menu and desktop shortcuts, opens the app, and shows a normal uninstaller in Settings > Apps.
  - Nobody needs Python: it's bundled. Nobody runs a .bat.
- **WebView2 included:** if a PC lacks the WebView2 runtime the app draws with (some older Windows 10 installs), the installer installs it silently first.
- **Tesseract on demand:** turning on Text Reader without Tesseract asks "Install Tesseract?" and installs it (one Windows permission prompt). It uses winget first and falls back to the official GitHub installer.
- **Pack libraries** (numpy, OpenCV) still download by themselves when a pack is turned on.
- **Your macros survive** updates and uninstalls (`data\` is kept).
- **Smaller:** the app folder went from 44.5 to 36.3 MB by dropping image formats it never uses (AVIF, WebP, color management).
- **Fewer antivirus false positives:**
  - Folder build instead of one-file, no UPX compression.
  - The exe has full version info (name, publisher, version).
  - `tools\release.ps1` code-signs automatically once you have a certificate, and runs a Windows Defender scan on every build (this one: no threats).
- **Fix:** the packaged app couldn't load the Workflow or Text Reader pack (v2.3), because the builder never saw `core/flow.py`. It's now bundled explicitly, and every pack was tested inside the installed exe.
- The version shows at the bottom of Settings.

Build it: `powershell -ExecutionPolicy Bypass -File tools\release.ps1` (needs Inno Setup: `winget install JRSoftware.InnoSetup`).

---

## v2.3: Text Reader, Repeat, smarter conditions
![v2.3](reports/v2.3.jpg)
![If variable](reports/v2.3-if.jpg)

**Fixes**
- **Keep on top crashed the app.** Two causes, both fixed:
  - Pin changed the window from a background thread. It now uses a direct Windows call.
  - My native REC pill had set argument types on Windows functions that pywebview shares with it, which broke pywebview's own window calls, including dragging the title bar. Our modules now use private handles.
- **Drag-selecting text inside a step dragged the whole step.** Rows now only drag when you grab the row itself.
- **Play and Stop are one button.** It shows Play, turns into Stop while a macro runs, and the kbd hint follows.

**New: Text Reader (OCR) pack**, using the free Tesseract engine directly with no Python wrapper:
- **Find text**, with snipe: click, double click, right click, move the cursor or drag to the text, with an offset. It saves `{found_x}`, `{found_y}` and `{found_text}`.
- **Wait for text** to appear or disappear.
- **If text on screen**.
- **Read text into variable**.
- Matching is "contains" (multi-word phrases work) or "exact". Dark backgrounds are inverted and small text is upscaled before reading.
- If Tesseract isn't installed, turning the pack on explains how to install it (`winget install UB-Mannheim.TesseractOCR`).

**New: Repeat steps** (free, Flow):
- Runs steps #start to #end N times (0 = until stopped).
- Placed after the block it repeats it N more times; placed before it runs it exactly N times and then skips past it.
- When added, it defaults to the selected steps.

**If variable, simpler but more complete**
- Plain-words checks: is, is not, is more than / less than / at least / at most, contains, doesn't contain, starts with, ends with, is empty, is not empty, is a number. Numbers compare as numbers and text ignores case.
- **If yes / If no** each choose: continue, skip next step, go to label or stop macro. The label box only appears when you pick "go to label", and the value box hides for checks that don't need one.
- If color, If image and If text use the same model. Old steps keep working.

**Detectors: search speed and search area**
- Every detector has a **Search speed** of eco, normal, fast or max. Higher checks more often (reacts faster, uses more CPU).
  - Eco also matches images at half resolution.
  - For OCR, higher reads at a larger scale, which is more accurate.
- **Search area**: click two corners and only that part of the screen is searched. On a full-HD screen OCR takes about 1.4 to 2.2 s; a small area is a fraction of that.

**Tests:** repeat in both positions, branches, every If check, eco image search, OCR phrase / exact / missing (82 checks).

---

## v2.2: Choose what a recording listens to
![v2.2](reports/v2.2.jpg)

- **Record options button** next to Record (the sliders icon). It opens a panel with three switches: **Key presses**, **Mouse clicks** (clicks, drags, scrolling) and **Mouse movement**, plus the countdown.
- The listeners skip what's off while recording, so the live event count and the pill only show what will be kept.
- Mouse movement with clicks off records just the cursor path. Turning everything off shows a warning instead of starting an empty recording.
- A small gold dot on the button means the choice differs from the default (keys and clicks on, movement off).
- These replace the old Everything / Mouse / Keyboard choice. An old "Keyboard only" or "Mouse only" setting carries over.
- **Fix:** the panel showed a stray "null" line.

**Tests:** each switch on its own (70 checks).

---

## v2.1: Keys that land, a calmer UI, and a light theme
![v2.1](reports/v2.1.jpg)

**Fixes from your first real test**
- **Recorded keystrokes didn't press.** When you clicked Play, the macro app itself had keyboard focus, so every key went into it. Clicks worked only because they target screen positions. Play now hides the window first, which gives focus back to the app you were using, and brings it back when the macro ends. Hotkey and trigger runs never touch the window. This can be turned off in Settings, Playback.
- **Keys are sent as hardware scan codes** through `SendInput` by default, the lowest level a normal program can reach. Games that read raw input (Roblox and most shooters) treat these like a real keyboard.
- The app name shows as plain "Wheretago's Macros" (the gray "'s" is gone).
- The speed option shows as "0.5×" instead of the broken "½×" glyph.

**Swappable engine** (Settings, Engine)
- Input method: SendInput scan codes (default), keybd_event / mouse_event (what win32api exposes), pynput, or pyautogui (downloads on first use).
- Screen reading for Vision: GDI GetPixel / BitBlt into a numpy array (default), Pillow ImageGrab, pyautogui, or DXGI Desktop Duplication through dxcam. DXGI is the only one that sees fullscreen DirectX games.

**Compact UI, same features**
- Record, Play and Stop sit next to the macro name. Hotkey, playback (speed, repeat, start delay, follow windows, humanize) and triggers are three chips that open small panels.
- Right-click a macro to rename, duplicate, move to a folder, export or delete it. Double-click or F2 renames.
- Right-click a step (or use its ⋯ button) to play from it, test it, copy, duplicate, disable or delete it.
- One searchable **Add step** menu replaces the row of add buttons.
- The step you click stays clearly highlighted while you edit it.
- Every emoji and symbol icon is now a drawn stroke icon.

**New**
- **Start delay** per macro (none, 1, 3, 5 or 10 s). Stop cancels it during the countdown.
- **"Recording in 3...2...1"**: the countdown is on by default and shown big at the top of the screen. Pressing F9 again cancels it.
- **Fullscreen** (borderless) from the title bar or with F11.
- **White & jade theme** next to black & gold, each with 4 accent shades.
- **Golden logo in the taskbar**, also when running from source.

**Lighter**
- The REC / PLAY pill is now drawn with plain Win32 GDI instead of a second web view: about 10 MB less and no extra renderer.
- While the app is minimized it tells WebView2 to drop caches and trims its working set. Task Manager shows about 103 MB open and 54 MB minimized.

**Tests:** focus handling, start delay and cancelling it, hotkey runs leaving the window alone, scan-code mapping, every input backend, screen grab, native overlay (67 checks).

---

## v2.0 — Black & gold, new logo
![v2.0](reports/v2.0.jpg)

- **New logo** in the title bar, drawn in gold from `ui/logo.svg`. The exe and taskbar icon are regenerated from it (`tools/make_icon.py`).
- **Black/gold palette:** warm near-black surfaces, cream text, gold for play and active states, and selection highlights in gold.
- **Accent choices** now fit the theme: Gold (default), Champagne, Amber, Bronze, Rose, Platinum. The overlay pill matches.
- **Fix:** the "All steps" menu showed `[object HTMLButtonElement]` instead of step names, and it now scrolls instead of running off the window.

---

## v1.9 — Cleaner recordings
![v1.9](reports/v1.9.jpg)

- **Cap long pauses:** Off / 500 ms / 1 s / 2 s. Pauses where you stopped to think get shortened automatically when the recording finishes.
- **Record only:** Everything / Mouse / Keyboard. The time taken by dropped steps carries over into the next kept step, so the timing stays right.

**Tests:** wait capping and both filters, including timing carry-over (67 checks).

---

## v1.8 — First-run experience
![v1.8](reports/v1.8.jpg)
![help](reports/v1.8-help.jpg)

- **Starter templates** in every empty macro: Click loop, Copy → paste, Drag & drop, Hold a key. One click fills in the steps and names the macro, and the editor opens on the step to adjust (⌖ Pick sets positions).
- **Shortcuts & tips panel** (the **?** in the title bar). It lists every shortcut using your actual hotkeys, plus quick tips.

---

## v1.7 — Copy, paste & timing tools
![v1.7](reports/v1.7.jpg)

- **Ctrl+C / Ctrl+X / Ctrl+V for steps.** Copy the selection (or the open step), switch to another macro, and paste. Pasted steps go after the open/selected step, or at the end, and arrive selected. The clipboard survives restarts.
- **Scale waits** on a selection: ×½ (speed up a sloppy recording), ×2, or 0 (remove pauses).

---

## v1.6 — Reliability pass
![v1.6](reports/v1.6.jpg)

I reviewed the hotkey engine for real-world failure modes and fixed three:
- **Stuck modifiers:** after Win+L, Ctrl+Alt+Del or a UAC prompt, Windows never sends the key-release event. The app then thought Win was still held, so every hotkey quietly stopped working until you pressed Win again. Modifier state is now checked against the physical keyboard on every hotkey.
- **Lost key releases:** a missed release blocked that hotkey forever, because it looked like auto-repeat. Repeat detection now expires after 0.6 s.
- **Two copies running:** opening the app twice installed two sets of hooks, so every hotkey fired twice. Now only one instance can run; opening it again brings the existing window to the front.

**Tests:** a stale Win and an old lost release no longer block Ctrl+hotkey (64 checks). The single instance was verified live: the second launch exits by itself.

---

## v1.5 — Organized library
![v1.5](reports/v1.5.jpg)

- **Folders:** click the 📁 chip under a macro's name to file it, with autocomplete from existing folders. The sidebar groups macros into collapsible folders, and collapsed folders are remembered. Search matches folder names too.
- **Run stats:** "ran 131× · last 3 h ago · 2 failed" under each macro name, updated live.
  - The engine owns the stats, so an editor save can't wipe them.
  - Test-step runs aren't counted.

**Tests:** stats counted, test-step excluded, and stats survive UI saves (63 checks).

---

## v1.4 — Safety & personalisation
![v1.4](reports/v1.4.jpg)

- **Corner fail-safe** (on by default): physically push the mouse into the top-left corner and any running macro stops instantly.
  - The macro's own cursor moves never trigger it, even if a step moves to (0, 0). The mouse controller records where it last put the cursor, so the app can tell your hand from the macro.
  - This matters because on Windows a program's own cursor jumps don't carry the "injected" flag that would normally tell them apart.
- **Accent colors:** lime, sky, violet, amber, coral, mint. The whole UI follows, including selection, active pills and hotkey badges.
- **Window position and size are remembered** between launches. If the saved spot is off-screen (e.g. a monitor was unplugged), it falls back to centered.

**Tests:** the macro's own move to the corner doesn't trip the fail-safe, and a real corner move stops playback (61 checks).

---

## v1.3 — Variables & text templates
![v1.3](reports/v1.3.jpg)

**Workflow Pack additions**
- **Set variable:** set a value, add to a number, or read the clipboard into a variable.
- **If variable:** `== != > < >= <= contains`, then jump to one label or another. Numbers compare as numbers and text compares as text, case-insensitive for *contains*.
- Variables last for the whole playback, across repeats.

**Text templates** work in *Type text*, *Set clipboard* and variable values:
- `{name}` inserts a variable.
- `{loop}` is the current repeat number.
- `{date}` / `{time}`, or a custom format such as `{time:%H:%M}`.
- `{random:1-6}` is a random number.
- Unknown `{things}` are typed exactly as written, so normal braces are safe.
- The engine helper is `ctx.expand()`, which any DLC can use.

**Example (in the screenshot):** a variable-driven loop that types "Note #1 · 2026-11-20 10:15 · roll 4", up to #10.

**Tests:** template expansion, random bounds, a 4-step variable loop, and numeric/text comparison (57 checks).

---

## v1.2 — Triggers Pack DLC
![v1.2](reports/v1.2.jpg)

**New DLC: Triggers Pack.** Macros start by themselves.
- **At a time:** HH:MM on every day, weekdays or weekends. Fires once per day.
- **Every N minutes:** the first run is N minutes after the trigger is switched on.
- **When a window appears:** by part of the title. It can ignore windows that are already open, and it re-arms once the window closes.
- **When I'm idle:** after N minutes with no keyboard or mouse input (anti-AFK). It fires once and re-arms when you're back.
- Each macro can have several triggers, each with its own on/off switch. The pill shows how many are active.
- Triggers never interrupt a macro that's already running or a recording in progress. A toast says which trigger started what.
- **Pause all triggers** in Settings.

**Engine:** DLCs can now register **trigger types** (`registry.add_trigger`) as well as steps. A 1-second background service runs the checks and reloads only when macros change.

**Tests:** time-of-day (once per day, day filter), interval arming and re-arming, window edge detection, idle re-arm, and the service skipping disabled triggers (53 checks).

---

## v1.1 — Debugging tools
![v1.1](reports/v1.1.jpg)

- **▶ Play from here** on every step. On a repeating macro the first run starts at that step and later runs start from the top. The wait before the starting step is skipped.
- **▶ Test step** in the editor runs just that one step immediately, to check that a click lands or a window is found.
- **Step notes:** write what a step is for; the note shows under its name.
- **Errors point at the step:** a failing step is highlighted in red and scrolled into view, and the message says "Step 3: No window matching 'Notepad'". This works inside nested runs too.

**Tests:** play-from index on the first loop only, and the failing-step index (44 checks).

---

## v1.0 — Packaged app
![v1.0](reports/v1.0.jpg)

**A real Windows app:** `tools\build.ps1` produces `dist\WheretagoMacro\WheretagoMacro.exe`, a 44 MB folder that needs no Python, with its own icon.
- User data (`data/`), DLC packs (`dlc/`) and downloaded libraries (`libs/`) live next to the exe, so you can drop new DLCs in.
- **On-demand DLC downloads work inside the exe.** The bundled pip installs into `libs/`. Getting there took three fixes:
  - pip's distlib needed a resource finder for the frozen loader;
  - OpenCV's stable-ABI build needed `python3.dll`;
  - pip's logging setup was silencing ours.
- `WheretagoMacro.exe --install-dlc vision` pre-installs a pack's libraries without opening the UI.

**Lighter with DLCs on**
- Vision now imports OpenCV only the first time an image step runs.
- With all four packs enabled, the exe went from **540 MB to 161 MB**, about the same as the bare app.

**Reliability:** errors go to `data/app.log` (DLC installs, playback failures), and pip writes `data/pip.log`.

**Verified on the exe:** launch, all four DLCs enabled through the UI, Vision's numpy + OpenCV downloaded and loaded, memory measured.

---

## v0.9 — Window-anchored clicks
![v0.9](reports/v0.9.jpg)

**Clicks follow their window.** This fixes the most common reason macros break: the window you recorded in has moved.
- While recording, every click and drag remembers the window it landed in: title, app (exe) and position.
- On playback the app finds that window again and shifts the click, drag start/end and recorded path by however far it moved. It matches by app + exact title, then app + similar title (e.g. a different document in the same app), then title alone.
- If the window is gone, the step uses its original screen position.
- **⚓ badge** on anchored steps shows the app name. The editor shows the full window title and has an **Unanchor** button.
- **⌖ Pick** now anchors the point to the window you picked in.
- **Anchor** toggle per macro (on by default).

**UI**
- The transport bar fits again on a 1200px window.
- Hotkey hints show on wide windows and move into the button tooltips on narrow ones.

**Tests:** a real Tk window was identified, moved by +320/+130, found again, and the clicks shifted exactly; a closed window leaves coordinates unchanged (37 checks total).

---

## v0.8 — Recording quality of life
![v0.8](reports/v0.8.jpg)
![overlay](reports/v0.8-overlay.jpg)

**Floating status pill:** a small always-on-top indicator at the top of the screen.
- While recording it shows a REC timer, the live event count and the stop hotkey. The main window can stay hidden, and you still know it's recording.
- While playing it shows the macro name, the current step / loop and the stop key.
- It never takes focus, and clicks on it are never recorded.

**Recorder upgrades**
- **Countdown before recording:** Off / 3s / 5s, to get into position. Shown in the pill.
- **Insert at position:** if a step is open or selected, the new recording goes in right after it instead of at the end. Recorded steps arrive selected, so you can adjust them all at once. Ctrl+Z undoes.
- **Simplify key presses** (optional): a quick down+up becomes one "Key press" step. Held modifiers stay as down/up, e.g. Ctrl down → C press → Ctrl up.

**Settings:** new toggles for the pill, key-press simplification and the countdown.

**Fixes:** closing the main window also closes the pill window, so no stray process is left running.

**Tests:** key-tap merging (including held modifiers) and that clicks on the pill are ignored.

---

## v0.7 — Vision Pack DLC
![v0.7](reports/v0.7.jpg)

**New DLC: Vision Pack.** Macros can now react to what's on screen.
- **Wait for color:** wait until a pixel matches a color (or stops matching), with tolerance, a timeout and stop/continue.
- **If color:** branch to one label if the pixel matches and another if it doesn't.
- **Find image:** find a captured image anywhere on screen (OpenCV template matching, adjustable match %). Then click, double-click, right-click or move to it, with an offset. Waits up to N ms.
- **If image on screen:** branch on whether the image is visible.
- **⌖ Pick** grabs a pixel's position *and* its color in one click. **⬚ Capture** saves a screen region as a template (click two corners) and shows a thumbnail.

**DLC dependencies (keeps the base app light)**
- A DLC can list pip packages in `dlc.json → "requires"`. They download **only when you enable that pack**.
- The DLC drawer shows what will be downloaded and an "Installing…" state, and reports any errors.
- The base app still needs only `pywebview` and `pynput`. OpenCV/numpy come only with Vision.

**Polish:** repeat counts of 0 show as ∞ in step summaries.

**Tests:** image found at the exact center on a synthetic screen, a missing image is rejected, color tolerance, and dependency detection (29 checks).
Known limit: a normal screen grab comes back blank in this remote session, so live image search was tested on synthetic screens only.

---

## v0.6 — Workflow Pack DLC
![v0.6](reports/v0.6.jpg)

**New DLC: Workflow Pack**
- **Label + Go to label:** loops inside a macro. "Go to label ×4" repeats the block 4 more times, and 0 means forever. Counters reset on each outer repeat.
- **Run macro:** use another macro as a building block, N times. Pick it from a dropdown. Nesting stops at 8 levels, so a macro that calls itself can't hang the app.
- **Open app / file / link:** anything Windows can open (`notepad.exe`, a document, `https://…`, `%USERPROFILE%` paths).
- **Focus window** / **Wait for window** (appears or closes) by part of the title, with a timeout and a choice of stop or continue if it isn't found.
- **Set clipboard,** with optional auto-paste. Full Unicode.
- **Random wait** (min–max) and **Stop macro**.

**Core engine**
- The player supports jumps, nested runs and clean stops, through a reusable `ctx.run_steps()` that any DLC can call.
- New field type: `macro` (a picker of your other macros).

**Tests:** labels/loops, stop, nesting, recursion guard, and counter reset (23 checks, all passing). Clipboard round-trip and window finding were checked live.

---

## v0.5 — Gaming Pack DLC
![v0.5](reports/v0.5.jpg)

**New DLC: Gaming Pack** (off by default; turn it on under DLC packs)
- **Auto clicker:** set clicks per second, button, at the cursor or a fixed point. It runs N times, for N seconds, or until you stop it, with rate jitter.
- **Key spam:** presses per second with the same run limits and jitter.
- **Hold key for:** hold W for 1.5 s and similar, for movement.
- **Key combo:** e.g. `q w e r` with a set gap and hold time.
- **Game key (scan code):** press or release a raw key.
- Every Gaming Pack key goes out as a **hardware scan code** through SendInput. That means DirectInput/raw-input games register it, which many games won't do for normal virtual-key presses.

**Core improvements (free for everyone)**
- 1 ms timer resolution during playback, so fast click and key rates hit their targets. Measured: 20/s → 20, 50/s → 49, 100/s → 96. Counts are exact.
- The rate math subtracts the press time, so the rate is the real rate.
- Cleanup hooks let DLCs register "release on stop", so a game key can never get stuck down.

**Tests:** spam-rate accuracy and combo key counts, using the harmless F24 key.

---

## v0.4 — Lighter & faster editing
![v0.4](reports/v0.4.jpg)

**35% less memory:** private memory went from **231 MB to 151 MB** and from 8 processes to 7.
- WebView2 now starts with lean flags: software rendering, no GPU process, one renderer, and no background networking, sync, SmartScreen or translate.
- The plain 2D UI looks identical.
- `tools/memory.ps1` measures real private memory for the app and all its WebView2 children.

**Multi-select editing**
- Ctrl+click picks single steps, Shift+click picks a range, Ctrl+A selects all.
- A floating action bar can set the wait on all selected steps at once, enable/disable, duplicate the block, or delete.
- New shortcuts:
  - **Delete:** removes the selection.
  - **Esc:** clears it.
  - **Ctrl+D:** duplicates the open step.
  - **Ctrl+N:** new macro.

---

## v0.3 — Humanize
![v0.3](reports/v0.3.jpg)

**Humanize playback** (per macro, off by default): each run comes out slightly different, so it doesn't look like a bot.
- **Timing variance** (0–50%): random waits, move/drag durations and key hold times.
- **Position variance** (0–20px): click, move and drag points land in a natural spread around the target (Gaussian, capped at the radius).
- **Curved mouse paths:** moves and drags follow a random arc instead of a ruler-straight line. Recorded paths stay untouched.

**UI**
- Humanize pill and popover in the transport bar. The pill glows when it's on and shows the variance.
- Tighter transport bar, larger default window (1200×740), and hotkey hints hide on narrow windows.

**Fixes & internals**
- Repaired a Unicode-garbling problem from editing files through PowerShell 5. Source files are now kept clean UTF-8.
- Tests: Humanize bounds, variance, and that the original step is never mutated.
- `tools/relaunch.ps1`: dev script that restarts the app and can script a UI state for screenshots.

---

## v0.2 — Hotkeys & macro library
![v0.2](reports/v0.2.jpg)

**Per-macro hotkeys**
- Any macro can get its own global hotkey, including combos like Ctrl+1 or Ctrl+Shift+F5. They work from any app.
- Three trigger modes:
  - **Toggle:** press to start, press again to stop.
  - **Hold:** loops while you hold the key and stops the moment you let go (made for games).
  - **Restart:** each press starts it over.
- Hotkey conflicts are caught, whether with another macro or with the global hotkeys.
- Global Record/Play/Stop hotkeys can now be combos too.
- Hotkey keys are never recorded into macros.

**Macro library**
- Search box, plus duplicate / export / delete on hover. Delete needs a second click to confirm.
- Import and export `.wmacro` files to share macros.
- The sidebar shows each macro's hotkey and which macro is currently playing.
- The app reopens the last macro you used.

**Fixes & internals**
- JSON files saved with a BOM (byte-order mark) by other tools now load. Before, those macros silently disappeared.
- `tools/test_core.py`: headless regression tests (recorder, hotkey triggers, modes, library).

---

## v0.1 — Foundation
![v0.1](reports/v0.1.jpg)

**Engine**
- Python engine + WebView2 UI through `pywebview`. There's no Electron and no build step.
- Global hotkeys: F9 to record, F10 to play, Esc to stop.
- Smart recorder: clicks, double clicks, drags with a simplified real path, merged scrolls, key down/up. Holding a key doesn't create repeat steps, and the app's own playback is never recorded.
- Playback runs in the background with ½×–4× speed and repeat (∞ allowed). Any key or button the macro was holding is always released when it stops.

**Steps:** Click, Move to, Click & drag to, Mouse down/up, Scroll, Key down, Key up, Key press, Wait.

**Editor:** inline step editors, drag to reorder, enable/disable, duplicate, delete, undo (Ctrl+Z), and "⌖ Pick" to set a point by clicking anywhere on screen.

**DLC system:** packs in `dlc/` load only when enabled. Included: *Text Typer*.
