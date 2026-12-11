"use strict";
const $ = (s, el = document) => el.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
};

const S = { trigTypes: [], types: {}, typeList: [], settings: {}, macros: [], dlc: [], macro: null, open: -1, now: -1, undo: [], sel: new Set(), anchor: null };
let api;

/* ---------------- keys ---------------- */
const CODE_MAP = {
  Space: "space", Enter: "enter", NumpadEnter: "enter", Escape: "esc", Tab: "tab", Backspace: "backspace",
  Delete: "delete", Insert: "insert", Home: "home", End: "end", PageUp: "page_up", PageDown: "page_down",
  ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", CapsLock: "caps_lock",
  ShiftLeft: "shift", ShiftRight: "shift_r", ControlLeft: "ctrl_l", ControlRight: "ctrl_r",
  AltLeft: "alt_l", AltRight: "alt_gr", MetaLeft: "cmd", MetaRight: "cmd_r", ContextMenu: "menu",
  PrintScreen: "print_screen", ScrollLock: "scroll_lock", Pause: "pause", NumLock: "num_lock",
};
function codeToKey(e) {
  if (CODE_MAP[e.code]) return CODE_MAP[e.code];
  let m;
  if ((m = e.code.match(/^Key([A-Z])$/))) return m[1].toLowerCase();
  if ((m = e.code.match(/^Digit(\d)$/))) return m[1];
  if ((m = e.code.match(/^F(\d+)$/))) return +m[1] > 20 ? "vk:" + (111 + +m[1]) : "f" + m[1];
  if (!e.code || e.key === "Unidentified") return "vk:" + e.keyCode;   // e.g. a gaming keyboard's macro key
  if ((m = e.code.match(/^Numpad(\d)$/))) return "vk:" + (96 + +m[1]);
  return e.key.length === 1 ? e.key : e.key.toLowerCase();
}
const KEY_NAMES = { ctrl_l: "Ctrl", ctrl_r: "Right Ctrl", ctrl: "Ctrl", shift: "Shift", shift_r: "Right Shift", shift_l: "Shift",
  alt_l: "Alt", alt_r: "Right Alt", alt_gr: "AltGr", alt: "Alt", cmd: "Win", cmd_r: "Right Win", esc: "Esc", enter: "Enter",
  space: "Space", backspace: "Backspace", tab: "Tab", caps_lock: "Caps", page_up: "PgUp", page_down: "PgDn",
  up: "Up", down: "Down", left: "Left", right: "Right", delete: "Del", insert: "Ins", print_screen: "PrtSc", menu: "Menu",
  mouse4: "Mouse 4 (back)", mouse5: "Mouse 5 (forward)" };
function keyLabel(k) {
  if (!k) return "None";
  if (KEY_NAMES[k]) return KEY_NAMES[k];
  if (/^f\d+$/.test(k)) return k.toUpperCase();
  if (k.startsWith("vk:")) { const v = +k.slice(3); return v >= 96 && v <= 105 ? "Num " + (v - 96) : v >= 132 && v <= 135 ? "F" + (v - 111) : "VK " + v; }
  return k.length === 1 ? k.toUpperCase() : k;
}
const MOD_OF = { ctrl_l: "ctrl", ctrl_r: "ctrl", shift: "shift", shift_r: "shift", alt_l: "alt", alt_gr: "alt", cmd: "win", cmd_r: "win" };
const MOD_LABEL = { ctrl: "Ctrl", alt: "Alt", shift: "Shift", win: "Win" };
const comboLabel = c => !c ? "None" : c.split("+").map(p => MOD_LABEL[p] || keyLabel(p)).join(" + ");

function comboBox(value, onSet, { placeholder = "Set hotkey", clearable = false } = {}) {
  const wrap = h("span", { class: "hk-wrap" });
  const b = h("button", { class: "box keybox" + (value ? "" : " unset") }, value ? comboLabel(value) : placeholder);
  b.onclick = e => {
    e.stopPropagation();
    b.classList.add("listening"); b.textContent = "Press keys or a mouse side button...";
    const mods = new Set(), order = ["ctrl", "alt", "shift", "win"];
    const show = () => (b.textContent = [...order.filter(m => mods.has(m)).map(m => MOD_LABEL[m]), "..."].join(" + "));
    const down = e => {
      e.preventDefault(); e.stopPropagation();
      const k = codeToKey(e);
      if (MOD_OF[k]) { mods.add(MOD_OF[k]); return show(); }
      finish([...order.filter(m => mods.has(m)), k].join("+"));
    };
    const up = e => { const m = MOD_OF[codeToKey(e)]; if (m) { mods.delete(m); mods.size ? show() : (b.textContent = "Press keys..."); } };
    const side = e => { if (e.button === 3 || e.button === 4) { e.preventDefault(); e.stopPropagation(); finish([...order.filter(m => mods.has(m)), e.button === 3 ? "mouse4" : "mouse5"].join("+")); } };
    const finish = combo => {
      window.removeEventListener("keydown", down, true); window.removeEventListener("keyup", up, true); window.removeEventListener("mousedown", side, true);
      b.classList.remove("listening", "unset"); b.textContent = comboLabel(combo); onSet(combo, b);
    };
    window.addEventListener("keydown", down, true); window.addEventListener("keyup", up, true); window.addEventListener("mousedown", side, true);
  };
  wrap.append(b);
  if (clearable && value) wrap.append(h("button", { class: "clear", title: "Remove hotkey", onclick: e => { e.stopPropagation(); onSet(null, b); } }, ic("x")));
  return wrap;
}
function keyBox(value, onSet) {
  const b = h("button", { class: "box keybox", onclick: () => {
    b.classList.add("listening"); b.textContent = "Press a key...";
    const fn = e => {
      e.preventDefault(); e.stopPropagation();
      window.removeEventListener("keydown", fn, true);
      const k = codeToKey(e); b.classList.remove("listening"); b.textContent = keyLabel(k); onSet(k);
    };
    window.addEventListener("keydown", fn, true);
  } }, keyLabel(value));
  return b;
}

/* ---------------- theme ---------------- */
/* Presets: base (dark/light rules), background, text, accent. Space and Jade keep their tuned colours and
   the pig logos; every other theme (custom too) derives its panels and lines from bg + text, with the mono logo. */
