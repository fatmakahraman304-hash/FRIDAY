// Kod Ajanı's editor: tabs, breadcrumb and CodeMirror 6. Files live with Python (code_chat/workbench.py); this page only shows and edits their text.
import {EditorState, Compartment, StateEffect, StateField, Prec, Transaction} from "@codemirror/state";
import {EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection, dropCursor, rectangularSelection, crosshairCursor, highlightSpecialChars, Decoration, WidgetType} from "@codemirror/view";
import {defaultKeymap, history, historyKeymap, indentWithTab, redo, undo, undoDepth} from "@codemirror/commands";
import {bracketMatching, foldGutter, foldKeymap, indentOnInput, indentUnit, syntaxHighlighting, HighlightStyle, StreamLanguage} from "@codemirror/language";
import {autocompletion, closeBrackets, closeBracketsKeymap, completeAnyWord, completionKeymap} from "@codemirror/autocomplete";
import {highlightSelectionMatches, openSearchPanel, search, searchKeymap, gotoLine} from "@codemirror/search";
import {lintGutter, lintKeymap, setDiagnostics} from "@codemirror/lint";
import {MergeView} from "@codemirror/merge";
import {showMinimap} from "@replit/codemirror-minimap";
import {tags as t} from "@lezer/highlight";
import {javascript} from "@codemirror/lang-javascript";
import {python} from "@codemirror/lang-python";
import {html} from "@codemirror/lang-html";
import {css} from "@codemirror/lang-css";
import {json} from "@codemirror/lang-json";
import {markdown} from "@codemirror/lang-markdown";
import {java} from "@codemirror/lang-java";
import {cpp} from "@codemirror/lang-cpp";
import {rust} from "@codemirror/lang-rust";
import {go} from "@codemirror/lang-go";
import {php} from "@codemirror/lang-php";
import {sql} from "@codemirror/lang-sql";
import {xml} from "@codemirror/lang-xml";
import {yaml} from "@codemirror/lang-yaml";
import {shell} from "@codemirror/legacy-modes/mode/shell";
import {powerShell} from "@codemirror/legacy-modes/mode/powershell";
import {csharp, kotlin, dart} from "@codemirror/legacy-modes/mode/clike";
import {ruby} from "@codemirror/legacy-modes/mode/ruby";
import {lua} from "@codemirror/legacy-modes/mode/lua";
import {swift} from "@codemirror/legacy-modes/mode/swift";
import {toml} from "@codemirror/legacy-modes/mode/toml";
import {properties} from "@codemirror/legacy-modes/mode/properties";
import {dockerFile} from "@codemirror/legacy-modes/mode/dockerfile";

const old = m => () => StreamLanguage.define(m);
const LANGS = {py: python, pyw: python, pyi: python, js: () => javascript({jsx: true}), mjs: () => javascript(), cjs: () => javascript(), jsx: () => javascript({jsx: true}), ts: () => javascript({typescript: true}),
  tsx: () => javascript({typescript: true, jsx: true}), html, htm: html, vue: html, svelte: html, css, scss: css, less: css, json, webmanifest: json, md: markdown, java, c: cpp, h: cpp, cpp, cc: cpp, hpp: cpp, ino: cpp,
  rs: rust, go, php, sql, xml, svg: xml, xaml: xml, csproj: xml, yml: yaml, yaml, sh: old(shell), bash: old(shell), ps1: old(powerShell), psm1: old(powerShell), cs: old(csharp), kt: old(kotlin), dart: old(dart),
  rb: old(ruby), lua: old(lua), swift: old(swift), toml: old(toml), ini: old(properties), cfg: old(properties), env: old(properties), dockerfile: old(dockerFile)};
const language = path => { const n = path.split("/").pop().toLowerCase(); const f = LANGS[n === "dockerfile" ? n : n.split(".").pop()]; return f ? f() : []; };
const NAMES = {py: "Python", js: "JavaScript", ts: "TypeScript"};

