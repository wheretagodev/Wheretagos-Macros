"use strict";
/* Node editor: blocks joined by wires, like signals.
   Flow goes down (bottom output -> top input); values go across (right output -> a field on the left).
   Drag from an output to a block to connect · drop on empty space to add a block there ·
   right-click or Alt+click a wire to delete it · drag the background to pan · wheel to zoom. */

const G = { sel: new Set(), view: { x: 40, y: 20, z: 1 }, drag: null, now: null, scope: null, anchor: null, mouse: [0, 0] };
const gNodes = () => S.macro.graph.nodes;
const gWires = () => S.macro.graph.wires;
const gNode = id => gNodes().find(n => n.id === id);
const gType = n => S.types[n.type] || { id: n.type, label: n.type, group: "dlc", fields: [], outs: [["out", "Next"]], values: [] };
const isFlowIn = p => p === "in";
/* groups: a Group block holds blocks (n.grp = its id). The canvas shows one level at a time (G.scope). The player never
   sees groups: wires still join the real blocks, so a group is only a way to fold blocks away. */
const vis = n => (n.grp || null) === (G.scope || null);
const vNodes = () => gNodes().filter(vis);
const isGroup = n => n?.type === "bgroup";
function members(gid, deep) {   // blocks inside a group (deep: inside nested groups too)
  const out = gNodes().filter(n => n.grp === gid);
  return deep ? out.flatMap(n => [n, ...(isGroup(n) ? members(n.id, true) : [])]) : out;
}
function proxy(id) {   // the block that stands for `id` on this level: itself, or the group it's folded into
  let m = gNode(id), seen = 0;
  while (m && !vis(m) && seen++ < 50) m = m.grp ? gNode(m.grp) : null;
  return m && vis(m) ? m.id : null;
}
let gSeq = 0;
const gNewId = () => { let id; do id = "n" + Date.now().toString(36) + (gSeq++).toString(36); while (gNode(id)); return id; };

/* fields a value wire can land in (point fields offer X and Y separately) */
function wireableFields(t) {
  const out = [];
  for (const f of t.fields || []) {
    if (f.out || !f.type) continue;
    if (f.type === "point") f.keys.forEach((k, i) => out.push([k, `${f.label} ${"XY"[i]}`]));
    else if (["number", "text", "key"].includes(f.type)) out.push([f.key, f.label.replace(/\s*\(.*\)$/, "")]);
  }
  return out;
}

function renderGraph() {
  const wrap = $("#graph");
  const m = S.macro;
  if (!m.graph) return;
  const world = h("div", { class: "g-world", style: `transform:translate(${G.view.x}px,${G.view.y}px) scale(${G.view.z})` });
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "g-wires");
  for (const c of m.graph.notes || []) world.append(renderComment(c));   // behind wires and blocks
  world.append(svg);
  if (G.scope && !gNode(G.scope)) G.scope = null;
  checkDocks();
  for (const n of vNodes()) {
    if (n.dock && !isSide(n)) continue;                    // drawn inside its stack
    const below = stackOf(n);
    if (below.length === 1) { const el = renderNode(n); if (isSide(n)) el.classList.add("side-docked"); world.append(el); continue; }
    world.append(h("div", { class: "g-stack" + (isSide(n) ? " side-docked" : ""), "data-root": n.id, style: `left:${n.pos[0]}px;top:${n.pos[1]}px` },
      below.map((b, i) => { const el = renderNode(b); el.style.left = el.style.top = ""; if (i < below.length - 1) el.classList.add("has-below"); if (i) el.classList.add("docked"); return el; })));
  }
  const insp = h("div", { class: "g-insp" + (G.sel.size === 1 ? "" : " idle") });
  const hint = h("div", { class: "g-hint" }, "Drag empty space to select · middle/right-drag or Space+drag pans · Ctrl+F finds · right-click for more");
  const sc = G.scope && gNode(G.scope);
  const bar = sc ? h("div", { class: "g-scope" }, h("button", { onclick: leaveScope, title: "Back (Esc)" }, "← Back"),
    h("span", {}, "Inside group ", h("b", {}, sc.name || "Group"), " · its blocks still play in place")) : null;
  wrap.replaceChildren(world, hint, insp, ...(bar ? [bar] : []), ...(S.settings.minimap === false ? [] : [h("canvas", { class: "g-mini", width: 180, height: 120, title: "Minimap: click or drag to move the view", onmousedown: miniDown })]));
  if (G.search) wrap.append(G.search.el);
  requestAnimationFrame(() => {
    layoutSides();
    for (const n of vNodes()) if (n.dock && !isSide(n)) { const r = $(`.g-node[data-id="${n.id}"]`)?.getBoundingClientRect(); if (r) n.pos = toWorld(r.left, r.top).map(Math.round); }   // keep docked bricks' pos real
    drawWires(); renderInspector(); drawMini();
  });
  renderMeta();
}

/* ---------- Lego stacks: a block docked under another one ("dock" = the block above), joined by that block's Next ---------- */
/* A block's main output (Next / Yes / Loop) stacks a block under it; each other output (No, Not found, Then do...)
   holds one block to its right. So a block takes as many side bricks as it has extra outputs. */
const canHost = n => !!primaryPort(n);
const canDock = n => !gType(n).pure && n.type !== "start" && !isGroup(n);
const sidePorts = n => (gType(n).outs || []).map(([p]) => p).filter(p => p !== primaryPort(n));
const dockPortOf = n => n.dockPort || primaryPort(gNode(n.dock) || {});
const isSide = n => !!(n.dock && n.dockPort && gNode(n.dock) && n.dockPort !== primaryPort(gNode(n.dock)));
const dockedOn = (id, port) => gNodes().find(n => n.dock === id && dockPortOf(n) === (port || primaryPort(gNode(id) || {})));
function checkDocks() {   // a dock only stands while its wire does (list edits, unlinking...)
  const seen = new Set();
  for (const n of gNodes()) {
    if (!n.dock) continue;
    const up = gNode(n.dock), port = up && dockPortOf(n), key = n.dock + "/" + port;
    if (!up || !port || !(gType(up).outs || []).some(([p]) => p === port) || seen.has(key) || (up.grp || null) !== (n.grp || null)
      || !gWires().some(w => w.from[0] === up.id && w.from[1] === port && w.to[0] === n.id && isFlowIn(w.to[1]))) { delete n.dock; delete n.dockPort; }
    else seen.add(key);
  }
}
function stackOf(n) { const out = [n]; let c; while ((c = dockedOn(out.at(-1).id)) && !isSide(c) && !out.includes(c)) out.push(c); return out; }
function stackRoot(n) { let r = n, seen = new Set(); while (r.dock && gNode(r.dock) && !seen.has(r.id)) { seen.add(r.id); r = gNode(r.dock); } return r; }
function treeOf(n) { const out = [n]; for (let i = 0; i < out.length; i++) gNodes().filter(c => c.dock === out[i].id && !out.includes(c)).forEach(c => out.push(c)); return out; }
function undock(n) {
  const up = gNode(n.dock); if (!up) return;
  const port = dockPortOf(n);
  delete n.dock; delete n.dockPort;
  return gWires().find(w => w.from[0] === up.id && w.from[1] === port && w.to[0] === n.id);   // kept: now drawn as a string
}
/* side bricks sit right of their block, next to each other in output order */
function layoutSides() {
  const el = id => $(`.g-stack[data-root="${id}"]`) || $(`.g-node[data-id="${id}"]`);
  const order = []; for (const n of vNodes()) if (!n.dock) order.push(...treeOf(n));
  for (const up of order) {
    const sides = sidePorts(up).map(p => gNodes().find(c => c.dock === up.id && isSide(c) && c.dockPort === p)).filter(Boolean);
    if (!sides.length) continue;
    const r = $(`.g-node[data-id="${up.id}"]`)?.getBoundingClientRect(); if (!r) continue;
    let [x, y] = toWorld(r.right, r.top); x += (gType(up).values || []).length ? 26 : 6;   // room for value outputs on the right edge
    for (const c of sides) {
      c.pos = [Math.round(x), Math.round(y)];
      const e = el(c.id); if (!e) continue;
      e.style.left = c.pos[0] + "px"; e.style.top = c.pos[1] + "px";
      x += e.getBoundingClientRect().width / G.view.z + 6;
    }
  }
}
/* where a dragged stack would snap: under a block (its main output) or right of it (a free other output) */
function snapTarget(root) {
  if (!canDock(root)) return null;
  const mine = new Set(treeOf(root).map(b => b.id)), bottom = stackOf(root).at(-1);
  for (const t of vNodes()) {
    if (mine.has(t.id) || isGroup(t)) continue;
    const el = $(`.g-node[data-id="${t.id}"]`); if (!el) continue;
    const r = el.getBoundingClientRect(), [x, y] = toWorld(r.left, r.bottom), [rx, ry] = toWorld(r.right, r.top);
    if (canHost(t) && Math.abs(root.pos[0] - x) < 50 && Math.abs(root.pos[1] - y) < 36 && (!dockedOn(t.id) || canHost(bottom))) return { t, port: primaryPort(t) };
    const free = sidePorts(t).find(p => !gNodes().some(c => c.dock === t.id && dockPortOf(c) === p));
    if (free && Math.abs(root.pos[0] - rx) < 50 && Math.abs(root.pos[1] - ry) < 40) return { t, port: free };
  }
  return null;
}
function snapOnto(root, { t, port }) {
  const bottom = stackOf(root).at(-1), bp = primaryPort(bottom), under = dockedOn(t.id, port);
  const old = flowTargets(t.id, port);
  S.macro.graph.wires = gWires().filter(w => !(w.from[0] === t.id && w.from[1] === port && isFlowIn(w.to[1])));
  gWires().push({ from: [t.id, port], to: [root.id, "in"] });
  root.dock = t.id;
  if (port !== primaryPort(t)) root.dockPort = port; else delete root.dockPort;
  if (bp && !flowTargets(bottom.id, bp).length) {   // what came after t now comes after the stack
    for (const o of old.filter(o => o !== root.id)) gWires().push({ from: [bottom.id, bp], to: [o, "in"] });
    if (under && under !== root) { under.dock = bottom.id; delete under.dockPort; }
  } else if (under) { delete under.dock; delete under.dockPort; }
}