const THEMES = {
  space: { name: "Space & purple", base: "dark", accent: "#8A5CFF", mark: "pig-dark.svg", tuned: true },
  jade: { name: "White & jade", base: "light", accent: "#0F6B4A", mark: "pig-light.svg", tuned: true },
  redline: { name: "Black & red", base: "dark", bg: "#0A0A0B", text: "#F2F2F2", accent: "#E5242B" },
  cherry: { name: "Cherry", base: "dark", bg: "#16070C", text: "#FBEFF2", accent: "#E8436B" },
  gold: { name: "Black & gold", base: "dark", bg: "#0A0908", text: "#F3EEE3", accent: "#E6C068" },
  ocean: { name: "Deep ocean", base: "dark", bg: "#07101A", text: "#E8F1FA", accent: "#2FA8FF" },
  forest: { name: "Forest", base: "dark", bg: "#08110C", text: "#EAF4EE", accent: "#3DDC84" },
  ember: { name: "Ember", base: "dark", bg: "#120B06", text: "#FBF1E8", accent: "#FF8A1F" },
  mono: { name: "Paper & ink", base: "light", bg: "#FFFFFF", text: "#111114", accent: "#111114" },
  sakura: { name: "Sakura", base: "light", bg: "#FFF8FA", text: "#2A1A20", accent: "#D6336C" },
  sky: { name: "Sky", base: "light", bg: "#F7FBFF", text: "#0F1E2E", accent: "#1F7AE0" },
};
const OLD_THEME = { dark: "redline", light: "jade" };   // settings from before v3.1 ("dark" was the default: now Black & red)
function themeDef() {
  const id = OLD_THEME[S.settings.theme] || S.settings.theme;
  if (id === "custom") return { name: "Custom", ...(S.settings.custom_theme || { base: "dark", bg: "#101014", text: "#F2F2F2", accent: "#8A5CFF" }) };
  return THEMES[id] || THEMES.redline;
}
function themeName() { return themeDef().base; }   // "dark" / "light": which base rules apply
const hexRgb = c => { const n = parseInt(c.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
const inkFor = c => { const [r, g, b] = hexRgb(c); return (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#0B0A12" : "#FFFFFF"; };
const VARS = ["--bg", "--panel", "--raise", "--hover", "--line", "--line-2", "--text", "--dim", "--mute", "--accent", "--accent-ink", "--sel", "--mark", "--mark-bg", "--mark-ring", "--scrim"];
function applyTheme() {
  const t = themeDef(), r = document.documentElement, set = (k, v) => r.style.setProperty(k, v);
  r.dataset.theme = t.base;
  VARS.forEach(k => r.style.removeProperty(k));
  if (!t.tuned) {
    const mix = (pct, a = t.text, b = t.bg) => `color-mix(in srgb, ${a} ${pct}%, ${b})`;
    const light = t.base === "light";
    set("--bg", t.bg); set("--panel", mix(light ? 3 : 3)); set("--raise", light ? t.bg : mix(6)); set("--hover", mix(light ? 7 : 10));
    set("--line", mix(light ? 10 : 13)); set("--line-2", mix(light ? 18 : 20)); set("--text", t.text);
    set("--dim", mix(65)); set("--mute", mix(42)); set("--scrim", `color-mix(in srgb, ${t.bg} 66%, transparent)`);
    set("--mark", "url(logo-mono.svg)");
    set("--mark-bg", "#FFFFFF");   // the mono logo sits in a white circle so it never melts into a dark background
    if (light) set("--mark-ring", mix(25));
  }
  set("--accent", t.accent); set("--accent-ink", inkFor(t.accent)); set("--sel", hexRgb(t.accent).join(","));
}
async function setTheme(id, custom) {
  const patch = { theme: id, ...(custom ? { custom_theme: custom } : {}) };
  S.settings = { ...S.settings, ...patch };
  const t = themeDef();
  S.settings = (await api.save_settings({ ...patch, theme_base: t.base, theme_bg: t.bg || null, accent_hex: t.accent })) || S.settings;
  applyTheme();
}

/* ---------------- helpers ---------------- */
function toast(msg, err) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.className = "toast" + (err ? " err" : "")), 2800);
}
function setStatus(mode, text) {
  const s = $("#status"); s.className = "status " + (mode || ""); $("span", s).textContent = text;
  $("#btnRec").classList.toggle("live", mode === "rec");
  $("#btnRec span").textContent = mode === "rec" ? "Stop" : "Record";
  const pb = $("#btnPlay"), busy = mode === "play";
  pb.disabled = mode === "rec";
  pb.classList.toggle("stopping", busy);
  $("span", pb).textContent = busy ? "Stop" : "Play";
  $("kbd", pb).textContent = comboLabel(S.settings.hotkeys?.[busy ? "stop" : "play"]);
}
let saveT, savePending = null;   // the macro object a debounced save is waiting to write
function flushSave() {   // write a pending edit now (before switching macros, it was lost when the switch came within 250 ms)
  clearTimeout(saveT);
  const m = savePending; savePending = null;
  return m ? api.save_macro(m) : Promise.resolve();
}
const snap = () => JSON.stringify({ steps: S.macro.steps, graph: S.macro.graph });
function unsnap(j) {
  const o = JSON.parse(j); S.macro.steps = o.steps || []; S.simple = null; if (o.graph) S.macro.graph = o.graph; else delete S.macro.graph;
  if (S.inner) { const n = S.macro.graph && gNode(S.inner); if (n) S.macro.steps = n.steps ||= []; else S.inner = null; }
}
const refresh = () => (nodeView() ? renderGraph() : renderSteps());
function save(pushUndo = true) {
  if (!S.macro) return;
  if (S.inner) { const n = gNode(S.inner); if (n) n.steps = S.macro.steps; }   // editing a Step list block's own steps
  else if (S.macro.graph && !nodeView()) syncSimple();   // list edits on a node macro -> its wires
  // undo keeps the state from BEFORE this edit (S.last), so one Ctrl+Z undoes one edit
  const now = snap();
  if (pushUndo && S.last && S.last !== now) { S.undo.push(S.last); if (S.undo.length > 80) S.undo.shift(); }
  S.last = now;
  clearTimeout(saveT);
  savePending = S.macro;
  saveT = setTimeout(async () => { await flushSave(); S.macros = await api.list_macros(); renderList(); }, 250);
  renderMeta();
}
function defaults(type) {
  const t = S.types[type], step = { type, delay: 100 };
  for (const f of t.fields) {
    if (f.type === "point" || f.type === "pixel") f.keys.forEach(k => k !== "color" && (step[k] = null));   // empty = where the mouse is
    if (f.type === "point") continue;
    if (f.key) step[f.key] = structuredClone(f.default);
  }
  return smartDefaults(step);
}
/* Defaults that know the macro: the variable you used last, the key still held down, the window you came from... */
function smartDefaults(step) {
  const all = S.macro ? [...(S.macro.graph ? S.macro.graph.nodes : S.macro.steps)] : [];
  const lastOf = (types, key) => [...all].reverse().find(s => types.includes(s.type) && s[key])?.[key];
  const varName = lastOf(["val_var", "var_change", "w_setvar", "w_ifvar", "o_read_text"], "name");
  if (varName && ["val_var", "var_change", "w_setvar", "w_ifvar"].includes(step.type)) step.name = varName;
  if (varName && ["val_compare", "decision"].includes(step.type)) step.a = `{${varName}}`;
  if (step.type === "key_up") {   // the key a Key down left held
    const held = []; for (const s of all) { if (s.type === "key_down") held.push(s.key); if (s.type === "key_up") held.splice(held.lastIndexOf(s.key), 1); }
    if (held.length) step.key = held.at(-1);
  }
  if (step.type === "mouse_up") step.button = lastOf(["mouse_down"], "button") || step.button;
  if (["w_focus", "w_waitwin"].includes(step.type) && S.recentWin) step.title = S.recentWin.slice(0, 40);
  if (step.type === "w_macro" && !step.macro) step.macro = S.macros.find(m => m.id !== S.macro?.id)?.id || "";
  if (step.type === "w_launch" && S.recentExe) step.target = S.recentExe;
  return step;
}
const fmtMs = ms => ms >= 1000 ? (ms / 1000).toFixed(ms % 1000 ? 2 : 0) + "s" : ms + "ms";
const isCore = g => ["Mouse", "Keyboard", "Flow"].includes(g);
const stepIcon = t => ic(t.id);

/* context menu: items = [{icon, label, hint, danger, run}] or "-" */
function ctxMenu(x, y, items) {
  const m = $("#ctx");
  m.replaceChildren(...items.map(it => it === "-" ? h("hr") :
    h("button", { class: it.danger ? "danger" : "", onclick: e => { e.stopPropagation(); m.hidden = true; it.run(); } },
      ic(it.icon), it.label, it.hint ? h("small", {}, it.hint) : null)));
  m.hidden = false;
  const r = m.getBoundingClientRect();
  m.style.left = Math.min(x, innerWidth - r.width - 8) + "px";
  m.style.top = Math.min(y, innerHeight - r.height - 8) + "px";
}
function closePops() {
  $("#ctx").hidden = true;
  document.querySelectorAll(".pop, .menu").forEach(p => (p.hidden = true));
  document.querySelectorAll(".chip-btn.open").forEach(b => b.classList.remove("open"));
}
function togglePop(btn, pop, render) {
  const open = pop.hidden;
  closePops();
  if (open) { render && render(); pop.hidden = false; btn.classList.add("open"); }
}

/* small modal: confirm / prompt */
function modal(title, body, buttons) {
  return new Promise(res => {
    const card = $(".drawer-card");
    card.classList.add("small");
    const done = v => { $("#drawer").hidden = true; card.classList.remove("small"); res(v); };
    $("#drawerTitle").textContent = title;
    $("#drawerBody").replaceChildren(body, h("div", { class: "modal-btns" }, buttons.map(([label, cls, val]) =>
      h("button", { class: "btn " + cls, onclick: () => done(typeof val === "function" ? val() : val) }, label))));
    $("#drawer").hidden = false;
    $("#drawer").onclose = () => done(null);
    modal.cancel = () => done(null);
    const inp = $("input", body); if (inp) { inp.focus(); inp.select(); inp.onkeydown = e => { if (e.key === "Enter") done(inp.value); }; }
  });
}
const confirmBox = (title, text, ok = "Delete") => modal(title, h("p", { style: "color:var(--dim);margin:6px 0 16px" }, text), [["Cancel", "", false], [ok, "danger", true]]);
function promptBox(title, value, placeholder, options = []) {
  const inp = h("input", { class: "modal-in", value: value || "", placeholder, list: "promptList" });
  const body = h("div", {}, inp, h("datalist", { id: "promptList" }, options.map(o => h("option", { value: o }))));
  return modal(title, body, [["Cancel", "", null], ["Save", "primary", () => inp.value]]);
}

/* ---------------- sidebar ---------------- */
function renderList() {
  const list = $("#macroList"); list.replaceChildren();
  const q = $("#search").value.trim().toLowerCase();
  const groups = {};
  for (const m of S.macros) {
    if (q && !(m.name || "").toLowerCase().includes(q) && !(m.group || "").toLowerCase().includes(q)) continue;
    (groups[m.group || ""] ||= []).push(m);
  }
  const names = Object.keys(groups).sort((a, b) => (a === "") - (b === "") || a.localeCompare(b));
  S.collapsed ||= new Set(S.settings.collapsed || []);
  for (const g of names) {
    if (g) list.append(h("button", { class: "grp" + (S.collapsed.has(g) ? " shut" : ""), onclick: () => {
      S.collapsed.has(g) ? S.collapsed.delete(g) : S.collapsed.add(g);
      api.save_settings({ collapsed: [...S.collapsed] }).then(s => (S.settings = s)); renderList();
    } }, ic("chev"), g, h("small", {}, groups[g].length)));
    if (g && S.collapsed.has(g) && !q) continue;
    for (const m of groups[g]) list.append(renderItem(m));
  }
  if (!list.children.length) list.append(h("div", { class: "hint", style: "padding:8px 10px" }, q ? "No matches" : "No macros yet"));
}
function renderItem(m) {
  const el = h("button", { class: "m-item" + (m.group ? " in-grp" : "") + (S.macro && m.id === S.macro.id ? " on" : "") + (S.playingId === m.id ? " playing" : ""),
    onclick: () => openMacro(m.id),
    ondblclick: () => renameInline(m, el),
    oncontextmenu: e => { e.preventDefault(); macroMenu(m, el, e.clientX, e.clientY); } },
  h("span", { class: "nm" }, m.name || "Untitled"),
  m.hotkey ? h("span", { class: "hk" }, comboLabel(m.hotkey)) : null,
  h("span", { class: "ct" }, m.count));
  return el;
}
function macroMenu(m, el, x, y) {
  ctxMenu(x, y, [
    { icon: "pencil", label: "Rename", hint: "F2", run: () => renameInline(m, el) },
    { icon: "copy", label: "Duplicate", run: async () => { const d = await api.duplicate_macro(m.id); S.macros = await api.list_macros(); await openMacro(d.id); } },
    { icon: "folder", label: "Move to folder...", run: () => moveToFolder(m) },
    { icon: "upload", label: "Export .wmacro", run: async () => { if (await api.export_macro(m.id)) toast("Exported"); } },
    "-",
    { icon: "trash", label: "Delete", danger: true, run: () => deleteMacro(m) },
  ]);
}
function renameInline(m, el) {
  const nm = $(".nm", el); if (!nm) return;
  const inp = h("input", { class: "rename", value: m.name || "", spellcheck: "false" });
  const finish = async ok => {
    if (finish.done) return; finish.done = true;
    const v = inp.value.trim();
    if (ok && v && v !== m.name) await patchMacro(m.id, { name: v });
    renderList();
  };
  inp.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); };
  inp.onblur = () => finish(true);
  inp.onclick = e => e.stopPropagation();
  nm.replaceWith(inp); inp.focus(); inp.select();
}
async function moveToFolder(m) {
  const groups = [...new Set(S.macros.map(x => x.group).filter(Boolean))];
  const v = await promptBox("Move to folder", m.group, "Folder name (empty = no folder)", groups);
  if (v == null) return;
  await patchMacro(m.id, { group: v.trim() || undefined });
  renderList();
}
async function patchMacro(id, patch) {
  if (S.macro?.id === id) {   // the open one: change it in place so a pending save can't undo it
    Object.assign(S.macro, patch);
    if (patch.name) $("#macroName").value = patch.name;
    clearTimeout(saveT); savePending = null; await api.save_macro(S.macro); renderMeta();
  } else {
    const full = await api.load_macro(id); Object.assign(full, patch); await api.save_macro(full);
    if (S.macro) await api.set_current(S.macro);
  }
  S.macros = await api.list_macros();
}
async function deleteMacro(m) {
  if (!await confirmBox("Delete macro", `"${m.name}" and its ${m.count} steps will be deleted. This can't be undone.`)) return;
  if (savePending?.id === m.id) { clearTimeout(saveT); savePending = null; }   // a late save would bring it back
  S.macros = await api.delete_macro(m.id);
  if (S.macro?.id === m.id) { S.macros.length ? await openMacro(S.macros[0].id) : await newMacro(); } else renderList();
  toast(`Deleted "${m.name}"`);
}