const $ = id => document.getElementById(id);
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
let py = null, view = null, merge = null, now = "", symbols = [], prefs = {autosave: true, minimap: true, wrap: false};
const tabs = new Map();          // path → {state, saved, pinned, stale, diff}
const say = (what, data = {}) => py && py.said(what, JSON.stringify(data));

// ── look ─────────────────────────────────────────────────────────────────────
const colours = HighlightStyle.define([
  {tag: [t.keyword, t.operatorKeyword, t.modifier, t.controlKeyword], color: "var(--word)"}, {tag: [t.string, t.special(t.string), t.regexp], color: "var(--green)"},
  {tag: [t.number, t.bool, t.null, t.atom], color: "var(--number)"}, {tag: [t.comment, t.meta], color: "var(--dim)", fontStyle: "italic"},
  {tag: [t.function(t.variableName), t.function(t.propertyName), t.definition(t.function(t.variableName))], color: "var(--accent)"},
  {tag: [t.typeName, t.className, t.namespace, t.tagName], color: "var(--accent)"}, {tag: [t.attributeName, t.propertyName], color: "var(--soft)"},
  {tag: t.heading, color: "var(--text)", fontWeight: "600"}, {tag: t.link, color: "var(--accent)", textDecoration: "underline"}, {tag: t.invalid, color: "var(--red)"}]);
const look = EditorView.theme({"&": {height: "100%", color: "var(--text)", backgroundColor: "var(--page)", fontSize: "var(--size)"}, ".cm-scroller": {fontFamily: "var(--mono)", lineHeight: "1.55"},
  ".cm-content": {caretColor: "var(--text)", padding: "8px 0 40vh"}, ".cm-cursor": {borderLeftColor: "var(--text)", borderLeftWidth: "2px"}, "&.cm-focused": {outline: "none"},
  ".cm-gutters": {backgroundColor: "var(--page)", color: "var(--dim)", border: "none"}, ".cm-activeLine": {backgroundColor: "color-mix(in srgb, var(--raised) 60%, transparent)"}, ".cm-activeLineGutter": {backgroundColor: "transparent", color: "var(--text)"},
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {backgroundColor: "color-mix(in srgb, var(--accent) 32%, transparent) !important"},
  ".cm-selectionMatch": {backgroundColor: "color-mix(in srgb, var(--accent) 16%, transparent)"}, ".cm-searchMatch": {backgroundColor: "color-mix(in srgb, var(--number) 34%, transparent)"},
  ".cm-searchMatch-selected": {backgroundColor: "color-mix(in srgb, var(--number) 62%, transparent)"}, "&.cm-focused .cm-matchingBracket": {backgroundColor: "var(--hover)", outline: "1px solid var(--dim)"},
  ".cm-foldPlaceholder": {background: "var(--hover)", color: "var(--soft)", border: "none", padding: "0 6px"}, ".cm-panels": {backgroundColor: "var(--side)", color: "var(--text)", borderColor: "var(--line) !important"},
  ".cm-textfield": {background: "var(--raised)", color: "var(--text)", border: "1px solid var(--line)", borderRadius: "6px", fontSize: "13px"}, ".cm-button": {background: "var(--hover)", color: "var(--text)", border: "none", borderRadius: "6px", backgroundImage: "none"},
  ".cm-tooltip": {backgroundColor: "var(--raised)", color: "var(--text)", border: "1px solid var(--line)", borderRadius: "8px", overflow: "hidden"}, ".cm-tooltip-autocomplete ul li[aria-selected]": {backgroundColor: "var(--hover)", color: "var(--text)"},
  ".cm-minimap-gutter": {backgroundColor: "var(--page)"}, ".cm-ghost": {color: "var(--dim)", fontStyle: "italic", whiteSpace: "pre"}});