function renderNode(n) {
  if (isGroup(n)) return renderGroup(n);
  const t = gType(n);
  const wiredIn = gWires().filter(w => w.to[0] === n.id && !isFlowIn(w.to[1]));
  const el = h("div", {
    class: `g-node g-${isCore(t.group) ? t.group : t.pure ? "val" : "dlc"}${G.sel.has(n.id) ? " sel" : ""}${n.enabled === false ? " off" : ""}${G.now === n.id ? " now" : ""}${t.pure ? " pure" : ""}${n.mini ? " mini" : ""}${n.bp ? " bp" : ""}`,
    "data-id": n.id, style: `left:${n.pos[0]}px;top:${n.pos[1]}px`,
    onmousedown: e => nodeDown(e, n),
    oncontextmenu: e => { e.preventDefault(); e.stopPropagation(); nodeMenu(n, e.clientX, e.clientY); },
    ondblclick: e => { e.stopPropagation(); if (n.type === "group") return enterGroup(n); if (n.mini) { n.mini = false; save(); } G.sel = new Set([n.id]); renderGraph(); },
  });
  if (!t.pure && n.type !== "start") el.append(h("span", { class: "port in", "data-port": "in", title: "Flow in" }));
  el.append(h("div", { class: "g-title" }, h("span", { class: "chip" }, stepIcon(t)), h("span", { class: "g-lbl" }, t.label),
    n.delay ? h("span", { class: "g-wait", title: "Wait before" }, "+" + fmtMs(n.delay)) : null));
  const sum = n.mini ? null : summary(n);
  if (sum?.textContent.trim()) el.append(h("div", { class: "g-sum" }, sum));
  if (n.note && !n.mini) el.append(h("div", { class: "g-note" }, n.note));
  // value inputs that are wired (shown on the left edge)
  for (const w of wiredIn) {
    const lbl = (wireableFields(t).find(([k]) => k === w.to[1]) || [w.to[1], w.to[1]])[1];
    el.append(h("div", { class: "vrow in" }, h("span", { class: "port vin", "data-port": w.to[1], title: lbl }), lbl));
  }
  // value outputs (right edge)
  for (const v of t.values || []) el.append(h("div", { class: "vrow out" }, v, h("span", { class: "port vout", "data-port": v, title: `Drag "${v}" into a field of another block`, onmousedown: e => portDown(e, n, v, "value") })));
  // flow outputs (bottom edge)
  const outs = t.outs || [];
  const joint = p => gNodes().some(c => c.dock === n.id && dockPortOf(c) === p);   // a brick is docked on this output
  if (outs.length) el.append(h("div", { class: "g-outs" }, outs.map(([p, label]) =>
    h("span", { class: "out-wrap" }, outs.length > 1 && !n.mini ? h("small", {}, label) : null,
      h("span", { class: `port out p-${p}${joint(p) ? " joint" : ""}`, "data-port": p, title: `${label}: drag to the block that runs next (to several to run them at once)`, onmousedown: e => portDown(e, n, p, "flow") })))));
  return el;
}
/* a Group block: a folder of blocks. Wires into or out of it attach to its edges */
function renderGroup(n) {
  const inside = members(n.id, true), ids = new Set(inside.map(m => m.id));
  const val = gWires().filter(w => !isFlowIn(w.to[1]));
  const vin = val.some(w => ids.has(w.to[0]) && !ids.has(w.from[0])), vout = val.some(w => ids.has(w.from[0]) && !ids.has(w.to[0]));
  return h("div", {
    class: `g-node g-group${G.sel.has(n.id) ? " sel" : ""}${inside.some(m => m.id === G.now) ? " now" : ""}`, "data-id": n.id,
    style: `left:${n.pos[0]}px;top:${n.pos[1]}px`, title: "Double-click to open the group",
    onmousedown: e => nodeDown(e, n),
    oncontextmenu: e => { e.preventDefault(); e.stopPropagation(); nodeMenu(n, e.clientX, e.clientY); },
    ondblclick: e => { e.stopPropagation(); enterScope(n); },
  }, h("span", { class: "port in", "data-port": "in" }), vin ? h("span", { class: "port vin", "data-port": "*" }) : null, vout ? h("span", { class: "port vout", "data-port": "*" }) : null,
    h("div", { class: "g-title" }, h("span", { class: "chip" }, ic("folder")), h("span", { class: "g-lbl" }, n.name || "Group"),
      h("span", { class: "g-wait" }, `${inside.filter(m => !isGroup(m)).length} blocks`)),
    h("div", { class: "g-outs" }, h("span", { class: "out-wrap" }, h("span", { class: "port out p-out", "data-port": "out" }))));
}
function enterScope(n) { G.scope = n.id; G.sel.clear(); renderGraph(); fitView(); }
function leaveScope() { const g = gNode(G.scope); G.scope = g?.grp || null; G.sel = new Set(g ? [g.id] : []); renderGraph(); fitView(); }
function groupSelected() {
  const ids = [...G.sel].filter(id => gNode(id) && vis(gNode(id)) && gNode(id).type !== "start");
  if (ids.length < 1) return toast("Select the blocks to group first (Ctrl+click or drag a box)");
  const all = [...new Set(ids.flatMap(id => treeOf(gNode(id)).map(b => b.id)))].map(gNode);   // whole stacks go in
  const g = { id: gNewId(), type: "bgroup", name: "Group", pos: [Math.min(...all.map(n => n.pos[0])), Math.min(...all.map(n => n.pos[1]))] };
  if (G.scope) g.grp = G.scope;
  all.forEach(n => (n.grp = g.id));
  gNodes().push(g); G.sel = new Set([g.id]); save(); renderGraph();
  toast(`Grouped ${all.length} blocks · double-click to open · Ctrl+Shift+G ungroups`);
}
function ungroup(g) {
  const ms = members(g.id);
  ms.forEach(n => { if (g.grp) n.grp = g.grp; else delete n.grp; });
  S.macro.graph.nodes = gNodes().filter(n => n !== g);
  G.sel = new Set(ms.map(n => n.id)); save(); renderGraph(); toast("Ungrouped · Ctrl+Z to undo");
}