/* ---------------- header ---------------- */
function renderMeta() {
  const m = S.macro; if (!m) return;
  const list = m.graph ? m.graph.nodes : m.steps;
  const total = list.reduce((a, s) => a + (s.enabled === false ? 0 : (s.delay || 0) + (s.duration || 0)), 0);
  const st = m.stats || {};
  const ago = s => { const d = (Date.now() / 1000 - s); return d < 60 ? "just now" : d < 3600 ? `${Math.floor(d / 60)} min ago` : d < 86400 ? `${Math.floor(d / 3600)} h ago` : `${Math.floor(d / 86400)} d ago`; };
  const folder = h("button", { class: "folder", title: "Move to a folder", onclick: () => moveToFolder({ id: m.id, group: m.group }) }, ic("folder"), m.group || "No folder");
  $("#macroMeta").replaceChildren(folder, m.graph ? `  ·  ${list.length} blocks · ${m.graph.wires.length} wires` : `  ·  ${m.steps.length} steps  ·  ${fmtMs(Math.round(total / (m.speed || 1)))} per run`,
    st.runs ? `  ·  ran ${st.runs}×, last ${ago(st.last)}` + (st.fails ? `, ${st.fails} failed` : "") : "");
}
function renderChips() {
  const m = S.macro;
  // hotkey chip
  const hk = $("#hkBtn");
  hk.classList.toggle("on", !!m.hotkey);
  const modeName = { toggle: "Toggle", hold: "Hold", once: "Restart" }[m.mode || "toggle"];
  $(".lbl", hk).replaceChildren(...(m.hotkey ? [h("b", {}, comboLabel(m.hotkey)), ` · ${modeName}`] : ["No hotkey"]));
  // playback chip
  const pb = $("#pbBtn"), parts = [];
  parts.push(`${m.speed === 0.5 ? "0.5" : m.speed || 1}×`);
  parts.push(+m.loops === 0 ? "repeat forever" : +m.loops > 1 ? `${m.loops} times` : "once");
  if (m.start_delay) parts.push(`${m.start_delay / 1000}s delay`);
  if (m.humanize?.on) parts.push("human");
  if (m.anchor === false) parts.push("fixed positions");
  if (m.focus_guard) parts.push("focus guard");
  $(".lbl", pb).textContent = parts.join(" · ");
  pb.classList.toggle("on", (m.speed || 1) !== 1 || +m.loops !== 1 || !!m.start_delay || !!m.humanize?.on);
  document.querySelectorAll("kbd[data-hk]").forEach(k => (k.textContent = comboLabel(S.settings.hotkeys[k.dataset.hk])));
  $("#btnRec").title = `Record (${comboLabel(S.settings.hotkeys.record)}, works from any app)`;
  $("#btnPlay").title = `Play / stop (${comboLabel(S.settings.hotkeys.play)}; ${comboLabel(S.settings.hotkeys.stop)} always stops)`;
  renderTriggers();
}
function renderHotkeyPop() {
  const m = S.macro, pop = $("#hkPop");
  pop.replaceChildren(
    h("h4", {}, "Hotkey for this macro"),
    comboBox(m.hotkey, async combo => {
      if (combo) {
        const owner = await api.check_hotkey(combo, m.id);
        if (owner) { toast(`${comboLabel(combo)} is already used by ${owner}`, true); return renderHotkeyPop(); }
      }
      m.hotkey = combo; save(false); renderChips(); renderHotkeyPop();
      S.macros = await api.list_macros(); renderList();
      toast(combo ? `${comboLabel(combo)} now plays "${m.name}" from anywhere` : "Hotkey removed");
    }, { clearable: true }),
    h("h4", {}, "When pressed"),
    h("div", { class: "seg full" }, [["toggle", "Toggle"], ["hold", "Hold"], ["once", "Restart"]].map(([v, l]) =>
      h("button", { class: (m.mode || "toggle") === v ? "on" : "", onclick: () => { m.mode = v; save(false); renderChips(); renderHotkeyPop(); } }, l))),
    h("p", { class: "hint" }, { toggle: "Press to start, press again to stop.", hold: "Loops while you hold the key, stops when you let go.",
      once: "Every press starts it over from the top." }[m.mode || "toggle"]));
}
function renderRecPop() {
  const st = S.settings, pop = $("#recPop");
  const set = async patch => { S.settings = await api.save_settings(patch); renderRecPop(); renderRecCfg(); };
  const row = (key, icon, label, note, def) => {
    const on = st[key] ?? def;
    return h("div", { class: "listen-row" + (on ? "" : " off") }, h("span", { class: "chip" }, ic(icon)),
      h("div", {}, label, h("small", {}, note)),
      h("button", { class: "switch" + (on ? " on" : ""), onclick: () => set({ [key]: !on }) }));
  };
  const none = !(st.rec_keys ?? true) && !(st.rec_clicks ?? true) && !st.record_moves;
  pop.replaceChildren(
    h("h4", {}, "Listen to"),
    row("rec_keys", "keyboard", "Key presses", "Every key down and up", true),
    row("rec_clicks", "click", "Mouse clicks", "Clicks, drags and scrolling", true),
    row("record_moves", "move", "Mouse movement", "The path between clicks, and camera turns in games (first person, shift lock)", false),
    none ? h("p", { class: "hint", style: "color:var(--rec)" }, "Nothing is on, so recording won't start.") : "",
    h("h4", {}, "Countdown"),
    h("div", { class: "seg full" }, [[0, "Off"], [3, "3s"], [5, "5s"]].map(([v, l]) =>
      h("button", { class: (st.record_countdown ?? 3) === v ? "on" : "", onclick: () => set({ record_countdown: v }) }, l))),
    h("p", { class: "hint" }, "More recording options are in Settings."));
}
function renderRecCfg() {
  const st = S.settings, custom = !(st.rec_keys ?? true) || !(st.rec_clicks ?? true) || !!st.record_moves;
  const b = $("#recCfg");
  b.classList.toggle("custom", custom);
  const parts = [(st.rec_keys ?? true) && "keys", (st.rec_clicks ?? true) && "clicks", st.record_moves && "movement"].filter(Boolean);
  b.title = "What to record: " + (parts.length ? parts.join(", ") : "nothing");
}
const HZ_DEFAULT = { on: false, timing: 15, position: 3, curve: true };
function renderPlaybackPop() {
  const m = S.macro, pop = $("#pbPop"), hz = (m.humanize ||= { ...HZ_DEFAULT });
  const set = patch => { Object.assign(m, patch); save(false); renderChips(); renderPlaybackPop(); };
  const hzSet = patch => { Object.assign(hz, patch); save(false); renderChips(); renderPlaybackPop(); };
  const inf = +m.loops === 0;
  const loopIn = h("input", { value: inf ? "∞" : m.loops, disabled: inf, onchange: e => set({ loops: Math.max(1, parseInt(e.target.value) || 1) }) });
  pop.replaceChildren(
    h("h4", {}, "Speed"),
    h("div", { class: "seg full" }, [0.5, 1, 2, 4].map(v => h("button", { class: (m.speed || 1) === v ? "on" : "", onclick: () => set({ speed: v }) }, `${v}×`))),
    h("h4", {}, "Repeat"),
    h("div", { class: "loops", style: "width:max-content" },
      h("button", { onclick: () => set({ loops: Math.max(1, (+m.loops || 1) - 1) }) }, "−"), loopIn,
      h("button", { onclick: () => set({ loops: (+m.loops || 0) + 1 }) }, "+"),
      h("button", { class: "inf" + (inf ? " on" : ""), title: "Repeat until stopped", onclick: () => set({ loops: inf ? 1 : 0 }) }, "∞")),
    h("h4", {}, "Start delay"),
    h("div", { class: "seg full" }, [0, 1000, 3000, 5000, 10000].map(v => h("button", { class: (m.start_delay || 0) === v ? "on" : "", onclick: () => set({ start_delay: v }) }, v ? v / 1000 + "s" : "None"))),
    h("div", { class: "set-row", style: "margin-top:8px" }, h("div", {}, "Silent", h("small", {}, "Runs without hiding this window or showing the status pill")),
      h("button", { class: "switch" + (m.silent ? " on" : ""), onclick: () => set({ silent: !m.silent }) })),
    h("div", { class: "set-row" }, h("div", {}, "Follow windows", h("small", {}, "Clicks move with the window they were recorded in")),
      h("button", { class: "switch" + (m.anchor !== false ? " on" : ""), onclick: () => { set({ anchor: m.anchor === false }); renderSteps(); } })),
    h("div", { class: "set-row" }, h("div", {}, "Focus guard", h("small", {}, "Pauses if another app takes focus, carries on when it's back")),
      h("button", { class: "switch" + (m.focus_guard ? " on" : ""), onclick: () => set({ focus_guard: !m.focus_guard }) })),
    h("div", { class: "set-row" }, h("div", {}, "Humanize", h("small", {}, "Every run is slightly different")),
      h("button", { class: "switch" + (hz.on ? " on" : ""), onclick: () => hzSet({ on: !hz.on }) })),
    h("div", { class: "dim-block" + (hz.on ? "" : " off") },
      h("div", { class: "slider" }, h("div", {}, h("span", {}, "Timing variance"), h("b", {}, `±${hz.timing}%`)),
        h("input", { type: "range", min: 0, max: 50, value: hz.timing, oninput: e => { hz.timing = +e.target.value; e.target.previousSibling.lastChild.textContent = `±${hz.timing}%`; save(false); } })),
      h("div", { class: "slider" }, h("div", {}, h("span", {}, "Position variance"), h("b", {}, `±${hz.position}px`)),
        h("input", { type: "range", min: 0, max: 20, value: hz.position, oninput: e => { hz.position = +e.target.value; e.target.previousSibling.lastChild.textContent = `±${hz.position}px`; save(false); } })),
      h("div", { class: "set-row" }, h("div", {}, "Curved mouse paths"),
        h("button", { class: "switch sm" + (hz.curve ? " on" : ""), onclick: () => hzSet({ curve: !hz.curve }) }))));
}
const appName = w => { const e = (w.exe || "").replace(/\.exe$/i, ""); return e ? e[0].toUpperCase() + e.slice(1) : (w.title || "").slice(0, 18); };
function fieldInput(obj, f, onChange) {
  if (f.type === "select") return h("div", { class: "box" }, h("select", { onchange: e => { obj[f.key] = e.target.value; onChange(); } },
    f.options.map(o => h("option", { value: o, selected: obj[f.key] === o }, o[0].toUpperCase() + o.slice(1)))));
  const num = f.type === "number";
  return h("div", { class: "box" }, h("input", { class: num ? "" : "mid", value: obj[f.key] ?? "", oninput: e => {
    obj[f.key] = num ? Math.max(f.min ?? -1e9, parseFloat(e.target.value) || 0) : e.target.value; onChange(); } }));
}
function renderTriggers() {
  const wrap = $("#trigWrap"), list = S.macro.triggers || [];
  wrap.hidden = !S.trigTypes.length;
  if (wrap.hidden) return;
  const live = list.filter(x => x.enabled !== false && S.trigTypes.some(tt => tt.id === x.type)).length;
  $("#trigBtn").classList.toggle("on", live > 0);
  $("#trigBtn .lbl").textContent = live ? `${live} trigger${live > 1 ? "s" : ""}` : "Triggers";
  const pop = $("#trigPop"); if (pop.hidden) return;
  pop.replaceChildren();
  const changed = () => { save(false); renderTriggers(); };
  pop.append(h("div", { class: "pop-head" }, h("b", {}, "Start automatically"),
    h("small", {}, S.settings.pause_triggers ? "All triggers are paused in Settings" : "Never interrupts a macro that's already running")));
  list.forEach((trig, i) => {
    const tt = S.trigTypes.find(x => x.id === trig.type);
    if (!tt) return pop.append(h("div", { class: "trig" }, h("small", {}, `Needs a DLC: ${trig.type}`)));
    pop.append(h("div", { class: "trig" + (trig.enabled === false ? " off" : "") },
      h("div", { class: "trig-top" }, h("span", { class: "chip" }, ic(tt.id)), h("b", {}, tt.label),
        h("button", { class: "switch sm" + (trig.enabled === false ? "" : " on"), onclick: () => { trig.enabled = trig.enabled === false; changed(); } }),
        h("button", { class: "x", title: "Remove", onclick: () => { list.splice(i, 1); changed(); } }, ic("x"))),
      h("div", { class: "trig-fields" }, tt.fields.map(f => h("label", { class: "fld" }, h("span", {}, f.label), fieldInput(trig, f, () => save(false))))),
      tt.id === "tr_webhook" ? h("button", { class: "hint", title: "Open this link (from a script, a phone shortcut, another app) to start the macro. Add &title=... to send values: they become {title}", onclick: () => {
        const url = `http://localhost:${trig.port || 8787}/${trig.path || "run"}${trig.secret ? "?key=" + encodeURIComponent(trig.secret) : ""}`;
        navigator.clipboard.writeText(url); toast("Copied " + url);
      } }, ic("copy"), " Copy link") : null));
  });
  pop.append(h("div", { class: "trig-add" }, S.trigTypes.map(tt => h("button", { onclick: () => {
    const trig = { type: tt.id, enabled: true }; tt.fields.forEach(f => (trig[f.key] = f.default));
    (S.macro.triggers ||= []).push(trig); changed();
  } }, ic(tt.id), tt.label))));
}