const TURKISH = EditorState.phrases.of({"Find": "Bul", "Replace": "Değiştir", "next": "sonraki", "previous": "önceki", "all": "tümü", "match case": "büyük/küçük harf", "regexp": "düzenli ifade", "by word": "tam sözcük",
  "replace": "değiştir", "replace all": "hepsini değiştir", "close": "kapat", "Go to line": "Satıra git", "go": "git", "No diagnostics": "Sorun yok", "Folded lines": "Katlı satırlar", "Unfold": "Aç", "Fold line": "Katla", "Unfold line": "Aç"});

// ── a suggestion in grey: Tab takes it, Esc or any typing drops it ───────────
const setGhost = StateEffect.define();
class Ghost extends WidgetType { constructor(text) { super(); this.text = text; } eq(o) { return o.text === this.text; } toDOM() { return make("span", "cm-ghost", this.text); } }
const ghost = StateField.define({create: () => null, update(v, tr) { for (const e of tr.effects) if (e.is(setGhost)) return e.value; return tr.docChanged || tr.selection ? null : v; },
  provide: f => EditorView.decorations.from(f, v => v ? Decoration.set([Decoration.widget({widget: new Ghost(v.text), side: 1}).range(v.at)]) : Decoration.none)});
const ghostKeys = Prec.highest(keymap.of([
  {key: "Tab", run: v => { const g = v.state.field(ghost); if (!g) return false; v.dispatch({changes: {from: g.at, insert: g.text}, selection: {anchor: g.at + g.text.length}, userEvent: "input.complete"}); return true; }},
  {key: "Escape", run: v => { if (!v.state.field(ghost)) return false; v.dispatch({effects: setGhost.of(null)}); return true; }}]));

// ── commands ─────────────────────────────────────────────────────────────────
const word = v => { const s = v.state.selection.main; const w = s.empty ? v.state.wordAt(s.head) : s; return w ? v.state.sliceDoc(w.from, w.to) : ""; };
const where = v => { const s = v.state.selection.main, d = v.state.doc; return {path: now, word: word(v), line: d.lineAt(s.head).number, from: d.lineAt(s.from).number, to: d.lineAt(s.to).number, text: v.state.sliceDoc(s.from, s.to)}; };
const ask = what => v => { const w = where(v); if (w.word) say(what, w); return true; };
const suggest = v => { const at = v.state.selection.main.head, d = v.state.doc; say("suggest", {path: now, at, before: d.sliceString(Math.max(0, at - 6000), at), after: d.sliceString(at, at + 2000)}); return true; };
const app = name => () => { say("command", {name}); return true; };
const keys = [
  {key: "Mod-s", run: () => { save(now); return true; }}, {key: "F12", run: ask("definition")}, {key: "Shift-F12", run: ask("references")}, {key: "F2", run: ask("rename")}, {key: "Mod-Shift-z", run: redo},
  {key: "Alt-\\", run: suggest}, {key: "Shift-Alt-f", run: () => { say("format", {path: now, text: view.state.doc.toString()}); return true; }}, {key: "Mod-k", run: v => { aiBox(v); return true; }}, {key: "Mod-g", run: gotoLine},
  {key: "Mod-p", run: app("files")}, {key: "Mod-Shift-p", run: app("commands")}, {key: "Mod-Shift-f", run: app("find")}, {key: "Mod-w", run: () => { close(now); return true; }}, {key: "Mod-`", run: app("terminal")}, {key: "Mod-e", run: app("bench")}];