/* comments: sticky notes / frames on the canvas. Kept in graph.notes, so the player never sees them */
function renderComment(c) {
  const el = h("div", { class: "g-comment", style: `left:${c.pos[0]}px;top:${c.pos[1]}px;width:${c.w}px;height:${c.h}px` });
  const head = h("div", { class: "g-c-head", title: "Drag to move (blocks inside move with it)",
    onmousedown: e => { if (e.button === 0 && !e.target.closest("button")) commentDrag(e, c); } },
    h("span", {}, "Comment"), h("button", { title: "Delete comment", onclick: () => { S.macro.graph.notes = S.macro.graph.notes.filter(x => x !== c); save(); renderGraph(); toast("Comment deleted · Ctrl+Z to undo"); } }, ic("x")));
  const txt = h("textarea", { placeholder: "Write a note…", onchange: e => { c.text = e.target.value; save(); } });
  txt.value = c.text || "";
  el.append(head, txt);
  el.onmouseup = () => { if (el.offsetWidth !== c.w || el.offsetHeight !== c.h) { c.w = el.offsetWidth; c.h = el.offsetHeight; save(); } };   // CSS resize handle
  return el;
}
function addComment(at) {
  const notes = S.macro.graph.notes ||= [];
  notes.push({ id: gNewId(), pos: at.map(v => Math.round(v / 10) * 10), w: 260, h: 140, text: "" });
  save(); renderGraph();
  setTimeout(() => [...document.querySelectorAll("#graph .g-comment textarea")].at(-1)?.focus(), 0);
}
function commentDrag(e, c) {
  e.stopPropagation(); e.preventDefault();
  const start = toWorld(e.clientX, e.clientY), o = [...c.pos];
  const inside = gNodes().filter(n => n.pos[0] >= c.pos[0] && n.pos[1] >= c.pos[1] && n.pos[0] < c.pos[0] + c.w && n.pos[1] < c.pos[1] + c.h).map(n => [n, [...n.pos]]);
  let moved = false;
  G.drag = { move: ev => {
    const p = toWorld(ev.clientX, ev.clientY), dx = Math.round((p[0] - start[0]) / 10) * 10, dy = Math.round((p[1] - start[1]) / 10) * 10;
    moved = true; c.pos = [o[0] + dx, o[1] + dy];
    for (const [n, np] of inside) n.pos = [np[0] + dx, np[1] + dy];
    renderGraph();
  }, up: () => { if (moved) save(); } };
}

/* ---------- coordinates ---------- */
function toWorld(cx, cy) {
  const r = $("#graph").getBoundingClientRect();
  return [(cx - r.left - G.view.x) / G.view.z, (cy - r.top - G.view.y) / G.view.z];
}
function portPos(nid, port, side) {
  const el = $(`.g-node[data-id="${nid}"] .port[data-port="${CSS.escape(port)}"]${side ? "." + side : ""}`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return toWorld(r.left + r.width / 2, r.top + r.height / 2);
}
function wirePath(a, b, flow) {
  if (flow) {
    const dy = Math.max(40, Math.abs(b[1] - a[1]) / 2);
    return `M${a[0]},${a[1]} C${a[0]},${a[1] + dy} ${b[0]},${b[1] - dy} ${b[0]},${b[1]}`;
  }
  const dx = Math.max(40, Math.abs(b[0] - a[0]) / 2);
  return `M${a[0]},${a[1]} C${a[0] + dx},${a[1]} ${b[0] - dx},${b[1]} ${b[0]},${b[1]}`;
}
function drawWires(temp) {
  const svg = $("#graph .g-wires"); if (!svg) return;
  svg.replaceChildren();
  const ns = "http://www.w3.org/2000/svg";
  gWires().forEach((w, i) => {
    const flow = isFlowIn(w.to[1]);
    const pa = proxy(w.from[0]), pb = proxy(w.to[0]);
    if (!pa || !pb || pa === pb) return;                                           // inside a folded group, or off this level
    const to = gNode(w.to[0]);
    if (flow && to?.dock === w.from[0] && dockPortOf(to) === w.from[1]) return;      // a Lego joint, no string
    const a = portPos(pa, pa === w.from[0] ? w.from[1] : flow ? "out" : "*", flow ? "out" : "vout"),
      b = portPos(pb, pb === w.to[0] ? w.to[1] : flow ? "in" : "*", flow ? "in" : "vin");
    if (!a || !b) return;
    const d = wirePath(a, b, flow);
    const hit = document.createElementNS(ns, "path");
    hit.setAttribute("d", d); hit.setAttribute("class", "hit");
    hit.addEventListener("mousedown", e => {
      if (e.button !== 0) return;
      e.stopPropagation(); e.preventDefault();
      if (e.altKey) return delWire(i);
      rerouteWire(w, a, b, flow, e);
    });
    hit.addEventListener("contextmenu", e => { e.preventDefault(); e.stopPropagation(); ctxMenu(e.clientX, e.clientY, [{ icon: "trash", label: "Delete wire", danger: true, run: () => delWire(i) }]); });
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", d); p.setAttribute("class", `wire ${flow ? "flow p-" + w.from[1] : "val"}${G.now === w.from[0] ? " live" : ""}`);
    svg.append(p, hit);
  });
  if (temp) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", wirePath(temp.a, temp.b, temp.flow)); p.setAttribute("class", "wire temp");
    svg.append(p);
  }
}
/* Click a wire: the end nearer the click comes loose and follows the mouse; drop it on another block to
   re-plug it there. Dropped on empty space it's removed; a click without moving leaves it as it was. */
function rerouteWire(w, a, b, flow, e) {
  const p = toWorld(e.clientX, e.clientY), sx = e.clientX, sy = e.clientY;
  const loose = Math.hypot(p[0] - a[0], p[1] - a[1]) < Math.hypot(p[0] - b[0], p[1] - b[1]) ? "from" : "to";
  const fixed = loose === "from" ? b : a;
  let moved = false;
  const put = x => { gWires().push(x); };
  G.drag = {
    move: ev => {
      if (!moved && Math.hypot(ev.clientX - sx, ev.clientY - sy) < 5) return;
      if (!moved) { moved = true; S.macro.graph.wires = gWires().filter(x => x !== w); $("#graph").classList.add("rewiring"); }
      const m = toWorld(ev.clientX, ev.clientY);
      drawWires(loose === "from" ? { a: m, b: fixed, flow } : { a: fixed, b: m, flow });
    },
    up: ev => setTimeout(() => {
      $("#graph").classList.remove("rewiring");
      if (!moved) return;
      const id = document.elementFromPoint(ev.clientX, ev.clientY)?.closest(".g-node")?.dataset.id, to = id && gNode(id);
      if (!to) { save(); renderGraph(); return toast("Wire removed · Ctrl+Z to undo"); }
      if (isGroup(to)) { put(w); renderGraph(); return toast("Open the group (double-click) to wire to a block inside it"); }
      if (loose === "to") {   // same output, new block to run / to feed
        if (to.id === w.from[0]) { put(w); return renderGraph(); }
        return connect(gNode(w.from[0]), w.from[1], flow ? "flow" : "value", to, ev);
      }
      // new source: the same output name if the block has it, else its outputs to pick from
      const ports = flow ? (gType(to).outs || []).map(([q, l]) => [q, l]) : (gType(to).values || []).map(v => [v, v]);
      if (!ports.length || to.id === w.to[0]) { put(w); renderGraph(); return toast(flow ? "That block has no flow output" : "That block gives no value"); }
      const plug = q => { gWires().push({ from: [to.id, q], to: [...w.to] }); save(); renderGraph(); };
      const same = ports.find(([q]) => q === w.from[1]);
      if (same || ports.length === 1) return plug((same || ports[0])[0]);
      ctxMenu(ev.clientX, ev.clientY, ports.map(([q, l]) => ({ icon: "link", label: `From: ${l}`, run: () => plug(q) })));
    }, 0),
  };
}
function delWire(i) { gWires().splice(i, 1); save(); renderGraph(); toast("Wire deleted · Ctrl+Z to undo"); }