/* ---------------- steps ---------------- */
function summary(step) {
  const t = S.types[step.type];
  if (!t) return h("span", {}, `needs a DLC (${step.type})`);
  if (step.type === "repeat" && step.start == null) return h("span", {}, +step.times === 0 ? "until stopped" : `${step.times ?? 3} times`);   // graph Repeat: no step range
  const frag = h("span");
  const here = (a, b) => step[a] == null && step[b] == null ? "the mouse" : `{${a}}, {${b}}`;
  const tpl = (t.summary || "").replace("{x1}, {y1}", here("x1", "y1")).replace("{x}, {y}", here("x", "y"));
  for (const p of tpl.split(/(\{\w+\})/)) {
    const m = p.match(/^\{(\w+)\}$/);
    if (!m) { frag.append(p); continue; }
    const v = step[m[1]] ?? t.fields.find(f => f.key === m[1])?.default;
    const fd = t.fields.find(f => f.key === m[1]);
    if (fd && !fieldShown(step, t, fd)) continue;
    if (m[1] === "key") frag.append(h("span", { class: "k" }, keyLabel(v)));
    else if (m[1] === "color") frag.append(h("span", { class: "swatch sm", style: `background:${v}` }), String(v || ""));
    else if (t.fields.some(f => f.key === m[1] && f.type === "macro")) frag.append(h("b", {}, (S.macros.find(x => x.id === v) || { name: "?" }).name));
    else if ((m[1] === "times" || m[1] === "count") && +v === 0) frag.append("∞");
    else if (Array.isArray(v)) frag.append(`${v.length} step${v.length === 1 ? "" : "s"}` + (v.length ? ": " + v.slice(0, 3).map(s => S.types[s.type]?.label || s.type).join(", ") + (v.length > 3 ? "…" : "") : " (double-click to add)"));
    else frag.append(v == null ? "" : String(v));
  }
  if (step.path && step.path.length) frag.append(h("span", { style: "color:var(--mute)" }, `  · ${step.path.length + 2}-pt path`));
  if (step.win) frag.append(h("span", { class: "anchor" + (S.macro.anchor === false ? " off" : ""), title: `Follows "${step.win.title}"` }, ic("anchor"), appName(step.win)));
  return frag;
}
function renderSteps() {
  const g = nodeView();
  if (S.inner && !gNode(S.inner)) S.inner = null;
  renderInnerBar();
  if (S.inner) S.macro.steps = gNode(S.inner).steps;
  else if (S.macro?.graph && !g) { syncSimple(); S.macro.steps = simpleRows(); }
  $("#graph").hidden = !g; $("#steps").hidden = g; $(".steps-head").hidden = g;
  document.querySelectorAll("#viewSeg button").forEach(b => b.classList.toggle("on", b.dataset.view === (g ? "nodes" : "list")));
  $(".hint-k").textContent = g ? "Drag outputs to connect · F fits the view · T tidies · Ctrl+Z undo" : "Click a step to edit · right-click for more · Ctrl+Z undo";
  $("#addBtn").lastChild.textContent = g ? "Add block" : "Add step";
  $("#tidyBtn").hidden = !g;
  if (g) { $("#empty").classList.remove("show"); $("#selBar").hidden = true; return renderGraph(); }
  const wrap = $("#steps"); wrap.replaceChildren();
  const steps = S.macro ? S.macro.steps : [];
  $("#empty").classList.toggle("show", steps.length === 0);
  steps.forEach((step, i) => wrap.append(renderRow(step, i)));
  renderSelBar();
}
function renderSelBar() {
  const bar = $("#selBar"), n = S.sel.size;
  bar.hidden = n < 2; if (n < 2) return;
  const idx = [...S.sel].sort((a, b) => a - b), steps = S.macro.steps;
  const allOff = idx.every(i => steps[i].enabled === false);
  const after = fn => { save(); renderSteps(); fn && fn(); };
  bar.replaceChildren(
    h("b", {}, `${n} selected`),
    h("span", { class: "wait" }, "Wait", h("input", { placeholder: "ms", onchange: e => { const v = Math.max(0, parseInt(e.target.value) || 0); idx.forEach(i => (steps[i].delay = v)); after(() => toast(`Set wait to ${v}ms on ${n} steps`)); } })),
    h("span", { class: "scale", title: "Scale the waits of the selected steps" }, "Waits",
      [["×0.5", 0.5], ["×2", 2], ["0", 0]].map(([l, f]) => h("button", { onclick: () => {
        idx.forEach(i => (steps[i].delay = Math.round((steps[i].delay || 0) * f))); after(() => toast(`Waits ${l === "0" ? "cleared" : l}`)); } }, l))),
    h("button", { onclick: () => { idx.forEach(i => (steps[i].enabled = allOff)); after(); } }, allOff ? "Enable" : "Disable"),
    h("button", { onclick: () => { const copies = idx.map(i => structuredClone(steps[i])); steps.splice(idx[idx.length - 1] + 1, 0, ...copies); S.sel = new Set(copies.map((_, k) => idx[idx.length - 1] + 1 + k)); after(); } }, "Duplicate"),
    h("button", { class: "danger", onclick: () => deleteSelected() }, "Delete"),
    h("button", { title: "Clear selection (Esc)", onclick: () => { S.sel.clear(); renderSteps(); } }, ic("x")));
}
function deleteSelected() {
  const idx = [...S.sel].sort((a, b) => b - a); idx.forEach(i => S.macro.steps.splice(i, 1));
  S.sel.clear(); S.open = -1; save(); renderSteps(); toast(`Deleted ${idx.length} step${idx.length > 1 ? "s" : ""} · Ctrl+Z to undo`);
}
function selectRow(i, e) {
  if (e && e.ctrlKey) { S.sel.has(i) ? S.sel.delete(i) : S.sel.add(i); S.anchor = i; S.open = -1; }
  else if (e && e.shiftKey && S.anchor != null) { const [a, b] = [Math.min(S.anchor, i), Math.max(S.anchor, i)]; for (let k = a; k <= b; k++) S.sel.add(k); S.open = -1; }
  else { const same = S.sel.size === 1 && S.sel.has(i); S.sel = new Set([i]); S.anchor = i; S.open = same && S.open === i ? -1 : i; }
  renderSteps();
}
function stepMenu(i, x, y) {
  const step = S.macro.steps[i];
  if (!S.sel.has(i)) { S.sel = new Set([i]); S.anchor = i; renderSteps(); }
  const multi = S.sel.size > 1;
  ctxMenu(x, y, [
    { icon: "play", label: "Play from here", run: () => { save(false); api.play_from(S.inner ? { ...S.macro, graph: undefined } : S.macro, graphRows() ? step.id : i); } },
    { icon: "target", label: "Test this step", run: () => { save(false); graphRows() ? api.test_node(S.macro, step.id) : api.test_step({ ...S.macro, graph: undefined }, i); } },
    "-",
    { icon: "copy", label: multi ? `Copy ${S.sel.size} steps` : "Copy", hint: "Ctrl+C", run: () => copySteps(false) },
    { icon: "copy", label: "Duplicate", hint: "Ctrl+D", run: () => { const idx = [...S.sel].sort((a, b) => a - b); const c = idx.map(k => structuredClone(S.macro.steps[k])); S.macro.steps.splice(idx[idx.length - 1] + 1, 0, ...c); save(); renderSteps(); } },
    { icon: "power", label: step.enabled === false ? "Enable" : "Disable", run: () => { const on = step.enabled === false; S.sel.forEach(k => (S.macro.steps[k].enabled = on)); save(); renderSteps(); } },
    "-",
    { icon: "trash", label: multi ? `Delete ${S.sel.size} steps` : "Delete", hint: "Del", danger: true, run: deleteSelected },
  ]);
}
function renderRow(step, i) {
  const t = S.types[step.type] || { id: step.type, label: step.type, group: "dlc", fields: [] };
  const row = h("div", {
    class: `row g-${isCore(t.group) ? t.group : "dlc"}${i === S.open ? " open" : ""}${step.enabled === false ? " off" : ""}${i === S.now ? " now" : ""}${S.sel.has(i) ? " sel" : ""}`,
    // Only drag the row when grabbing the row itself, so text in inputs can still be drag-selected.
    onmousedown: e => { row.draggable = !e.target.closest("input,select,textarea,.editor"); },
    onclick: e => { if (!e.target.closest("input,button,select,.editor")) selectRow(i, e); },
    oncontextmenu: e => { if (e.target.closest(".editor")) return; e.preventDefault(); stepMenu(i, e.clientX, e.clientY); },
    ondragstart: e => { e.dataTransfer.setData("text/plain", i); },
    ondragover: e => { e.preventDefault(); row.classList.add("drag-over"); },
    ondragleave: () => row.classList.remove("drag-over"),
    ondrop: e => {
      e.preventDefault(); const from = +e.dataTransfer.getData("text/plain");
      if (from === i) return renderSteps();
      const [s] = S.macro.steps.splice(from, 1); S.macro.steps.splice(from < i ? i - 1 : i, 0, s);
      S.open = -1; S.sel.clear(); save(); renderSteps();
    },
  },
    h("span", { class: "n" }, String(i + 1).padStart(2, "0")),
    h("span", { class: "act" }, h("span", { class: "chip" }, stepIcon(t)), h("span", { class: "lbls" }, t.label, step.note ? h("small", { class: "note" }, step.note) : null)),
    h("span", { class: "sum" }, rowBadges(step), summary(step)),   // badges first: the summary is the part that truncates
    h("span", { class: "wait" }, "+", h("input", {
      value: step.delay ?? 0, title: "Milliseconds to wait before this step",
      onchange: e => { step.delay = Math.max(0, parseInt(e.target.value) || 0); save(); renderMeta(); },
    }), "ms"),
    h("button", { class: "row-more", title: "More", onclick: e => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); stepMenu(i, r.right - 190, r.bottom + 4); } }, ic("more")),
  );
  if (i === S.open) row.append(renderEditor(step, t, graphRows() ? { graph: true, test: () => api.test_node(S.macro, step.id) } : {}));
  return row;
}
function pickBtn(label, title, fn) { return h("button", { title, onclick: fn }, ic("target"), label); }
const fieldVal = (step, t, k) => step[k] ?? t.fields.find(f => f.key === k)?.default;
const fieldShown = (step, t, f) => !f.show_if || Object.entries(f.show_if).every(([k, vals]) => vals.includes(fieldVal(step, t, k)));
const GRAPH_WIRED = ["yes_do", "yes_label", "no_do", "no_label", "on_fail"];
function renderEditor(step, t, opts = {}) {
  const ed = h("div", { class: "editor" });
  const upd = () => { save(); if (opts.onChange) return opts.onChange(); const r = ed.closest(".row"); r && $(".sum", r).replaceChildren(summary(step)); };
  const renderSteps = refresh;   // a select that shows/hides other fields re-renders whichever view is open
  const deps = new Set(t.fields.flatMap(f => Object.keys(f.show_if || {})));
  for (const f of t.fields) {
    if (!f.type || !fieldShown(step, t, f)) continue;
    if (opts.graph && (GRAPH_WIRED.includes(f.key) || (t.id === "repeat" && ["start", "end"].includes(f.key)))) continue;
    if (f.type === "area") {
      const [a, b, c, d] = f.keys;
      const has = () => (step[c] || 0) - (step[a] || 0) >= 4 && (step[d] || 0) - (step[b] || 0) >= 4;
      const empty = f.empty || "Whole screen (slowest)";
      const lbl = h("span", { class: "lbl", style: "min-width:150px" }, has() ? `${step[a]}, ${step[b]} to ${step[c]}, ${step[d]}` : empty);
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label),
        h("div", { class: "box" }, lbl,
          h("button", { title: "Click two opposite corners: only that part of the screen is searched (faster, lighter)", onclick: async () => {
            setStatus("", "Click the top-left, then bottom-right corner of the area · Esc cancels");
            const r = await api.pick_area(); setStatus("", "Ready");
            if (r) {
              [step[a], step[b], step[c], step[d]] = r; lbl.textContent = `${r[0]}, ${r[1]} to ${r[2]}, ${r[3]}`;
              if (!step.win) { const w = await api.window_at((r[0] + r[2]) >> 1, (r[1] + r[3]) >> 1); if (w) step.win = w; }   // the area follows its window
              upd();
            }
          } }, ic("area"), "Select"),
          h("button", { title: "Clear the area", onclick: () => { f.keys.forEach(k => delete step[k]); lbl.textContent = empty; upd(); } }, "Clear"))));
      continue;
    }
    if (f.type === "point") {
      const [kx, ky] = f.keys;
      // empty = wherever the mouse is when the step runs
      const num = v => v.trim() === "" ? null : parseInt(v) || 0;
      const ix = h("input", { value: step[kx] ?? "", placeholder: "mouse", title: "Leave empty to use where the mouse is", oninput: e => { step[kx] = num(e.target.value); upd(); } });
      const iy = h("input", { value: step[ky] ?? "", placeholder: "mouse", title: "Leave empty to use where the mouse is", oninput: e => { step[ky] = num(e.target.value); upd(); } });
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label),
        h("div", { class: "box" }, h("span", { class: "lbl" }, "X"), ix, h("span", { class: "lbl" }, "Y"), iy,
          pickBtn("Pick", "Click anywhere on screen to set this point", async () => {
            setStatus("", "Click anywhere to pick a point · Esc cancels");
            const p = await api.pick_point(); setStatus("", "Ready");
            if (p) {
              step[kx] = p[0]; step[ky] = p[1]; ix.value = p[0]; iy.value = p[1]; delete step.path;
              if (kx === "x" || kx === "x1") { const w = await api.window_at(p[0], p[1]); if (w) step.win = w; else delete step.win; }
              upd();
            }
          }))));
    } else if (f.type === "select") {
      if (step[f.key] == null) step[f.key] = f.default;
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), fieldInput(step, f, deps.has(f.key) ? () => { upd(); renderSteps(); } : upd)));
    } else if (f.type === "pixel") {
      const [kx, ky, kc] = f.keys;
      const sw = h("span", { class: "swatch", style: `background:${step[kc] || "#000"}` });
      const num = v => v.trim() === "" ? null : parseInt(v) || 0;   // empty = where the mouse is
      const ix = h("input", { value: step[kx] ?? "", placeholder: "mouse", oninput: e => { step[kx] = num(e.target.value); upd(); } });
      const iy = h("input", { value: step[ky] ?? "", placeholder: "mouse", oninput: e => { step[ky] = num(e.target.value); upd(); } });
      const icx = h("input", { value: step[kc] || "#000000", class: "hex", oninput: e => { step[kc] = e.target.value; sw.style.background = e.target.value; upd(); } });
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label),
        h("div", { class: "box" }, h("span", { class: "lbl" }, "X"), ix, h("span", { class: "lbl" }, "Y"), iy, sw, icx,
          pickBtn("Pick", "Click a spot on screen to grab its position and color", async () => {
            setStatus("", "Click the pixel to watch · Esc cancels");
            const r = await api.pick_pixel(); setStatus("", "Ready");
            if (r) { Object.assign(step, { [kx]: r.x, [ky]: r.y, [kc]: r.color }); ix.value = r.x; iy.value = r.y; icx.value = r.color; sw.style.background = r.color; upd(); }
          }))));
    } else if (f.type === "color") {   // a color only (Find color searches the screen for it)
      const sw = h("span", { class: "swatch", style: `background:${fieldVal(step, t, f.key)}` });
      const icx = h("input", { value: fieldVal(step, t, f.key), class: "hex", oninput: e => { step[f.key] = e.target.value; sw.style.background = e.target.value; upd(); } });
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label),
        h("div", { class: "box" }, sw, icx,
          pickBtn("Pick", "Click something on screen to take its color", async () => {
            setStatus("", "Click the color to look for · Esc cancels");
            const r = await api.pick_pixel(); setStatus("", "Ready");
            if (r) { step[f.key] = icx.value = r.color; sw.style.background = r.color; upd(); }
          }))));
    } else if (f.type === "image") {
      const thumb = h("span", { class: "thumb" }, "No image");
      if (step[f.key]) api.image_thumb(step[f.key]).then(src => src && thumb.replaceChildren(h("img", { src })));
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label),
        h("div", { class: "box img" }, thumb, h("button", { title: "Click two opposite corners of what to look for", onclick: async () => {
          setStatus("", "Click the top-left, then bottom-right corner · Esc cancels");
          const r = await api.capture_image(); setStatus("", "Ready");
          if (r) { step[f.key] = r.image; thumb.replaceChildren(h("img", { src: r.thumb })); upd(); toast("Image captured"); }
        } }, ic("scan"), step[f.key] ? "Recapture" : "Capture"))));
    } else if (f.type === "program") {
      const inp = h("input", { class: "wide", value: step[f.key] ?? "", oninput: e => { step[f.key] = e.target.value; upd(); } });
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), h("div", { class: "box" }, inp,
        h("button", { title: "Pick an installed app, or browse for a program", onclick: async e => {
          e.preventDefault();
          const t = await pickProgram();
          if (t) { step[f.key] = inp.value = t; S.recentExe = t; upd(); }
        } }, ic("folder"), "Open…"))));
    } else if (f.type === "macro") {
      const opts = S.macros.filter(m => m.id !== S.macro.id);
      if (!step[f.key] && opts[0]) step[f.key] = opts[0].id;
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), h("div", { class: "box" },
        h("select", { onchange: e => { step[f.key] = e.target.value; upd(); } },
          opts.length ? opts.map(o => h("option", { value: o.id, selected: step[f.key] === o.id }, o.name)) : h("option", {}, "No other macros")))));
    } else if (f.type === "code") {
      // shortcut: code typed here is trusted as you type (you wrote it); code from elsewhere waits for Trust
      const ta = h("textarea", { class: "code", spellcheck: "false", rows: 8 });
      ta.value = step[f.key] ?? "";
      let tt;
      ta.oninput = () => { step[f.key] = ta.value; upd(); clearTimeout(tt); tt = setTimeout(() => api.trust_code(ta.value).then(() => warn.remove()), 400); };
      ta.onkeydown = e => { if (e.key === "Tab") { e.preventDefault(); ta.setRangeText("    ", ta.selectionStart, ta.selectionEnd, "end"); ta.oninput(); } e.stopPropagation(); };
      const warn = h("div", { class: "trust" }, h("span", {}, h("b", {}, "Not trusted on this PC. "),
        "This code came from somewhere else (an imported or shared macro). Read all of it: it can do anything your account can, like deleting files or sending them away. It won't run until you trust it."),
        h("button", { onclick: async () => { await api.trust_code(ta.value); warn.remove(); toast("Code trusted on this PC"); } }, "Trust"));
      const fld = h("label", { class: "fld full" }, h("span", {}, f.label), ta);
      api.code_trusted(ta.value).then(ok => { if (!ok) fld.insertBefore(warn, ta); });
      ed.append(fld);
    } else if (f.type === "steps") {
      const n = (step[f.key] || []).length;
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), h("div", { class: "box" },
        h("span", { class: "lbl" }, `${n} step${n === 1 ? "" : "s"}`),
        h("button", { title: "Edit, record or paste the steps inside this block (double-click the block works too)", onclick: () => enterGroup(step) }, ic("list"), "Open steps"))));
    } else if (f.type === "key") {
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), keyBox(step[f.key], k => { step[f.key] = k; upd(); })));
    } else {
      const num = f.type === "number";
      ed.append(h("label", { class: "fld" }, h("span", {}, f.label), h("div", { class: "box" },
        h("input", { class: num ? "" : "wide", value: step[f.key] ?? "", oninput: e => {
          step[f.key] = num ? Math.max(f.min ?? -1e9, parseInt(e.target.value) || 0) : e.target.value; upd(); } }))));
    }
  }
  ed.append(h("label", { class: "fld" }, h("span", {}, "Note"), h("div", { class: "box" },
    h("input", { class: "wide", placeholder: "What this step is for", value: step.note || "",
      oninput: e => { step.note = e.target.value || undefined; save(); }, onchange: () => renderSteps() }))));
  ed.append(h("div", { class: "fld" }, h("span", {}, "Try it"), h("div", { class: "box" },
    h("button", { title: "Run just this step now (no wait)", onclick: () => opts.test ? opts.test() : api.test_step({ ...S.macro, graph: undefined }, S.macro.steps.indexOf(step)) }, ic("play"), "Test step"))));
  if (step.win) ed.append(h("label", { class: "fld" }, h("span", {}, "Follows window"), h("div", { class: "box" },
    h("span", { class: "lbl", style: "max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" }, step.win.title),
    h("button", { title: "Use plain screen coordinates for this step", onclick: () => { delete step.win; upd(); renderSteps(); } }, "Unlink"))));
  if (step.path) ed.append(h("label", { class: "fld" }, h("span", {}, "Recorded path"), h("div", { class: "box" },
    h("span", { class: "lbl" }, `${step.path.length} pts`),
    h("button", { onclick: () => { delete step.path; upd(); renderSteps(); } }, "Straighten"))));
  return ed;
}