// ── one editor state per file ────────────────────────────────────────────────
const parts = {wrap: new Compartment(), map: new Compartment()};
const mapOf = () => prefs.minimap ? showMinimap.compute(["doc"], s => s.doc.length > 400000 ? null : ({create: () => ({dom: make("div")}), displayText: "blocks", showOverlay: "always"})) : [];
let lintTimer = 0;
function fresh(path, text, readonly) {
  return EditorState.create({doc: text, extensions: [
    lineNumbers(), foldGutter(), highlightSpecialChars(), history(), drawSelection(), dropCursor(), EditorState.allowMultipleSelections.of(true), indentOnInput(), bracketMatching(), closeBrackets(), rectangularSelection(),
    crosshairCursor(), highlightActiveLine(), highlightActiveLineGutter(), highlightSelectionMatches(), search({top: true}), lintGutter(), indentUnit.of(/\.(py|java|cs|rs|php|kt|c|cpp|h)$/.test(path) ? "    " : /\.go$/.test(path) ? "\t" : "  "),
    autocompletion({maxRenderedOptions: 40}), EditorState.languageData.of(() => [{autocomplete: completeAnyWord}, {autocomplete: projectNames}]), ghost, ghostKeys, Prec.high(keymap.of(keys)),
    keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap, ...completionKeymap, ...lintKeymap, indentWithTab]),
    syntaxHighlighting(colours), look, TURKISH, language(path), parts.wrap.of(prefs.wrap ? EditorView.lineWrapping : []), parts.map.of(mapOf()), EditorState.readOnly.of(!!readonly),
    EditorView.updateListener.of(u => {
      if (u.docChanged) { const tab = tabs.get(now); if (tab) { mark(now, tab); later(now, tab); } clearTimeout(lintTimer); lintTimer = setTimeout(() => say("lint", {path: now, text: view.state.doc.toString()}), 500); }
      if (u.selectionSet || u.docChanged) place(u.state); }),
    EditorView.domEventHandlers({contextmenu: (e, v) => { e.preventDefault(); context(e, v); return true; },
      mousedown: (e, v) => { if (!(e.ctrlKey || e.metaKey) || e.button) return false; const at = v.posAtCoords({x: e.clientX, y: e.clientY}); const w = at === null ? null : v.state.wordAt(at); if (!w) return false;
        say("definition", {path: now, word: v.state.sliceDoc(w.from, w.to), line: v.state.doc.lineAt(at).number}); e.preventDefault(); return true; }})]});
}
const projectNames = c => { const w = c.matchBefore(/[\w$]{2,}/); return w ? {from: w.from, options: symbols, validFor: /^[\w$]*$/} : null; };
const textOf = path => path === now && view ? view.state.doc : tabs.get(path).state.doc;
function mark(path, tab) { const dirty = !textOf(path).eq(tab.saved); if (dirty !== tab.dirty) { tab.dirty = dirty; say("dirty", {path, dirty}); draw(); } }
function later(path, tab) { clearTimeout(tab.timer); if (prefs.autosave && !tab.stale && !tab.readonly) tab.timer = setTimeout(() => save(path), 1200); }
function save(path, force = false) { const tab = tabs.get(path); if (!tab || tab.diff || tab.readonly || (!tab.dirty && !force)) return; clearTimeout(tab.timer); tab.sent = textOf(path); say("save", {path, text: tab.sent.toString(), force}); }