/* ---------- mouse ---------- */
function nodeDown(e, n) {
  if (e.button !== 0 || e.target.closest(".port")) return;
  e.stopPropagation();
  if (e.ctrlKey) { G.sel.has(n.id) ? G.sel.delete(n.id) : G.sel.add(n.id); G.anchor = n.id; renderGraph(); return; }
  if (e.shiftKey && G.anchor && gNode(G.anchor) && vis(gNode(G.anchor))) { pathBetween(G.anchor, n.id).forEach(id => G.sel.add(id)); renderGraph(); return; }
  if (e.altKey) { G.sel = new Set(downstream(n)); G.anchor = n.id; renderGraph(); return; }
  if (!G.sel.has(n.id)) { G.sel = new Set([n.id]); renderGraph(); }
  G.anchor = n.id;
  const start = toWorld(e.clientX, e.clientY);
  let orig = null, moved = false, snap = null, kept = null;
  const lone = G.sel.size === 1;
  G.drag = { move: ev => {
    const p = toWorld(ev.clientX, ev.clientY), dx = p[0] - start[0], dy = p[1] - start[1];
    if (!moved && Math.hypot(dx, dy) < 3) return;
    if (!moved) {
      moved = true;
      if (lone && n.dock) { kept = undock(n); renderGraph(); }          // pull a brick (and those under it) off its stack
      const roots = [...new Set([...G.sel].filter(gNode).map(id => stackRoot(gNode(id)).id))].map(gNode);
      orig = [...roots, ...roots.filter(isGroup).flatMap(g => members(g.id, true))].map(nd => [nd, [...nd.pos]]);   // a group carries its blocks
    }
    for (const [nd, o] of orig) {
      nd.pos = [Math.round((o[0] + dx) / 10) * 10, Math.round((o[1] + dy) / 10) * 10];
      const el = vis(nd) && ($(`.g-stack[data-root="${nd.id}"]`) || $(`.g-node[data-id="${nd.id}"]`)); if (el) { el.style.left = nd.pos[0] + "px"; el.style.top = nd.pos[1] + "px"; }
    }
    layoutSides();
    if (lone) {
      const t = snapTarget(orig[0][0]);
      if (t?.t !== snap?.t || t?.port !== snap?.port) {
        document.querySelectorAll(".g-node.snap, .g-node.snap-side").forEach(x => x.classList.remove("snap", "snap-side")); snap = t;
        if (t) $(`.g-node[data-id="${t.t.id}"]`)?.classList.add(t.port === primaryPort(t.t) ? "snap" : "snap-side");
      }
    }
    drawWires(); drawMini();
  }, up: () => {
    if (!moved) return;
    if (snap) {   // docked somewhere else: the string to the old stack goes
      if (kept) S.macro.graph.wires = gWires().filter(w => w !== kept);
      snapOnto(orig[0][0], snap); renderGraph();
    }
    save();
  } };
}
function portDown(e, n, port, kind) {
  if (e.button !== 0) return;
  e.stopPropagation(); e.preventDefault();
  const a = portPos(n.id, port, kind === "flow" ? "out" : "vout");
  G.drag = {
    move: ev => drawWires({ a, b: toWorld(ev.clientX, ev.clientY), flow: kind === "flow" }),
    // deferred: the click that follows this mouseup would otherwise close the menu we open
    up: ev => setTimeout(() => {
      const target = document.elementFromPoint(ev.clientX, ev.clientY)?.closest(".g-node");
      const id = target?.dataset.id;
      if (id && id !== n.id) connect(n, port, kind, gNode(id), ev);
      else if (!target) {   // dropped on empty space: add a block there, already wired
        const at = toWorld(ev.clientX, ev.clientY);
        openAddAt(ev.clientX, ev.clientY, type => { const nn = addNode(type, [at[0] - 90, at[1]]); connect(n, port, kind, nn, ev); }, kind === "value");
      }
      drawWires();
    }, 0),
  };
}
function connect(from, port, kind, to, ev) {
  if (kind === "flow") {
    if (gType(to).pure || to.type === "start") return toast("That block has no flow input");
    if (!gWires().some(w => w.from[0] === from.id && w.from[1] === port && w.to[0] === to.id))
      gWires().push({ from: [from.id, port], to: [to.id, "in"] });
    save(); renderGraph();
    return;
  }
  const fields = wireableFields(gType(to));
  if (!fields.length) return toast("That block has no field a value can go into");
  const link = key => {
    S.macro.graph.wires = gWires().filter(w => !(w.to[0] === to.id && w.to[1] === key));  // a field has one source
    gWires().push({ from: [from.id, port], to: [to.id, key] }); save(); renderGraph();
  };
  if (fields.length === 1) return link(fields[0][0]);
  ctxMenu(ev.clientX, ev.clientY, fields.map(([k, label]) => ({ icon: "link", label: `Into: ${label}`, run: () => link(k) })));
}
function graphMouse() {
  const wrap = $("#graph");
  wrap.onmousedown = e => {
    if (e.target.closest(".g-node,.g-insp,.g-comment,.g-mini,.g-search,.g-scope")) return;
    const sx = e.clientX, sy = e.clientY, ox = G.view.x, oy = G.view.y;
    G.panned = false;
    if (e.button === 1 || e.button === 2 || (e.button === 0 && G.space)) {   // pan
      if (e.button === 1) e.preventDefault();
      G.drag = { move: ev => { if (Math.hypot(ev.clientX - sx, ev.clientY - sy) > 4) G.panned = true; G.view.x = ox + ev.clientX - sx; G.view.y = oy + ev.clientY - sy; applyView(); } };
      return;
    }
    if (e.button !== 0) return;
    const keep = e.ctrlKey || e.shiftKey, before = new Set(keep ? G.sel : []);
    if (!keep) { G.sel.clear(); renderInspector(); document.querySelectorAll(".g-node.sel").forEach(x => x.classList.remove("sel")); }
    const r0 = wrap.getBoundingClientRect(), box = h("div", { class: "g-box" });
    G.drag = { move: ev => {
      if (!box.isConnected) { if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 4) return; wrap.append(box); }
      const x1 = Math.min(sx, ev.clientX), y1 = Math.min(sy, ev.clientY), x2 = Math.max(sx, ev.clientX), y2 = Math.max(sy, ev.clientY);
      Object.assign(box.style, { left: x1 - r0.left + "px", top: y1 - r0.top + "px", width: x2 - x1 + "px", height: y2 - y1 + "px" });
      G.sel = new Set(before);
      document.querySelectorAll("#graph .g-node").forEach(el => {
        const r = el.getBoundingClientRect(), hit = r.left < x2 && r.right > x1 && r.top < y2 && r.bottom > y1;
        if (hit) G.sel.add(el.dataset.id);
        el.classList.toggle("sel", G.sel.has(el.dataset.id));
      });
    }, up: () => { if (box.isConnected) { box.remove(); renderInspector(); } } };
  };
  wrap.ondblclick = e => { if (e.target.closest(".g-node,.g-insp,.g-comment")) return; const at = toWorld(e.clientX, e.clientY); openAddAt(e.clientX, e.clientY, t => addNode(t, [at[0] - 90, at[1] - 20])); };
  wrap.oncontextmenu = e => {
    if (e.target.closest(".g-node,.g-insp,.hit,.g-comment textarea")) return;
    e.preventDefault();
    if (G.panned) { G.panned = false; return; }   // that right-button press was a pan
    const at = toWorld(e.clientX, e.clientY);
    const clip = readClip();
    ctxMenu(e.clientX, e.clientY, [
      { icon: "plus", label: "Add block here", run: () => openAddAt(e.clientX, e.clientY, t => addNode(t, [at[0] - 90, at[1] - 20])) },
      { icon: "note", label: "Add comment here", run: () => addComment(at) },
      ...(clip ? [{ icon: "clipboard", label: "Paste here", hint: "Ctrl+V", run: () => pasteNodes(at) }] : []),
      "-",
      { icon: "maximize", label: "Fit everything in view", hint: "F", run: fitView },
      { icon: "sparkle", label: "Tidy up (shorten wires)", hint: "T", run: tidyUp },
      { icon: "search", label: "Find a block", hint: "Ctrl+F", run: openSearch },
      { icon: "minus", label: vNodes().every(n => n.mini || gType(n).pure || isGroup(n)) ? "Expand all blocks" : "Compact all blocks", run: () => {
        const on = !vNodes().every(n => n.mini || gType(n).pure || isGroup(n)); vNodes().forEach(n => { if (!isGroup(n)) on ? (n.mini = true) : delete n.mini; }); save(); renderGraph(); } },
      { icon: "eye", label: S.settings.minimap === false ? "Show minimap" : "Hide minimap", run: async () => { S.settings = (await api.save_settings({ minimap: S.settings.minimap === false })) || { ...S.settings, minimap: S.settings.minimap === false }; renderGraph(); } },
    ]);
  };
  wrap.onwheel = e => {
    if (e.target.closest(".g-insp")) return;
    e.preventDefault();
    const r = wrap.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const z = Math.min(2, Math.max(0.3, G.view.z * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
    G.view.x = mx - (mx - G.view.x) * z / G.view.z; G.view.y = my - (my - G.view.y) * z / G.view.z; G.view.z = z;
    applyView();
  };
  wrap.addEventListener("mousemove", e => (G.mouse = toWorld(e.clientX, e.clientY)));
  window.addEventListener("keydown", e => { if (e.key === " " && !e.target.closest("input,select,textarea") && nodeView()) { G.space = true; wrap.classList.add("panning"); e.preventDefault(); } });
  window.addEventListener("keyup", e => { if (e.key === " ") { G.space = false; wrap.classList.remove("panning"); } });
  window.addEventListener("mousemove", e => G.drag?.move?.(e));
  window.addEventListener("mouseup", e => { const d = G.drag; G.drag = null; d?.up?.(e); });
}
function applyView() {
  const w = $(".g-world"); if (w) w.style.transform = `translate(${G.view.x}px,${G.view.y}px) scale(${G.view.z})`;
  drawMini();
}
/* ---------- minimap ---------- */
function drawMini() {
  const cv = $("#graph .g-mini"); if (!cv) return;
  const ns = vNodes(); const c = cv.getContext("2d"), W = cv.width, H = cv.height;
  c.clearRect(0, 0, W, H);
  const r = $("#graph").getBoundingClientRect();
  const vw = [-G.view.x / G.view.z, -G.view.y / G.view.z, r.width / G.view.z, r.height / G.view.z];
  const box = ns.map(n => { const el = $(`.g-node[data-id="${n.id}"]`); return [n, n.pos[0], n.pos[1], el ? el.offsetWidth : 190, el ? el.offsetHeight : 70]; });
  const xs = [...box.map(b => b[1]), vw[0]], ys = [...box.map(b => b[2]), vw[1]];
  const x0 = Math.min(...xs) - 40, y0 = Math.min(...ys) - 40;
  const x1 = Math.max(...box.map(b => b[1] + b[3]), vw[0] + vw[2]) + 40, y1 = Math.max(...box.map(b => b[2] + b[4]), vw[1] + vw[3]) + 40;
  const k = Math.min(W / (x1 - x0), H / (y1 - y0));
  G.mini = { x0, y0, k };
  const probe = cv.parentNode.appendChild(h("i", { style: "display:none" }));
  const col = v => { probe.style.color = `var(${v})`; return getComputedStyle(probe).color; };   // var() and color-mix() resolved for the canvas
  const css = { getPropertyValue: col };
  for (const [n, x, y, w, hh] of box) {
    c.fillStyle = G.now === n.id ? css.getPropertyValue("--accent") : G.sel.has(n.id) ? css.getPropertyValue("--text") : css.getPropertyValue("--dim");
    c.globalAlpha = G.sel.has(n.id) || G.now === n.id ? 1 : .55;
    c.fillRect((x - x0) * k, (y - y0) * k, Math.max(2, w * k), Math.max(2, hh * k));
  }
  c.globalAlpha = 1; c.strokeStyle = css.getPropertyValue("--accent"); c.lineWidth = 1.5;
  c.strokeRect((vw[0] - x0) * k, (vw[1] - y0) * k, vw[2] * k, vw[3] * k);
  probe.remove();
}
function miniDown(e) {
  e.stopPropagation(); e.preventDefault();
  const cv = e.currentTarget, r = $("#graph").getBoundingClientRect(), m = { ...G.mini };
  const go = ev => {
    const b = cv.getBoundingClientRect(), wx = m.x0 + (ev.clientX - b.left) / m.k, wy = m.y0 + (ev.clientY - b.top) / m.k;
    G.view.x = r.width / 2 - wx * G.view.z; G.view.y = r.height / 2 - wy * G.view.z; applyView();
  };
  go(e); G.drag = { move: go };
}
/* ---------- canvas search (Ctrl+F) ---------- */
function openSearch() {
  if (G.search) return G.search.inp.focus();
  const inp = h("input", { placeholder: "Find a block (name, text, note)…" }), count = h("small", {});
  const text = n => [isGroup(n) ? n.name : gType(n).label, isGroup(n) ? "" : summary(n).textContent, n.note || ""].join(" ").toLowerCase();
  let hits = [], at = 0;
  const show = () => {
    const n = hits[at]; if (!n) return;
    if (!vis(n)) G.scope = n.grp || null;
    G.sel = new Set([n.id]); renderGraph();
    const r = $("#graph").getBoundingClientRect();
    G.view.x = r.width / 2 - (n.pos[0] + 95) * G.view.z; G.view.y = r.height / 3 - n.pos[1] * G.view.z; applyView();
  };
  const find = () => { const q = inp.value.trim().toLowerCase(); hits = q ? gNodes().filter(n => text(n).includes(q)) : []; at = 0; count.textContent = q ? `${hits.length ? 1 : 0} / ${hits.length}` : ""; show(); inp.focus(); };
  const step = d => { if (!hits.length) return; at = (at + d + hits.length) % hits.length; count.textContent = `${at + 1} / ${hits.length}`; show(); inp.focus(); };
  const close = () => { G.search?.el.remove(); G.search = null; };
  inp.oninput = find;
  inp.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") step(e.shiftKey ? -1 : 1); if (e.key === "Escape") close(); };
  const el = h("div", { class: "g-search", onmousedown: e => e.stopPropagation() }, ic("search"), inp, count,
    h("button", { title: "Previous (Shift+Enter)", onclick: () => step(-1) }, "↑"), h("button", { title: "Next (Enter)", onclick: () => step(1) }, "↓"),
    h("button", { title: "Close (Esc)", onclick: close }, ic("x")));
  G.search = { el, inp };
  $("#graph").append(el); inp.focus();
}
/* ---------- selection helpers ---------- */
function pathBetween(a, b) {   // blocks on the flow between two blocks (either direction), else everything in their box
  const walk = (from, to) => {
    const prev = { [from]: null }, q = [from];
    while (q.length) {
      const id = q.shift(); if (id === to) break;
      for (const w of gWires()) if (w.from[0] === id && isFlowIn(w.to[1]) && !(w.to[0] in prev)) { prev[w.to[0]] = id; q.push(w.to[0]); }
    }
    if (!(to in prev)) return null;
    const out = []; for (let c = to; c; c = prev[c]) out.push(c); return out;
  };
  const p = walk(a, b) || walk(b, a);
  if (p) return p.filter(id => vis(gNode(id)));
  const A = gNode(a).pos, B = gNode(b).pos, x1 = Math.min(A[0], B[0]), x2 = Math.max(A[0], B[0]), y1 = Math.min(A[1], B[1]), y2 = Math.max(A[1], B[1]);
  return vNodes().filter(n => n.pos[0] >= x1 && n.pos[0] <= x2 && n.pos[1] >= y1 && n.pos[1] <= y2).map(n => n.id);
}
function downstream(n) {   // a block, what its main output runs, and every brick docked on it
  const out = [], seen = new Set();
  const go = id => {
    const m = gNode(id); if (!m || seen.has(id) || !vis(m)) return;
    seen.add(id); out.push(id);
    const p = primaryPort(m); if (p) flowTargets(id, p).forEach(go);
    gNodes().filter(c => c.dock === id).forEach(c => go(c.id));
  };
  go(n.id); return out;
}
/* ---------- copy / paste blocks (any macro, and into the Simple list as steps) ---------- */
function withInside(ids) {   // stacks and groups come whole
  const out = new Set();
  for (const id of ids) { const n = gNode(id); if (!n) continue; for (const b of treeOf(n)) { out.add(b.id); if (isGroup(b)) members(b.id, true).forEach(m => out.add(m.id)); } }
  return [...out];
}
function copyNodes(cut) {
  const ids = withInside([...G.sel].filter(id => gNode(id)?.type !== "start"));
  if (!ids.length) return toast("Select blocks to copy first");
  const set = new Set(ids), nodes = ids.map(id => structuredClone(gNode(id)));
  const clip = { nodes, wires: gWires().filter(w => set.has(w.from[0]) && set.has(w.to[0])).map(w => structuredClone(w)), at: Date.now() };
  S.gclip = clip;
  const steps = nodes.filter(n => !gType(n).pure && !isGroup(n)).sort((a, b) => a.pos[1] - b.pos[1] || a.pos[0] - b.pos[0]).map(({ id, pos, dock, dockPort, grp, mini, ...st }) => st);
  S.clip = steps;
  try { localStorage.setItem("wma-gclip", JSON.stringify(clip)); localStorage.setItem("wma-clip", JSON.stringify(steps)); } catch {}
  if (cut) deleteNodes(ids, true);
  toast(`${cut ? "Cut" : "Copied"} ${ids.length} block${ids.length > 1 ? "s" : ""} · Ctrl+V pastes (any macro)`);
}
function readClip() {
  let c = S.gclip;
  try { c ||= JSON.parse(localStorage.getItem("wma-gclip") || "null"); } catch {}
  return c?.nodes?.length ? c : null;
}
function pasteNodes(at) {
  const clip = readClip();
  if (!clip) {   // steps copied in the Simple list: wire them in like recorded steps
    let steps = S.clip; try { steps ||= JSON.parse(localStorage.getItem("wma-clip") || "null"); } catch {}
    return steps?.length ? appendChain(structuredClone(steps)) : toast("Nothing copied yet");
  }
  const tops = clip.nodes.filter(n => !clip.nodes.some(m => m.id === n.grp));
  const x0 = Math.min(...tops.map(n => n.pos[0])), y0 = Math.min(...tops.map(n => n.pos[1]));
  const p = at || G.mouse;
  cloneIn(clip.nodes, clip.wires, Math.round((p[0] - x0) / 10) * 10, Math.round((p[1] - y0) / 10) * 10);
}
function cloneIn(nodes, wires, dx, dy) {   // copies of blocks (+ the wires between them) on this level
  const map = {};
  for (const n of nodes) map[n.id] = gNewId();
  const made = nodes.map(n => {
    const c = structuredClone(n); c.id = map[n.id]; c.pos = [n.pos[0] + dx, n.pos[1] + dy];
    if (map[c.grp]) c.grp = map[c.grp]; else if (G.scope) c.grp = G.scope; else delete c.grp;
    if (c.dock) map[c.dock] ? (c.dock = map[c.dock]) : (delete c.dock, delete c.dockPort);
    if (c.type === "start" && gNodes().some(o => o.type === "start")) return null;
    return c;
  }).filter(Boolean);
  gNodes().push(...made);
  for (const w of wires) if (map[w.from[0]] && map[w.to[0]] && gNode(map[w.from[0]]) && gNode(map[w.to[0]])) gWires().push({ from: [map[w.from[0]], w.from[1]], to: [map[w.to[0]], w.to[1]] });
  G.sel = new Set(made.filter(vis).map(n => n.id)); save(); renderGraph();
}

function fitView() {
  const ns = vNodes(); if (!ns.length) return;
  const r = $("#graph").getBoundingClientRect();
  const xs = ns.map(n => n.pos[0]), ys = ns.map(n => n.pos[1]);
  const bottom = Math.max(...ns.map(n => n.pos[1] + ($(`.g-node[data-id="${n.id}"]`)?.offsetHeight || 100)));   // real block heights
  const w = Math.max(...xs) - Math.min(...xs) + 230, hh = bottom - Math.min(...ys) + 50;
  const z = Math.min(1.2, Math.max(0.3, Math.min((r.width - (G.sel.size === 1 ? 340 : 40)) / w, r.height / hh)));
  G.view = { z, x: 20 - Math.min(...xs) * z, y: 20 - Math.min(...ys) * z };
  renderGraph();
}

/* Tidy up: lay the blocks out along their wires so wires get short. The main path of each block goes straight
   down; other outputs (No, Loop, a second wire...) open a lane to the right; value blocks sit left of what they feed. */
function tidyUp() {
  const ns = vNodes(); if (!ns.length) return;
  const H = n => ($(`.g-node[data-id="${n.id}"]`)?.offsetHeight || 90) / 1, GAP = 46, W = 250;
  const done = new Set(), at = {};
  let lane = 0, depthY = 0;
  const place = (n, x, y) => {
    if (done.has(n.id)) return;
    done.add(n.id); at[n.id] = [x, y];
    const p = primaryPort(n), outs = (gType(n).outs || []).map(([q]) => q);
    const next = [...(p ? [p] : []), ...outs.filter(q => q !== p)].flatMap(q => flowTargets(n.id, q).map((t, j) => [q === p && j === 0, gNode(t)]));
    for (const [main, t] of next) {
      if (!t || done.has(t.id) || !vis(t)) continue;
      if (main) place(t, x, y + H(n) + (t.dock === n.id ? 3 : GAP));
      else { lane++; place(t, lane * W, y + H(n) + GAP); }
    }
  };
  const starts = ns.filter(n => n.type === "start");
  for (const st of starts) { if (done.size) lane++; place(st, lane * W, 0); }
  for (const n of ns) if (!done.has(n.id) && !gType(n).pure) { lane++; place(n, lane * W, 0); }   // not wired from a Start
  // value blocks: left of the first block they feed, stacked if several feed the same height
  const vals = ns.filter(n => !done.has(n.id)), taken = [];
  for (const v of vals) {
    const to = gWires().find(w => w.from[0] === v.id && at[w.to[0]]);
    let [x, y] = to ? [at[to.to[0]][0] - W, at[to.to[0]][1]] : [-W, 0];
    while (taken.some(([tx, ty, th]) => tx === x && y < ty + th + 20 && ty < y + H(v) + 20)) y += 40;
    taken.push([x, y, H(v)]); at[v.id] = [x, y];
  }
  // a value column can land on a lane: shift every lane right of the leftmost value column
  const minX = Math.min(...Object.values(at).map(([x]) => x));
  for (const n of ns) if (at[n.id]) n.pos = [Math.round((at[n.id][0] - minX + 40) / 10) * 10, Math.round((at[n.id][1] + 40) / 10) * 10];
  save(); fitView(); toast("Tidied up · Ctrl+Z to undo");
}

/* ---------- editing ---------- */
function addNode(type, pos) {
  const n = { ...defaults(type), id: gNewId(), pos: pos.map(v => Math.round(v / 10) * 10) };
  if (G.scope) n.grp = G.scope;
  if (S.types[type]?.pure || type === "start") delete n.delay;
  if (type === "repeat" || type === "for_rows") { delete n.start; delete n.end; }
  gNodes().push(n); G.sel = new Set([n.id]); save(); renderGraph();
  return n;
}
/* "Add step" button / recording: put blocks under the selected one (or the end of the chain), wired in */
function chainTail() {
  const one = G.sel.size === 1 ? gNode([...G.sel][0]) : null;
  if (one && (gType(one).outs || []).some(([p]) => p === "out")) return one;
  let cur = G.scope ? vNodes().filter(n => !gType(n).pure).sort((a, b) => a.pos[1] - b.pos[1])[0] : gNodes().find(n => n.type === "start"), seen = new Set();
  while (cur && !seen.has(cur.id)) {
    seen.add(cur.id);
    const w = gWires().find(w => w.from[0] === cur.id && w.from[1] === "out" && isFlowIn(w.to[1]));
    if (!w) return cur;
    cur = gNode(w.to[0]);
  }
  return cur || null;
}
function appendChain(steps) {
  let tail = chainTail();
  let pos = tail ? [tail.pos[0], tail.pos[1] + 100] : [60, 40];
  const after = tail && gWires().find(w => w.from[0] === tail.id && w.from[1] === "out");   // keep what came next
  const made = [];
  for (const s of steps) {
    const n = { ...structuredClone(s), id: gNewId(), pos: [...pos] };
    if (G.scope) n.grp = G.scope;
    gNodes().push(n); made.push(n.id);
    if (tail) { gWires().filter(w => w.from[0] === tail.id && w.from[1] === "out").forEach(w => gWires().splice(gWires().indexOf(w), 1)); gWires().push({ from: [tail.id, "out"], to: [n.id, "in"] }); }
    tail = n; pos = [pos[0], pos[1] + 100];
  }
  if (after && tail) gWires().push({ from: [tail.id, "out"], to: [after.to[0], "in"] });
  G.sel = new Set(made); save(); renderGraph();
}
function deleteNodes(ids, quiet) {
  const set = new Set(ids.flatMap(id => isGroup(gNode(id)) ? [id, ...members(id, true).map(m => m.id)] : [id]));   // a group goes with its blocks
  S.macro.graph.nodes = gNodes().filter(n => !set.has(n.id));
  S.macro.graph.wires = gWires().filter(w => !set.has(w.from[0]) && !set.has(w.to[0]));
  G.sel.clear(); save(); renderGraph(); if (!quiet) toast(`Deleted ${set.size} block${set.size > 1 ? "s" : ""} · Ctrl+Z to undo`);
}
function duplicateNodes(ids) {
  const all = withInside(ids.filter(id => gNode(id)?.type !== "start"));   // stacks and groups copy whole
  const set = new Set(all);
  cloneIn(all.map(gNode), gWires().filter(w => set.has(w.from[0]) && set.has(w.to[0])), 40, 40);
}
function nodeMenu(n, x, y) {
  if (!G.sel.has(n.id)) { G.sel = new Set([n.id]); renderGraph(); }
  const ids = [...G.sel], t = gType(n);
  ctxMenu(x, y, [
    ...(t.pure || isGroup(n) ? [] : [{ icon: "play", label: "Play from here", run: () => api.play_from(S.macro, n.id) },
      { icon: "target", label: "Test this block", run: () => api.test_node(S.macro, n.id) }, "-"]),
    { icon: "copy", label: "Duplicate", hint: "Ctrl+D", run: () => duplicateNodes(ids) },
    { icon: "clipboard", label: "Copy", hint: "Ctrl+C", run: () => copyNodes() },
    ...(isGroup(n) ? [{ icon: "folder", label: "Open group", run: () => enterScope(n) },
      { icon: "pencil", label: "Rename group", run: async () => { const v = await promptBox("Group name", n.name || "Group"); if (v) { n.name = v; save(); renderGraph(); } } },
      { icon: "list", label: "Ungroup", hint: "Ctrl+Shift+G", run: () => ungroup(n) }]
      : [{ icon: "folder", label: ids.length > 1 ? `Group ${ids.length} blocks` : "Put in a group", hint: "Ctrl+G", run: groupSelected },
        { icon: "minus", label: n.mini ? "Expand" : "Compact", hint: "C", run: () => toggleMini(ids) },
        ...(t.pure ? [] : [{ icon: "octagon", label: n.bp ? "Remove pause point" : "Pause here (debug)", run: () => { const on = !n.bp; ids.forEach(id => on ? (gNode(id).bp = true) : delete gNode(id).bp); save(); renderGraph(); } }])]),
    { icon: "power", label: n.enabled === false ? "Enable" : "Disable", run: () => { const on = n.enabled === false; ids.forEach(id => (gNode(id).enabled = on)); save(); renderGraph(); } },
    { icon: "x", label: "Disconnect all wires", run: () => { S.macro.graph.wires = gWires().filter(w => !ids.includes(w.from[0]) && !ids.includes(w.to[0])); save(); renderGraph(); } },
    "-",
    { icon: "trash", label: ids.length > 1 ? `Delete ${ids.length} blocks` : "Delete", hint: "Del", danger: true, run: () => deleteNodes(ids) },
  ]);
}
function toggleMini(ids) {
  const on = !ids.every(id => gNode(id)?.mini);
  ids.forEach(id => { const n = gNode(id); if (n && !isGroup(n)) on ? (n.mini = true) : delete n.mini; }); save(); renderGraph();
}
function renderInspector() {
  const insp = $("#graph .g-insp"); if (!insp) return;
  const n = G.sel.size === 1 ? gNode([...G.sel][0]) : null;
  insp.classList.toggle("idle", !n || isGroup(n));
  if (isGroup(n)) return insp.replaceChildren(h("div", { class: "hint" }, `Group "${n.name || "Group"}" · double-click to open · Ctrl+Shift+G ungroups`));
  if (!n) return insp.replaceChildren(h("div", { class: "hint" }, G.sel.size > 1 ? `${G.sel.size} blocks selected · drag to move · Ctrl+G groups · C compacts · Del deletes` : "Select a block to edit it · drag empty space to select several"));
  const t = gType(n);
  const ed = renderEditor(n, t, { onChange: () => { const el = $(`.g-node[data-id="${n.id}"]`); if (el) { el.replaceWith(renderNode(n)); drawWires(); } },
    test: () => api.test_node(S.macro, n.id), graph: true });
  const head = h("div", { class: "g-insp-head" }, h("span", { class: "chip" }, stepIcon(t)), h("b", {}, t.label));
  const wait = t.pure ? null : h("label", { class: "fld" }, h("span", {}, "Wait before (ms)"), h("div", { class: "box" },
    h("input", { value: n.delay ?? 0, onchange: e => { n.delay = Math.max(0, parseInt(e.target.value) || 0); save(); renderGraph(); } })));
  const wired = gWires().filter(w => w.to[0] === n.id && !isFlowIn(w.to[1]));
  const links = wired.length ? h("div", { class: "fld" }, h("span", {}, "Wired values"), ...wired.map(w => h("div", { class: "box" },
    h("span", { class: "lbl" }, `${w.to[1]} ← ${gType(gNode(w.from[0]) || {}).label} · ${w.from[1]}`),
    h("button", { onclick: () => { gWires().splice(gWires().indexOf(w), 1); save(); renderGraph(); toast("Unlinked · Ctrl+Z to undo"); } }, "Unlink")))) : null;
  insp.replaceChildren(head, wait || "", links || "", ed);
}

/* ---------- add menu, keyboard, engine events ---------- */
function openAddAt(x, y, onPick, valuesFirst) {
  const menu = $("#addMenu");
  closePops();
  renderAddMenu(onPick, valuesFirst);
  menu.onclick = e => e.stopPropagation();
  menu.hidden = false; menu.classList.add("floating");
  const r = menu.getBoundingClientRect();
  menu.style.left = Math.min(x, innerWidth - r.width - 8) + "px";
  menu.style.top = Math.min(y, innerHeight - r.height - 8) + "px";
}
function graphKey(e) {
  if (e.target.closest("input,select,textarea")) return false;
  const k = e.key.toLowerCase(), ids = [...G.sel];
  if ((e.key === "Delete" || e.key === "Backspace") && ids.length) { deleteNodes(ids); return true; }
  if (e.ctrlKey && k === "d" && ids.length) { e.preventDefault(); duplicateNodes(ids); return true; }
  if (e.ctrlKey && k === "a") { e.preventDefault(); G.sel = new Set(vNodes().map(n => n.id)); renderGraph(); return true; }
  if (e.ctrlKey && (k === "c" || k === "x") && ids.length) { e.preventDefault(); copyNodes(k === "x"); return true; }
  if (e.ctrlKey && k === "v") { e.preventDefault(); pasteNodes(); return true; }
  if (e.ctrlKey && k === "f") { e.preventDefault(); openSearch(); return true; }
  if (e.ctrlKey && k === "g") { e.preventDefault(); const g = ids.map(gNode).find(isGroup); e.shiftKey ? (g ? ungroup(g) : toast("Select a group to ungroup")) : groupSelected(); return true; }
  if (k === "c" && !e.ctrlKey && ids.length) { toggleMini(ids); return true; }
  if (k === "f" && !e.ctrlKey) { fitView(); return true; }
  if (k === "t" && !e.ctrlKey) { tidyUp(); return true; }
  if (e.key === "Escape" && G.search) { G.search.el.remove(); G.search = null; return true; }
  if (e.key === "Escape" && ids.length) { G.sel.clear(); renderGraph(); return true; }
  if (e.key === "Escape" && G.scope) { leaveScope(); return true; }
  return false;
}
function graphStep(id) {
  G.now = id;
  document.querySelectorAll(".g-node.now").forEach(x => x.classList.remove("now"));
  if (id) $(`.g-node[data-id="${CSS.escape(id)}"]`)?.classList.add("now");
  document.querySelectorAll(".wire.live").forEach(x => x.classList.remove("live"));
}
function graphError(id) {
  const el = $(`.g-node[data-id="${CSS.escape(id)}"]`);
  if (el) { el.classList.add("err"); G.sel = new Set([id]); renderInspector(); }
  return gType(gNode(id) || {}).label || "A block";
}

/* ---------- simple (list) view of a node macro ----------
   Rows follow the main flow from Start (each block's Next / Yes output). Plain "next" wires are
   implied by row order: reordering, inserting or deleting rows rewires only those. Every other wire
   (No, Loop, split signals, jumps back, values) stays and shows as a badge on its row. */
const nodeView = () => !!S.macro?.graph && S.macro.view !== "list" && !S.inner;
const graphRows = () => !!S.macro?.graph && !S.inner;   // the list shows a node macro's blocks (not a Step list's own steps)

/* ---------- a Step list block's own steps, edited in the list editor ---------- */
function enterGroup(node) {
  save(false);
  if (!S.inner) S.innerFrom = nodeView() ? "nodes" : "list";   // remember where we came from only once
  S.inner = node.id;
  node.steps ||= [];
  S.open = -1; S.sel.clear(); G.sel.clear();
  renderSteps();
}
function leaveGroup() {
  if (!S.inner) return;
  save(false);
  const back = S.innerFrom; S.inner = null; S.simple = null; S.open = -1; S.sel.clear();
  S.macro.steps = []; S.macro.view = back;
  renderSteps();
}
function renderInnerBar() {
  const bar = $("#innerBar"), n = S.inner && gNode(S.inner);
  bar.hidden = !n; if (!n) return;
  bar.replaceChildren(h("button", { onclick: leaveGroup, title: "Back to the macro (Esc)" }, "← Back"),
    h("span", {}, "Editing the steps inside ", h("b", {}, n.note || "Step list"), ". They play top to bottom when the block runs."));
}
function primaryPort(n) {
  const outs = (gType(n).outs || []).map(o => o[0]);
  return ["out", "yes", "loop"].find(p => outs.includes(p)) || null;
}
const flowTargets = (id, port) => gWires().filter(w => w.from[0] === id && w.from[1] === port && isFlowIn(w.to[1])).map(w => w.to[0]);
const isRowType = n => n && n.type !== "start" && !gType(n).pure;
function simpleRows() {
  const rows = [], seen = new Set(), pending = [];
  const starts = gNodes().filter(n => n.type === "start");
  starts.forEach(s => pending.push(...flowTargets(s.id, "out")));
  const walk = id => {
    while (id && !seen.has(id)) {
      const n = gNode(id); seen.add(id);
      if (!isRowType(n)) return;
      rows.push(n);
      const p = primaryPort(n);
      for (const [port] of gType(n).outs || []) {
        const ts = flowTargets(n.id, port);
        pending.push(...(port === p ? ts.slice(1) : ts));
      }
      id = p ? flowTargets(n.id, p)[0] : null;
    }
  };
  while (pending.length) walk(pending.shift());
  gNodes().filter(n => isRowType(n) && !seen.has(n.id)).forEach(n => rows.push(n));   // not wired to anything
  markSimple(rows);
  return rows;
}
/* a node macro that is just one straight line of list steps (no branches, value wires, comments or node-only blocks) */
function plainGraph() {
  if (!S.macro.graph || (S.macro.graph.notes || []).length) return false;
  const rows = simpleRows(), st = gNodes().find(n => n.type === "start");
  if (rows.length + 1 !== gNodes().length || !st || rows.some(n => S.types[n.type]?.nodes_only)) return false;
  const chain = [st, ...rows];   // every wire must be a plain "next" from one row to the row below it
  return gWires().length === rows.length && gWires().every(w => {
    const i = chain.findIndex(n => n.id === w.from[0]);
    return isFlowIn(w.to[1]) && w.from[1] === "out" && i >= 0 && chain[i + 1]?.id === w.to[0];
  });
}
function markSimple(rows) {   // remember which wires the row order stands for
  const implicit = new Map(rows.map((n, k) => { const p = primaryPort(n); const t = p ? flowTargets(n.id, p)[0] : undefined; return [n.id, !!p && t === rows[k + 1]?.id]; }));
  const st = gNodes().find(n => n.type === "start");
  S.simple = { implicit, ids: new Set(gNodes().map(n => n.id)), start: st && (flowTargets(st.id, "out")[0] ?? null) === (rows[0]?.id ?? null) };
}
function syncSimple() {
  if (!S.simple || !S.macro.graph) return;
  const known = S.simple.ids, rows = S.macro.steps, seen = new Set(), fresh = new Set();
  rows.forEach((n, k) => {
    if (!n.id || seen.has(n.id) || !known.has(n.id)) {            // added, pasted or duplicated row
      n.id = gNewId(); fresh.add(n.id);
      const prev = rows[k - 1], taken = [...gNodes(), ...rows.slice(0, k)].filter(o => o !== n && o.pos);
      n.pos = prev?.pos ? [prev.pos[0], prev.pos[1] + 140] : [60, 160];
      while (taken.some(o => Math.abs(o.pos[0] - n.pos[0]) < 240 && Math.abs(o.pos[1] - n.pos[1]) < 110)) n.pos[1] += 140;   // free spot below
    }
    seen.add(n.id);
  });
  const keep = gNodes().filter(n => !isRowType(n));                 // Start and value blocks
  const gone = new Set(gNodes().filter(n => isRowType(n) && !seen.has(n.id)).map(n => n.id));
  S.macro.graph.nodes = [...keep, ...rows];
  S.macro.graph.wires = gWires().filter(w => !gone.has(w.from[0]) && !gone.has(w.to[0]));
  const setNext = (id, port, to) => {
    const ws = gWires(), i = ws.findIndex(w => w.from[0] === id && w.from[1] === port && isFlowIn(w.to[1]));
    if (to) { const w = { from: [id, port], to: [to, "in"] }; i >= 0 ? (ws[i] = w) : ws.push(w); }
    else if (i >= 0) ws.splice(i, 1);
  };
  rows.forEach((n, k) => {
    const p = primaryPort(n); if (!p) return;
    const next = rows[k + 1]?.id;
    const imp = fresh.has(n.id) || S.simple.implicit.get(n.id) || (next && fresh.has(next) && !flowTargets(n.id, p).length);
    if (imp) setNext(n.id, p, next);
  });
  const st = gNodes().find(n => n.type === "start");
  if (st && (S.simple.start || (rows[0] && fresh.has(rows[0].id) && !flowTargets(st.id, "out").length))) setNext(st.id, "out", rows[0]?.id);
  markSimple(rows);
}
function rowBadges(step) {
  if (!graphRows() || !step.id) return null;
  const rows = S.macro.steps, idx = id => rows.findIndex(r => r.id === id);
  const name = id => { const k = idx(id); return k >= 0 ? `#${k + 1}` : gType(gNode(id) || {}).label || "?"; };
  const out = [], p = primaryPort(step), me = idx(step.id);
  for (const [port, label] of gType(step).outs || []) {
    flowTargets(step.id, port).forEach((t, j) => {
      if (port === p && j === 0 && t === rows[me + 1]?.id) return;   // plain "next": the row order says it
      out.push(h("span", { class: `badge p-${port}`, title: "Wire (edit in Nodes view)" }, `${port === p && j === 0 ? "then" : port === p ? "also" : label} → ${name(t)}`));
    });
  }
  if (p && !flowTargets(step.id, p).length && rows[me + 1]) out.push(h("span", { class: "badge", title: "Nothing is wired after this block" }, "ends here"));
  gWires().filter(w => w.to[0] === step.id && !isFlowIn(w.to[1])).forEach(w => out.push(h("span", { class: "badge val" }, `${w.to[1]} ← ${name(w.from[0])}`)));
  return out.length ? h("span", { class: "badges" }, out) : null;
}