/* ---------------- add-step menu (searchable) ---------------- */
function renderAddMenu(onPick, valuesFirst) {
  api.recent_window().then(t => (S.recentWin = t || ""));   // for "Focus window" / "Wait for window" defaults
  const gm = graphRows(), g = nodeView();   // list view of a node macro: wires replace labels, no value blocks
  const usable = t => t.id !== "bgroup" && (!gm || !["w_label", "w_goto"].includes(t.id)) && (g || !t.nodes_only);
  let types = S.typeList.filter(usable);
  if (valuesFirst) types = [...types.filter(t => t.pure || (wireableFields(t).length)), ...types.filter(t => !(t.pure || wireableFields(t).length))];
  const menu = $("#addMenu");
  const list = h("div", { class: "mlist" });
  const inp = h("input", { placeholder: "Search steps...", spellcheck: "false" });
  const fill = () => {
    const q = inp.value.trim().toLowerCase(); list.replaceChildren();
    const groups = {};
    for (const t of types) if (!q || t.label.toLowerCase().includes(q) || t.group.toLowerCase().includes(q)) (groups[t.group] ||= []).push(t);
    for (const [g, ts] of Object.entries(groups)) {
      list.append(h("div", { class: "mgrp" }, h("div", { class: "g" }, g), ...ts.map(t => h("button", { class: `mi g-${isCore(g) ? g : "dlc"}`, onclick: () => { closePops(); (onPick || addStep)(t.id); } },
        h("span", { class: "chip" }, stepIcon(t)), t.label))));
    }
    menu.classList.toggle("two", types.length > 12 && innerWidth >= 700);   // long lists: two columns
    list.querySelector(".mi")?.classList.add("hl");
    if (!list.children.length) list.append(h("div", { class: "hint", style: "padding:8px" }, "No step matches. More step types come with DLC packs."));
  };
  inp.oninput = fill;
  inp.onkeydown = e => { if (e.key === "Enter") list.querySelector(".mi.hl")?.click(); if (e.key === "Escape") closePops(); e.stopPropagation(); };
  const more = h("button", { class: "mi more", title: "Open DLC packs for more block types", onclick: () => { closePops(); openDlc(); } },
    h("span", { class: "chip" }, ic("download")), "Download more…");
  menu.replaceChildren(h("label", { class: "msearch" }, ic("search"), inp), list, more);
  menu.onclick = e => e.stopPropagation();
  fill(); setTimeout(() => inp.focus(), 0);
}
function addStep(type) {
  if (!S.macro) return;
  const step = defaults(type);
  const at = S.open >= 0 ? S.open + 1 : S.sel.size ? Math.max(...S.sel) + 1 : S.macro.steps.length;
  if (type === "repeat" && S.macro.graph && !S.inner) { delete step.start; delete step.end; }   // a graph Repeat loops its wired body
  else if (type === "repeat") {   // default: repeat the selected steps, or the one just above
    const sel = [...S.sel].sort((a, b) => a - b);
    step.start = sel.length ? sel[0] + 1 : Math.max(1, at); step.end = sel.length ? sel[sel.length - 1] + 1 : Math.max(1, at);
  }
  S.macro.steps.splice(at, 0, step); S.open = at; S.sel = new Set([at]); save(); renderSteps();
  $("#steps").children[at]?.scrollIntoView({ block: "nearest" });
}
function copySteps(cut) {
  const idx = S.sel.size ? [...S.sel].sort((a, b) => a - b) : S.open >= 0 ? [S.open] : [];
  if (!idx.length) return;
  const steps = idx.map(i => structuredClone(S.macro.steps[i]));
  try { localStorage.setItem("wma-clip", JSON.stringify(steps)); localStorage.removeItem("wma-gclip"); } catch {}
  S.clip = steps; S.gclip = null;   // the newest copy wins: these steps, not blocks copied earlier
  if (cut) { idx.reverse().forEach(i => S.macro.steps.splice(i, 1)); S.sel.clear(); S.open = -1; save(); renderSteps(); }
  toast(`${cut ? "Cut" : "Copied"} ${steps.length} step${steps.length > 1 ? "s" : ""} · Ctrl+V pastes (any macro)`);
}