// ── tabs ─────────────────────────────────────────────────────────────────────
function keep() { const tab = tabs.get(now); if (tab && view && !tab.diff) { tab.state = view.state; tab.top = view.scrollDOM.scrollTop; } }
function show(path, line = 0) {
  if (path !== now) { keep(); if (merge) { merge.destroy(); merge = null; } }
  const tab = tabs.get(path);
  $("empty").hidden = !!tab; $("text").hidden = !tab; $("bar").hidden = $("crumbs").hidden = !tab;
  if (!tab) { now = ""; if (view) { view.destroy(); view = null; } $("text").replaceChildren(); draw(); return; }
  if (tab.diff) {
    now = path; if (view) { view.destroy(); view = null; } $("text").replaceChildren();
    const side = doc => ({doc, extensions: [lineNumbers(), look, syntaxHighlighting(colours), language(tab.diff.path), EditorState.readOnly.of(true), TURKISH]});
    merge = new MergeView({a: side(tab.diff.before), b: side(tab.diff.now), parent: $("text"), collapseUnchanged: {margin: 3}, gutter: true});
    draw(); return;
  }
  if (!view) { $("text").replaceChildren(); view = new EditorView({state: tab.state, parent: $("text")}); } else if (path !== now) view.setState(tab.state);
  const other = path !== now; now = path;
  if (line) { const at = view.state.doc.line(Math.max(1, Math.min(line, view.state.doc.lines))); view.dispatch({selection: {anchor: at.from}, effects: EditorView.scrollIntoView(at.from, {y: "center"})}); }
  else if (other && tab.top) requestAnimationFrame(() => { if (view) view.scrollDOM.scrollTop = tab.top; });
  view.focus(); place(view.state); draw(); say("lint", {path, text: view.state.doc.toString()});
}
function close(path, sure = false) {
  const tab = tabs.get(path); if (!tab) return;
  if (tab.dirty && !sure) { say("close", {path}); return; }
  clearTimeout(tab.timer); const order = [...tabs.keys()], at = order.indexOf(path); tabs.delete(path);
  if (now === path) { now = ""; if (view) { view.destroy(); view = null; } if (merge) { merge.destroy(); merge = null; } show(order[at + 1] || order[at - 1] || ""); } else draw();
}
function draw() {
  const bar = $("bar"); bar.replaceChildren();
  for (const [path, tab] of [...tabs].sort((a, b) => !!b[1].pinned - !!a[1].pinned)) {
    const e = make("div", "tab" + (path === now ? " on" : "") + (tab.dirty ? " dirty" : "")); e.title = path + (tab.pinned ? " (sabit)" : ""); e.setAttribute("role", "tab");
    e.append(make("span", "", (tab.pinned ? "📌 " : "") + (tab.diff ? "Fark: " : "") + (tab.diff ? tab.diff.path : path).split("/").pop()));
    if (!tab.pinned) { const x = make("button", "x"); x.setAttribute("aria-label", "Kapat"); x.onclick = ev => { ev.stopPropagation(); close(path); }; e.append(x); }
    e.onmousedown = ev => { if (ev.button === 1) { ev.preventDefault(); close(path); } else if (!ev.button && path !== now) show(path); }; e.ondblclick = () => { tab.pinned = !tab.pinned; draw(); };
    e.oncontextmenu = ev => { ev.preventDefault(); menu(ev, [[tab.pinned ? "Sabitlemeyi kaldır" : "Sabitle", () => { tab.pinned = !tab.pinned; draw(); }], ["Kapat", () => close(path)],
      ["Diğerlerini kapat", () => [...tabs].forEach(([p, x]) => p !== path && !x.pinned && close(p))]]); };
    bar.append(e); if (path === now) e.scrollIntoView({block: "nearest", inline: "nearest"});
  }
  const tab = tabs.get(now), c = $("crumbs"); c.replaceChildren(); if (tab) (tab.diff ? tab.diff.path : now).split("/").forEach((p, i, all) => { if (i) c.append(make("i", "", "›")); const b = make("button", "", p); b.onclick = () => say("reveal", {path: all.slice(0, i + 1).join("/")}); c.append(b); });
  $("stale").hidden = !(tab && tab.stale);
  say("tabs", {open: [...tabs].filter(([, x]) => !x.diff).map(([p, x]) => ({path: p, pinned: !!x.pinned})), now: tab && tab.diff ? "" : now});
}
function place(s) { const h = s.selection.main.head, l = s.doc.lineAt(h), n = s.selection.ranges.length; $("place").textContent = `Satır ${l.number}, Sütun ${h - l.from + 1}` + (n > 1 ? ` · ${n} imleç` : ""); }