/* ---------------- macros ---------------- */
async function openMacro(id) {
  await flushSave();
  S.macro = await api.load_macro(id); S.open = -1; S.undo = []; S.sel.clear(); G.sel.clear(); S.inner = null;
  if (!S.macro) return;
  S.last = snap();
  if (S.settings.last_macro !== id) api.save_settings({ last_macro: id }).then(s => (S.settings = s));
  $("#macroName").value = S.macro.name;
  closePops(); renderList(); renderChips(); renderSteps(); renderMeta();
}
async function newMacro() {
  const m = await api.new_macro(`Macro ${S.macros.length + 1}`, S.settings.new_as_nodes !== false);
  S.macros = await api.list_macros(); await openMacro(m.id);
  $("#macroName").select();
}

/* ---------------- templates & help ---------------- */
const kd = k => ({ type: "key_down", key: k, delay: 30 }), ku = k => ({ type: "key_up", key: k, delay: 30 });
const TEMPLATES = [
  { icon: "click", name: "Click loop", desc: "Click one spot over and over until you stop it",
    make: () => ({ loops: 0, steps: [{ type: "click", x: 960, y: 540, button: "left", count: 1, delay: 100 }] }), open: 0 },
  { icon: "clipboard", name: "Copy, then paste", desc: "Copy the selection, click elsewhere, paste",
    make: () => ({ steps: [kd("ctrl_l"), { type: "key_tap", key: "c", hold: 30, delay: 30 }, ku("ctrl_l"),
      { type: "click", x: 960, y: 540, button: "left", count: 1, delay: 200 },
      kd("ctrl_l"), { type: "key_tap", key: "v", hold: 30, delay: 30 }, ku("ctrl_l")] }), open: 3 },
  { icon: "drag", name: "Drag & drop", desc: "Grab something and drop it somewhere else",
    make: () => ({ steps: [{ type: "drag", x1: 600, y1: 400, x: 1200, y: 400, button: "left", duration: 400, delay: 100 }] }), open: 0 },
  { icon: "keyboard", name: "Hold a key", desc: "Hold a key for a while, e.g. to walk forward",
    make: () => ({ steps: [kd("w"), { type: "wait", delay: 2000 }, ku("w")] }), open: 1 },
];
function renderTemplates() {
  const rk = comboLabel(S.settings.hotkeys.record);
  $("#emptyKey").textContent = rk;
  $("#emptyText").replaceChildren("Press ", h("b", {}, rk), " anywhere, do your thing, then press ", h("b", {}, rk), " again.", h("br"),
    "Or add steps by hand below, or start from a template:");
  $("#tpls").replaceChildren(...TEMPLATES.map(tp => h("button", { class: "tpl", onclick: () => {
    const { steps, loops } = tp.make();
    S.macro.steps = steps; if (loops != null) S.macro.loops = loops;
    if (S.macro.name.startsWith("Macro ") || S.macro.name === "Untitled macro") { S.macro.name = tp.name; $("#macroName").value = tp.name; }
    S.open = tp.open; S.sel = new Set([tp.open]); save(); renderChips(); renderSteps();
    toast("Template added: adjust the highlighted step (Pick sets positions)");
  } }, h("span", { class: "chip" }, ic(tp.icon)), h("b", {}, tp.name), h("small", {}, tp.desc))));
}
function openHelp() {
  const hk = S.settings.hotkeys, rows = [
    [comboLabel(hk.record), "Start / stop recording (from any app)"], [comboLabel(hk.play), "Play / stop the open macro"],
    [comboLabel(hk.stop), "Emergency stop"], ["Mouse to top-left corner", "Fail-safe stop"],
    ["Right-click", "More options on steps and macros"], ["F2 / double-click", "Rename the macro"],
    ["Ctrl + Z", "Undo"], ["Ctrl + C / X / V", "Copy, cut, paste steps (works across macros)"],
    ["Ctrl + A", "Select all steps"], ["Ctrl / Shift + click", "Select several steps"], ["Delete", "Delete selected steps"],
    ["Ctrl + D", "Duplicate selected steps"], ["Ctrl + N", "New macro"], ["F11", "Fullscreen"], ["Esc", "Close panels / clear selection"],
    ["Nodes: drag an output", "Wire it to the block that runs next (drop on empty space to add one)"],
    ["Nodes: Alt + click a wire", "Delete the wire (or right-click it)"], ["Nodes: drag background / wheel", "Pan / zoom"], ["Nodes: F", "Fit everything in view"]];
  const tips = ["Nodes: one output wired to several blocks runs them at the same time, like a signal splitting.",
    "Nodes: the round dots on the right (x, y, text...) carry values. Drag one onto a block to fill its field, e.g. Find text's x/y into a Click.",
    "Nodes: several Start blocks run side by side. Repeat runs its Loop wire N times, then Done.",
    "Drag steps to reorder them.", "Pick links a point to the window under it, so it still works if that window moves.",
    "Keys not registering in a game? Settings, Engine: try another input method.", "Turn on more abilities under DLC packs. Only what you enable is loaded."];
  drawer("Shortcuts & tips", h("div", {}, rows.map(([k, d]) => h("div", { class: "set-row" }, h("div", {}, d), h("kbd", { class: "big" }, k))),
    h("ul", { class: "tips" }, tips.map(x => h("li", {}, x)))));
}

/* ---------------- drawers ---------------- */
function drawer(title, body) {
  $(".drawer-card").classList.remove("small");
  $("#drawerTitle").textContent = title; $("#drawerBody").replaceChildren(body); $("#drawer").hidden = false;
}
function closeDrawer() { if (modal.cancel && $(".drawer-card").classList.contains("small")) modal.cancel(); else $("#drawer").hidden = true; }
function openDlc() {
  const body = h("div");
  for (const d of S.dlc) {
    const note = h("small", { class: "need" }, !d.enabled && d.needs?.length ? `Downloads ${d.needs.join(", ")} when enabled` : "");
    const sw = h("button", { class: "switch" + (d.enabled ? " on" : ""), onclick: async () => {
      if (sw.disabled) return;
      if (!d.enabled && d.warn && !await modal(`Turn on ${d.name}?`, h("p", { style: "color:var(--dim);margin:6px 0 16px;line-height:1.5" }, d.warn),
          [["Cancel", "", false], ["I understand, turn it on", "primary", true]])) return;
      sw.disabled = true; sw.classList.add("busy");
      if (!d.enabled && d.needs?.length) note.textContent = `Installing ${d.needs.join(", ")}... this can take a minute`;
      let r = await api.set_dlc(d.id, !d.enabled);
      if (r.need === "tesseract" && await modal("Install Tesseract?", h("p", { style: "color:var(--dim);margin:6px 0 16px;line-height:1.5" },
          "Text Reader uses the free Tesseract engine (about 50 MB, open source). It isn't on this PC yet. ",
          "Install it now? Windows will ask for permission once."), [["Not now", "", false], ["Install", "primary", true]])) {
        note.textContent = "Installing Tesseract... approve the Windows prompt. This can take a minute or two.";
        const res = await api.install_engine("tesseract");
        if (res.error) { toast(res.error, true); }
        else r = await api.set_dlc(d.id, true);
      }
      S.dlc = r.dlc; loadTypes(r.types); if (r.triggers) S.trigTypes = r.triggers; renderSteps(); renderChips();
      $("#dlcCount").textContent = S.dlc.filter(x => x.enabled).length; openDlc();
      if (r.error) toast(r.error, true);
      else toast(d.enabled ? `${d.name} turns off fully after a restart` : `${d.name} enabled`);
    } });
    const keyRows = d.enabled ? (d.keys || []).map(k => {
      const inp = h("input", { type: "password", placeholder: d.keys_set?.[k.key] ? "saved · type to replace" : "paste here", spellcheck: "false" });
      const save = async () => { S.dlc = await api.set_key(k.key, inp.value); openDlc(); toast(inp.value ? `${k.label} saved on this PC` : `${k.label} removed`); };
      inp.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") save(); };
      return h("div", { class: "keyrow" }, h("span", {}, k.label, d.keys_set?.[k.key] ? h("b", { class: "set" }, "  · saved") : ""), inp,
        h("button", { class: "btn", onclick: save }, "Save"));
    }) : [];
    body.append(h("div", { class: "pack" }, h("span", { class: "chip" }, ic(d.id)),
      h("div", { class: "info" }, h("b", {}, `${d.name} `, h("small", {}, "v" + (d.version || "?"))), h("small", {}, d.description || d.error || ""), note,
        keyRows.length ? h("small", { style: "display:block;margin-top:8px" }, "Keys are saved on this PC only, never inside macros you share.") : "", ...keyRows), sw));
  }
  body.append(h("p", { class: "hint" }, "DLCs live in the /dlc folder. Only enabled ones are loaded, so the app stays as light as you want."));
  drawer("DLC packs", body);
}
async function openSettings() {
  const st = S.settings, body = h("div");
  S.backends ||= await api.backends();
  const re = s => { S.settings = s; if (s._error) toast(s._error, true); renderRecCfg(); openSettings(); };
  const hk = (id, label) => h("div", { class: "set-row" }, h("div", {}, label),
    comboBox(st.hotkeys[id], async k => {
      const owner = await api.check_hotkey(k, "");
      if (owner && st.hotkeys[id] !== k) { toast(`${comboLabel(k)} is already used by ${owner}`, true); return openSettings(); }
      st.hotkeys[id] = k; S.settings = await api.save_settings({ hotkeys: st.hotkeys }); renderChips(); renderTemplates(); }));
  const tog = (key, label, note) => h("div", { class: "set-row" }, h("div", {}, label, h("small", {}, note)),
    h("button", { class: "switch" + (st[key] ? " on" : ""), onclick: async () => re(await api.save_settings({ [key]: !st[key] })) }));
  const seg = (key, label, note, opts) => h("div", { class: "set-row" }, h("div", {}, label, h("small", {}, note)),
    h("div", { class: "seg" }, opts.map(([v, l]) => h("button", { class: (st[key] ?? opts[0][0]) === v ? "on" : "", onclick: async () => re(await api.save_settings({ [key]: v })) }, l))));
  const sel = (key, label, note, opts) => h("div", { class: "set-row" }, h("div", {}, label, h("small", {}, note)),
    h("div", { class: "box" }, h("select", { onchange: async e => { toast("Switching..."); re(await api.save_settings({ [key]: e.target.value })); } },
      opts.map(([v, l]) => h("option", { value: v, selected: st[key] === v }, l)))));
  body.append(
    h("h4", {}, "Appearance"),
    themePicker(),
    h("h4", {}, "Hotkeys"),
    hk("record", "Start / stop recording"), hk("play", "Play / stop the open macro"), hk("stop", "Emergency stop"),
    h("h4", {}, "Recording"),
    seg("record_countdown", "Countdown", "\"Recording in 3...2...1\" so you can get into position", [[0, "Off"], [3, "3s"], [5, "5s"]]),
    tog("rec_keys", "Record key presses", "Also set from the button next to Record"),
    tog("rec_clicks", "Record mouse clicks", "Clicks, drags and scrolling"),
    seg("cap_waits", "Cap long pauses", "Shorten waits where you stopped to think", [[0, "Off"], [500, "0.5s"], [1000, "1s"], [2000, "2s"]]),
    tog("record_moves", "Record mouse movement", "The path between clicks, and camera turns in games (first person, shift lock)"),
    tog("new_as_nodes", "New macros use nodes", "Blocks joined by wires. Off: a simple step list (switch any macro with Simple / Node tree)"),
    tog("merge_taps", "Simplify key presses", "A quick down + up becomes one Key press step"),
    tog("minimize_on_record", "Hide window while recording", "So your clicks land on what's behind it"),
    h("h4", {}, "Playback"),
    tog("minimize_on_play", "Hide window when playing", "Gives keyboard focus back to the app you were using"),
    tog("corner_stop", "Corner fail-safe", "Slam the mouse into the top-left corner to stop any macro"),
    tog("show_overlay", "Floating status pill", "REC / PLAY / countdown at the top of the screen"),
    tog("pause_triggers", "Pause all triggers", "Stops scheduled and automatic starts (Triggers pack)"),
    seg("close_action", "When I close the window", "Background: hotkeys and triggers keep working with no window (a few MB)", [["ask", "Ask"], ["background", "Background"], ["quit", "Quit"]]),
    h("h4", {}, "Engine"),
    sel("input_backend", "Input method", "How clicks and keys are sent. Scan codes work in most games.", S.backends.input),
    sel("screen_backend", "Screen reading", "How Vision steps read pixels and images", S.backends.screen),
    h("p", { class: "hint" }, "Hotkeys work everywhere, even when this window is in the background. Mouse side buttons work too; a gaming keyboard's M-keys work once its software sends a key (e.g. F13-F24)."),
    h("p", { class: "hint" }, `Wheretago's Macros v${S.version || "?"}`));
  drawer("Settings", body);
}

/* "Open…" for Open app: the Start menu's apps, searchable, or browse Program Files */
async function pickProgram() {
  let chosen = null;
  const list = h("div", { class: "app-list" }, h("div", { class: "hint" }, "Loading your apps…"));
  const inp = h("input", { class: "modal-in", placeholder: "Search apps (Excel, Chrome, Spotify...)" });
  const count = h("small", { class: "hint" }, "");
  const body = h("div", {}, inp, list, count);
  // icons load only for the rows on screen; the app keeps them as small files, not in memory
  const seen = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return;
    seen.unobserve(e.target);
    api.app_icon(e.target.dataset.t).then(u => { if (u) e.target.replaceChildren(h("img", { src: u, alt: "" })); });
  }), { root: list });
  api.installed_apps().then(apps => {
    const fill = () => {
      const q = inp.value.trim().toLowerCase();
      const hit = apps.filter(a => !q || a.name.toLowerCase().includes(q));
      seen.disconnect();
      list.replaceChildren(...(hit.length ? hit.map(a => {
        const icon = h("span", { class: "app-ic", "data-t": a.target }, ic("app"));
        seen.observe(icon);
        return h("button", { class: "app-it", title: a.target, onclick: () => { chosen = a.target; modal.cancel(); } }, icon, a.name);
      }) : [h("div", { class: "hint" }, "No app matches. Try Browse files.")]));
      count.textContent = `${hit.length} app${hit.length === 1 ? "" : "s"}`;
    };
    inp.oninput = fill; fill();
  });
  const r = await modal("Open which app?", body, [["Cancel", "", null], ["Browse files…", "", "browse"]]);
  seen.disconnect();
  if (r === "browse") return await api.pick_program();
  return chosen;
}

/* theme presets + a custom one (base, background, accent) */
function themePicker() {
  const cur = OLD_THEME[S.settings.theme] || S.settings.theme, t = themeDef();
  const swatch = (id, d) => h("button", { class: "theme-sw" + (cur === id ? " on" : ""), title: d.name, onclick: async () => { await setTheme(id); openSettings(); } },
    h("span", { class: "tsw", style: `background:${d.bg || (d.base === "light" ? "#FFFFFF" : "#0B0A12")}` }, h("i", { style: `background:${d.accent}` })), h("small", {}, d.name));
  const c = S.settings.custom_theme || { base: t.base, bg: t.bg || (t.base === "light" ? "#FFFFFF" : "#0B0A12"), text: t.text || (t.base === "light" ? "#14201B" : "#EEEAF8"), accent: t.accent };
  const upd = async patch => { const n = { ...c, ...patch }; if (patch.base) { n.bg = patch.base === "light" ? "#FFFFFF" : "#0B0A12"; n.text = patch.base === "light" ? "#14201B" : "#EEEAF8"; } await setTheme("custom", n); openSettings(); };
  const color = (k, label) => h("label", { class: "cpick" }, h("input", { type: "color", value: c[k], onchange: e => upd({ [k]: e.target.value }) }), label);
  return h("div", {},
    h("div", { class: "theme-grid" }, Object.entries(THEMES).map(([id, d]) => swatch(id, d)), swatch("custom", { name: "Custom", ...c })),
    cur === "custom" ? h("div", { class: "set-row" }, h("div", {}, "Custom", h("small", {}, "Pick a base, a background, text and an accent")),
      h("div", { class: "custom-theme" },
        h("div", { class: "seg" }, ["dark", "light"].map(b => h("button", { class: c.base === b ? "on" : "", onclick: () => upd({ base: b }) }, b[0].toUpperCase() + b.slice(1)))),
        color("bg", "Background"), color("text", "Text"), color("accent", "Accent"))) : null);
}

/* closing: keep the hotkeys running in a tiny window-less copy, or quit */
async function closeApp() {
  let how = S.settings.close_action;
  if (how !== "background" && how !== "quit") {
    const remember = h("input", { type: "checkbox" });
    how = await modal("Close Wheretago's Macros?", h("div", { style: "color:var(--dim);margin:6px 0 16px;display:grid;gap:10px" },
      h("p", {}, "Keep running in the background: the window closes and hotkeys, mouse buttons and triggers keep working. "
        + "It uses a few MB and has no taskbar button; it shows in Task Manager as WheretagoMacro. Open the app again to get the window back."),
      h("label", { style: "display:flex;gap:8px;align-items:center" }, remember, "Remember my choice (change it in Settings)")),
      [["Cancel", "", null], ["Quit", "", "quit"], ["Run in background", "primary", "background"]]);
    if (!how) return;
    if (remember.checked) S.settings = await api.save_settings({ close_action: how });
  }
  await api.win_close(how);
}

/* ---------------- console: steps, errors, triggers, live variables, pause / step ----------------
   Closed, it costs nothing: the app sends variables and log lines only while it's open. */
const CON = { lines: [], vars: {}, paused: null, state: "Idle" };
const conOpen = () => !$("#console").hidden;
function setConsole(on, quiet) {
  api.set_console(on);   // always starts closed: opening it is a per-session choice
  $("#console").hidden = !on; $("#consoleBtn").classList.toggle("on", on);
  if (on) renderConsole(); else { CON.lines = []; CON.vars = {}; }
}
function conLog(kind, text) {
  if (!conOpen()) return;
  CON.lines.push([new Date().toLocaleTimeString([], { hour12: false }), kind, text]);
  if (CON.lines.length > 300) CON.lines.splice(0, CON.lines.length - 300);
  clearTimeout(CON.t); CON.t = setTimeout(renderConsole, 60);   // batch fast steps into one redraw
}
function stepLabel(data) {
  if (data == null) return "";
  if (typeof data === "string" || data.node) { const n = S.macro?.graph && gNode(data.node || data); return n ? (n.type === "bgroup" ? n.name : S.types[n.type]?.label || n.type) : "a block"; }
  const i = typeof data === "number" ? data : data.i, s = S.macro?.steps?.[i];
  return s ? `#${i + 1} ${S.types[s.type]?.label || s.type}` : `step ${i + 1}`;
}
function renderConsole() {
  const el = $("#console"); if (el.hidden) return;
  const playing = !!S.playingId;
  const btn = (label, icon, title, fn, on) => h("button", { class: on ? "on" : "", title, disabled: !playing, onclick: fn }, ic(icon), label);
  const log = h("div", { class: "con-log" }, CON.lines.length ? CON.lines.map(([t, k, x]) => h("div", { class: "con-l k-" + k }, h("span", { class: "t" }, t), x))
    : h("div", { class: "hint" }, "Play a macro: its steps, errors, triggers and messages show here. Right-click a block > Pause here to stop on it."));
  const vars = Object.entries(CON.vars);
  el.replaceChildren(
    h("div", { class: "con-head" }, h("b", {}, "Console"), h("span", { class: "con-state" + (CON.paused != null ? " paused" : playing ? " live" : "") }, CON.paused != null ? `Paused before ${stepLabel(CON.paused)}` : playing ? "Running" : "Idle"),
      h("span", { class: "grow" }),
      CON.paused != null ? btn("Resume", "play", "Carry on", () => api.pause(false)) : btn("Pause", "pause", "Pause before the next block", () => api.pause(true)),
      btn("Step", "jump", "Run one block, then pause again", () => api.step_once()),
      h("button", { title: "Clear the log", onclick: () => { CON.lines = []; renderConsole(); } }, ic("trash"), "Clear"),
      h("button", { title: "Close the console (it stops costing anything)", onclick: () => setConsole(false) }, ic("x"))),
    h("div", { class: "con-body" }, log,
      h("div", { class: "con-vars" }, h("div", { class: "con-vh" }, "Variables"), vars.length
        ? h("table", {}, vars.map(([k, v]) => h("tr", {}, h("td", {}, k), h("td", { title: String(v) }, v === null ? "–" : String(v)))))
        : h("div", { class: "hint" }, playing ? "No variables yet" : "Shown while a macro plays"))));
  log.scrollTop = log.scrollHeight;
}