// ── menus ────────────────────────────────────────────────────────────────────
function menu(e, rows) {
  const m = $("menu"); m.replaceChildren(); for (const row of rows) { if (!row) { m.append(make("hr")); continue; } const b = make("button", "", row[0]); if (row[2]) b.append(make("kbd", "", row[2])); b.onclick = () => { m.hidden = true; row[1](); }; m.append(b); }
  m.hidden = false; m.style.left = Math.min(e.clientX, innerWidth - m.offsetWidth - 8) + "px"; m.style.top = Math.max(4, Math.min(e.clientY, innerHeight - m.offsetHeight - 8)) + "px";
}
addEventListener("mousedown", e => { if (!$("menu").contains(e.target)) $("menu").hidden = true; }, true);
const AI = [["Düzelt", "Bunu düzelt."], ["Açıkla", "Bunu açıkla; kodu değiştirme."], ["İyileştir", "Bunu daha hızlı ve sade hâle getir; davranışı değişmesin."], ["Yeniden yaz", "Bunu yeniden yaz; davranışı aynı kalsın."],
  ["Test yaz", "Buna test yaz ve çalıştır."], ["Güvenlik açığı ara", "Buradaki güvenlik açıklarını bul; kodu değiştirme."], ["Belge ekle", "Buna kısa ve doğru açıklama ekle; kodun davranışına dokunma."]];
function context(e, v) {
  const w = where(v), ai = words => () => say("ai", {...where(v), words});
  menu(e, [...(w.word ? [["Tanıma git", () => ask("definition")(v), "F12"], ["Kullanıldığı yerler", () => ask("references")(v), "Shift+F12"], ["Adını değiştir…", () => ask("rename")(v), "F2"], null] : []),
    ...(w.text ? AI.map(([name, words]) => [name, ai(words)]) : []), ["Ajana söyle…", () => aiBox(v), "Ctrl+K"], ["Burayı tamamla", () => suggest(v), "Alt+\\"], null,
    ["Kes", () => { say("copy", {text: w.text}); v.dispatch(v.state.replaceSelection("")); }], ["Kopyala", () => say("copy", {text: w.text})], ["Yapıştır", () => say("paste")], ["Biçimlendir", () => say("format", {path: now, text: v.state.doc.toString()}), "Shift+Alt+F"]]);
}
function aiBox(v) { const b = $("ai"), i = $("say"), w = where(v); $("which").textContent = `${now.split("/").pop()} · satır ${w.from}` + (w.to > w.from ? `–${w.to}` : ""); b.hidden = false; i.value = ""; i.focus();
  i.onkeydown = e => { if (e.key === "Escape") { b.hidden = true; v.focus(); } if (e.key === "Enter" && i.value.trim()) { b.hidden = true; v.focus(); say("ai", {...w, words: i.value.trim()}); } e.stopPropagation(); }; }