/* ---------------- engine events ---------------- */
window.onHub = ({ kind, data }) => {
  if (conOpen()) {
    if (kind === "playing") { CON.vars = {}; CON.paused = null; conLog("run", `▶ Started "${data.name}"`); }
    else if (kind === "step") conLog("step", (S.playingSelf ? stepLabel(data) : "step") + (data.loop ? ` · loop ${data.loop + 1}` : ""));
    else if (kind === "done") { CON.paused = null; conLog(data ? "err" : "run", data ? `✖ ${typeof data === "string" ? data : (data.step != null ? stepLabel(typeof data.step === "string" ? { node: data.step } : data.step) + ": " : "") + data.msg}` : "■ Finished"); }
    else if (kind === "triggered") conLog("trig", `⚡ Trigger (${data.type}) started "${data.name}"`);
    else if (kind === "vars") { CON.vars = data; clearTimeout(CON.t); CON.t = setTimeout(renderConsole, 60); }
    else if (kind === "log") conLog(data.level === "error" ? "err" : "warn", data.msg);
    else if (kind === "notice") conLog("warn", data);
    else if (kind === "failsafe") conLog("err", "Stopped: mouse hit the top-left corner (fail-safe)");
    else if (kind === "paused") { CON.paused = data; if (data != null) conLog("pause", `⏸ Paused before ${stepLabel(typeof data === "string" ? { node: data } : data)}`); else renderConsole(); }
  } else if (kind === "paused" && data != null) toast("Paused at a pause point · open the Console to resume or step");
  if (kind === "countdown") setStatus("rec", `Recording in ${data}...`);
  else if (kind === "countdown_play") setStatus("play", `Starting in ${data}...`);
  else if (kind === "stats") {
    if (S.macro && S.macro.id === data.id) { S.macro.stats = data.stats; renderMeta(); }
    const it = S.macros.find(x => x.id === data.id); if (it) { it.runs = data.stats.runs; it.last = data.stats.last; }
  }
  else if (kind === "notice") toast(data, true);
  else if (kind === "failsafe") toast("Stopped: mouse hit the top-left corner (fail-safe)", true);
  else if (kind === "triggered") toast(`Trigger started "${data.name}"`);
  else if (kind === "recording") setStatus("rec", "Recording · 0 events");
  else if (kind === "rec_count") setStatus("rec", `Recording · ${data} events`);
  else if (kind === "recorded") {
    setStatus("", "Ready");
    if (!data.length) return toast("Nothing recorded");
    if (nodeView()) { appendChain(data); return toast(`Recorded ${data.length} blocks, wired in after the selected one · Ctrl+Z to undo`); }
    const at = S.open >= 0 ? S.open + 1 : S.sel.size ? Math.max(...S.sel) + 1 : S.macro.steps.length;
    S.macro.steps.splice(at, 0, ...data); S.sel = new Set(data.map((_, k) => at + k)); S.open = -1;
    save(); renderSteps();
    $("#steps").children[at]?.scrollIntoView({ block: "nearest" });
    toast(`Recorded ${data.length} steps` + (at < S.macro.steps.length - data.length ? ` · inserted at #${at + 1}` : "") + " · Ctrl+Z to undo");
  } else if (kind === "playing") {
    S.playingId = data.id; S.playingSelf = S.macro && data.id === S.macro.id;
    setStatus("play", `Playing · ${data.name}`); renderList();
  }
  else if (kind === "step") {
    if (!S.playingSelf) return;
    if (data.node && nodeView()) return graphStep(data.node);
    if (data.node) data.i = S.macro.steps.findIndex(s => s.id === data.node);
    S.now = data.i; setStatus("play", `Playing · step ${data.i + 1}` + (data.loop ? ` · loop ${data.loop + 1}` : ""));
    document.querySelectorAll(".row").forEach((r, i) => r.classList.toggle("now", i === data.i));
  } else if (kind === "done") {
    S.now = -1; S.playingId = null; setStatus("", "Ready"); renderList(); graphStep(null);
    document.querySelectorAll(".row.now, .row.err").forEach(r => r.classList.remove("now", "err"));
    if (data) {
      const msg = typeof data === "string" ? data : data.msg, at = data.step;
      if (typeof at === "string" && S.playingSelf && nodeView()) toast(`${graphError(at)}: ${msg}`, true);
      else if (at != null && S.playingSelf) {
        const k = typeof at === "string" ? S.macro.steps.findIndex(s => s.id === at) : at;
        const row = $("#steps").children[k];
        if (row) { row.classList.add("err"); row.scrollIntoView({ block: "nearest" }); }
        toast(`Step ${k + 1}: ${msg}`, true);
      } else toast(msg, true);
    }
  }
};
function loadTypes(list) { S.typeList = list; S.types = Object.fromEntries(list.map(t => [t.id, t])); }

/* ---------------- wiring ---------------- */
async function imported(m) {
  if (!m) return;
  if (m.risk && !await modal("Check this macro", h("p", { style: "color:var(--dim);margin:6px 0 16px" },
      `"${m.name}": ${m.risk} Keep it only if you trust who sent it. Its triggers were removed.`),
      [["Delete it", "", false], ["Keep it", "danger", true]])) {
    S.macros = await api.delete_macro(m.id); renderList(); toast(`Deleted "${m.name}"`); return;
  }
  S.macros = await api.list_macros(); await openMacro(m.id); toast(`Imported "${m.name}"`);
}
function wire() {
  document.querySelectorAll("[data-ic]").forEach(el => el.prepend(ic(el.dataset.ic)));
  $("#min").onclick = () => api.win_minimize();
  $("#help").onclick = openHelp;
  $("#close").onclick = closeApp;
  $("#pin").onclick = async e => e.currentTarget.classList.toggle("on", await api.win_pin(!e.currentTarget.classList.contains("on")));
  const full = async () => { const on = await api.win_fullscreen(); $("#full").classList.toggle("on", on); $("#full").replaceChildren(ic(on ? "minimize2" : "maximize")); document.body.classList.toggle("full", on); };
  // resize from any edge or corner (the window has no Windows frame of its own)
  for (const d of ["n", "s", "e", "w", "ne", "nw", "se", "sw"])
    document.body.append(h("div", { class: "rz rz-" + d, onmousedown: e => { if (e.button === 0) { e.preventDefault(); api.win_resize(d); } } }));
  $("#full").onclick = full;
  $("#newMacro").onclick = newMacro;
  $("#importMacro").onclick = async () => imported(await api.import_macros());
  const takeOpened = async () => { for (const m of await api.take_opened()) await imported(m); };   // double-clicked .wmacro files
  window.addEventListener("focus", takeOpened);
  takeOpened();
  $("#search").oninput = renderList;
  $("#hkBtn").onclick = e => { e.stopPropagation(); togglePop(e.currentTarget, $("#hkPop"), renderHotkeyPop); };
  $("#pbBtn").onclick = e => { e.stopPropagation(); togglePop(e.currentTarget, $("#pbPop"), renderPlaybackPop); };
  $("#trigBtn").onclick = e => { e.stopPropagation(); togglePop(e.currentTarget, $("#trigPop")); renderTriggers(); };
  $("#recCfg").onclick = e => { e.stopPropagation(); togglePop(e.currentTarget, $("#recPop"), renderRecPop); };
  $("#addBtn").onclick = e => {
    e.stopPropagation(); const menu = $("#addMenu"); menu.classList.remove("floating"); menu.style.left = menu.style.top = "";
    togglePop(e.currentTarget, menu, () => renderAddMenu(nodeView() ? type => {
      if (S.types[type].pure || type === "start") { const r = $("#graph").getBoundingClientRect(); addNode(type, toWorld(r.left + r.width / 3, r.top + r.height / 3)); }
      else appendChain([type === "repeat" || type === "for_rows" ? (({ start, end, ...s }) => s)(defaults(type)) : defaults(type)]);
    } : null));
  };
  graphMouse();
  $("#tidyBtn").onclick = tidyUp;
  $("#consoleBtn").onclick = () => setConsole(!conOpen());
  document.querySelectorAll("#viewSeg button").forEach(b => (b.onclick = async () => {
    const want = b.dataset.view;
    if (S.inner) { S.innerFrom = want; return leaveGroup(); }
    if ((want === "nodes") === nodeView()) return;
    save(false);
    G.sel.clear(); S.open = -1; S.sel.clear(); S.simple = null;
    if (want === "nodes" && !S.macro.graph) {   // first time: the list becomes a graph; both views show it from now on
      S.undo.push(snap()); S.macro = await api.to_graph(S.macro); S.last = snap();
    }
    if (want === "list" && plainGraph()) {   // nothing a list can't say: back to a classic step list
      S.undo.push(snap()); S.macro.steps = simpleRows().map(({ id, pos, dock, dockPort, grp, mini, bp, ...st }) => st);
      delete S.macro.graph; delete S.macro.view; S.simple = null; S.last = snap(); save(false); renderSteps();
      return toast("Classic list again · Ctrl+Z to undo");
    }
    S.macro.view = want; save(false);
    renderSteps(); if (want === "nodes") fitView();
    if (want === "list") toast("Branches and value wires stay: they show as badges on the steps");
  }));
  document.querySelectorAll(".pop").forEach(p => (p.onclick = e => e.stopPropagation()));
  document.addEventListener("click", closePops);
  document.addEventListener("contextmenu", e => { if (!e.defaultPrevented && !e.target.closest("input")) e.preventDefault(); });
  $("#openDlc").onclick = openDlc;
  $("#openSettings").onclick = openSettings;
  $("#drawerClose").onclick = closeDrawer;
  $("#drawer").onclick = e => { if (e.target.id === "drawer") closeDrawer(); };
  $("#macroName").oninput = e => { S.macro.name = e.target.value; save(false); };
  $("#macroName").onkeydown = e => { if (e.key === "Enter") e.target.blur(); };
  $("#btnRec").onclick = async () => {
    if ($("#btnRec").classList.contains("live")) await api.stop_record(); else { await api.set_current(S.macro); await api.start_record(); }
  };
  $("#btnPlay").onclick = () => $("#btnPlay").classList.contains("stopping") ? api.stop()
    : (S.macro.graph ? S.macro.graph.nodes.length > 1 : S.macro.steps.length) ? api.play_ui(S.macro) : toast("Nothing to play yet");
  window.addEventListener("keydown", e => {
    if (e.key === "F11") { e.preventDefault(); return full(); }
    if (e.target.closest("input")) return;
    const k = e.key.toLowerCase();
    if (nodeView() && !(e.ctrlKey && ["z", "n"].includes(k)) && graphKey(e)) return;
    if (e.ctrlKey && k === "z" && S.undo.length) {
      unsnap(S.undo.pop()); S.open = -1; S.sel.clear(); G.sel.clear(); save(false); renderSteps();
    } else if (e.ctrlKey && (k === "c" || k === "x") && (S.sel.size || S.open >= 0)) copySteps(k === "x");
    else if (e.ctrlKey && k === "v") {
      let steps = S.clip;
      try { steps ||= JSON.parse(localStorage.getItem("wma-clip") || "null"); } catch {}
      if (!steps?.length) return toast("Nothing copied yet");
      if (nodeView()) return appendChain(structuredClone(steps));
      const at = S.open >= 0 ? S.open + 1 : S.sel.size ? Math.max(...S.sel) + 1 : S.macro.steps.length;
      S.macro.steps.splice(at, 0, ...structuredClone(steps));
      S.sel = new Set(steps.map((_, j) => at + j)); S.open = -1; save(); renderSteps();
      $("#steps").children[at]?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Delete" && S.sel.size) deleteSelected();
    else if (e.ctrlKey && k === "a" && S.macro.steps.length) {
      e.preventDefault(); S.sel = new Set(S.macro.steps.map((_, i) => i)); S.open = -1; renderSteps();
    } else if (e.ctrlKey && k === "d" && (S.sel.size || S.open >= 0)) {
      e.preventDefault(); const idx = S.sel.size ? [...S.sel].sort((a, b) => a - b) : [S.open];
      const c = idx.map(i => structuredClone(S.macro.steps[i])); const at = idx[idx.length - 1] + 1;
      S.macro.steps.splice(at, 0, ...c); S.sel = new Set(c.map((_, j) => at + j)); S.open = -1; save(); renderSteps();
    } else if (e.ctrlKey && k === "n") { e.preventDefault(); newMacro(); }
    else if (e.key === "F2" && S.macro) { const el = $(".m-item.on"); if (el) renameInline(S.macros.find(x => x.id === S.macro.id), el); }
    else if (e.key === "Escape") { closePops(); closeDrawer(); if (S.sel.size) { S.sel.clear(); S.open = -1; renderSteps(); } else if (S.inner) leaveGroup(); }
  });
}

async function boot() {
  api = window.pywebview.api;
  const b = await api.bootstrap();
  S.version = (await api.app_info()).version;
  loadTypes(b.types); S.trigTypes = b.triggers || []; S.settings = b.settings; S.macros = b.macros; S.dlc = b.dlc;
  applyTheme();
  $("#dlcCount").textContent = S.dlc.filter(d => d.enabled).length;
  wire(); renderTemplates(); renderRecCfg();
  const last = S.macros.find(m => m.id === S.settings.last_macro);
  if (!S.macros.length) await newMacro(); else await openMacro((last || S.macros[0]).id);
}
if (window.pywebview?.api) boot(); else window.addEventListener("pywebviewready", boot);