// ── what Python calls ────────────────────────────────────────────────────────
window.ide = {
  open({path, text, line = 0, readonly = false}) { if (!tabs.has(path)) { const state = fresh(path, text, readonly); tabs.set(path, {state, saved: state.doc, readonly}); } show(path, line); },
  saved(path, problem) { const tab = tabs.get(path); if (!tab) return; if (problem === "stale") { tab.stale = true; draw(); return; } if (!problem) { tab.saved = tab.sent || textOf(path); tab.stale = false; } mark(path, tab); draw(); },
  refresh(path, text) { const tab = tabs.get(path); if (!tab || tab.diff) return; const doc = textOf(path); if (doc.toString() === text) { tab.saved = doc; tab.stale = false; mark(path, tab); draw(); return; }
    if (tab.dirty) { clearTimeout(tab.timer); tab.stale = true; draw(); return; } this.take(path, text); },
  take(path, text) { const tab = tabs.get(path); if (!tab) return; const change = s => { const a = s.doc.toString(); let i = 0, j = 0; const n = Math.min(a.length, text.length); while (i < n && a[i] === text[i]) i++; while (j < n - i && a[a.length - 1 - j] === text[text.length - 1 - j]) j++;
      return {changes: {from: i, to: a.length - j, insert: text.slice(i, text.length - j)}, annotations: Transaction.userEvent.of("agent")}; };
    clearTimeout(tab.timer); if (path === now && view) { view.dispatch(change(view.state)); tab.saved = view.state.doc; } else { tab.state = tab.state.update(change(tab.state)).state; tab.saved = tab.state.doc; } clearTimeout(tab.timer); tab.dirty = false; tab.stale = false; say("dirty", {path, dirty: false}); draw(); },
  reformat(path, text) { if (path !== now || !view) return; const a = view.state.doc.toString(); if (a === text) return; let i = 0, j = 0; const n = Math.min(a.length, text.length); while (i < n && a[i] === text[i]) i++; while (j < n - i && a[a.length - 1 - j] === text[text.length - 1 - j]) j++;
    view.dispatch({changes: {from: i, to: a.length - j, insert: text.slice(i, text.length - j)}}); },
  moved(from, to) { for (const [p, tab] of [...tabs]) if (p === from || p.startsWith(from + "/")) { const q = to + p.slice(from.length); keep(); const text = textOf(p).toString(), was = p === now; tabs.delete(p); const state = fresh(q, text); tabs.set(q, {...tab, state, saved: tab.dirty ? tab.saved : state.doc}); if (was) { now = ""; show(q); } } draw(); },
  close: (path, sure) => close(path, sure), saveAll: () => [...tabs.keys()].forEach(p => save(p)), save: () => save(now), force: () => save(now, true), find: () => view && openSearchPanel(view), focus: () => view && view.focus(), undo: () => view && undo(view), redo: () => view && redo(view),
  diff(path, before, after) { const key = "fark:" + path; if (tabs.has(key)) close(key, true); tabs.set(key, {diff: {path, before, now: after}}); show(key); },
  problems(path, rows) { if (path !== now || !view) return; const d = view.state.doc; view.dispatch(setDiagnostics(view.state, rows.filter(r => r.line <= d.lines).map(r => { const l = d.line(Math.max(1, r.line)); const from = Math.min(l.to, l.from + Math.max(0, (r.col || 1) - 1));
      return {from, to: Math.max(from, l.to), severity: r.kind || "error", message: r.text}; }))); $("faults").textContent = rows.length ? `${rows.length} sorun` : ""; },
  suggestion(path, at, text) { if (path === now && view && view.state.selection.main.head === at) view.dispatch({effects: setGhost.of(text ? {at, text} : null)}); $("busy").textContent = text ? "Tab: al · Esc: bırak" : ""; if (text) setTimeout(() => $("busy").textContent = "", 6000); },
  note: text => { $("busy").textContent = text; }, paste: text => view && view.dispatch(view.state.replaceSelection(text)),
  names: rows => { symbols = rows.map(([label, type]) => ({label, type, boost: -1})); },
  wear(look, more) { for (const [k, v] of Object.entries(look)) document.documentElement.style.setProperty("--" + k, v); document.documentElement.style.colorScheme = more.light ? "light" : "dark"; prefs = {...prefs, ...more};
    if (view) view.dispatch({effects: [parts.wrap.reconfigure(prefs.wrap ? EditorView.lineWrapping : []), parts.map.reconfigure(mapOf())]}); },
  reset() { for (const p of [...tabs.keys()]) { clearTimeout(tabs.get(p).timer); tabs.delete(p); } now = ""; show(""); },
  look: () => ({now, text: view ? view.state.doc.toString() : "", tabs: [...tabs.keys()], dirty: [...tabs].filter(([, x]) => x.dirty).map(([p]) => p), stale: [...tabs].filter(([, x]) => x.stale).map(([p]) => p), undo: view ? undoDepth(view.state) : 0, ghost: view && view.state.field(ghost) ? view.state.field(ghost).text : ""})};
$("mine").onclick = () => save(now, true); $("theirs").onclick = () => say("reload", {path: now});
new QWebChannel(qt.webChannelTransport, c => { py = c.objects.py; say("ready"); });
