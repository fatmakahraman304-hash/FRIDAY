// Kod Ajanı's terminal tabs: xterm.js on real shells that Python keeps (code_chat/pty.py).
import {Terminal} from "@xterm/xterm";
import {FitAddon} from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
const $ = id => document.getElementById(id), make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const open = new Map(); let py = null, now = 0, theme = {}, size = 13, font = "monospace";
const say = (what, data = {}) => py && py.said(what, JSON.stringify(data));
const fit = () => { const x = open.get(now); if (!x || !$("screens").clientHeight || !$("screens").clientWidth) return; x.fit.fit(); say("resize", {id: now, cols: x.term.cols, rows: x.term.rows}); };
function show(id) { now = id; for (const [k, x] of open) x.box.hidden = k !== id; draw(); const x = open.get(id); if (x) { fit(); x.term.focus(); } $("empty").hidden = open.size > 0; }
function draw() { const bar = $("bar"); bar.replaceChildren(); for (const [id, x] of open) { const e = make("div", "tab" + (id === now ? " on" : "")); e.append(make("span", "", x.name + (x.code === undefined ? "" : ` · bitti (${x.code})`))); const b = make("button", "x"); b.setAttribute("aria-label", "Kapat"); b.onclick = ev => { ev.stopPropagation(); say("kill", {id}); window.term.gone(id); }; e.append(b); e.onclick = () => show(id); bar.append(e); } }
window.term = {
  start(id, name) { const box = make("div", "screen"); $("screens").append(box); const term = new Terminal({fontFamily: font, fontSize: size, theme, scrollback: 8000, cursorBlink: true, allowProposedApi: false}); const f = new FitAddon(); term.loadAddon(f); term.open(box); open.set(id, {term, fit: f, box, name});
    term.onData(d => say("type", {id, data: d}));
    term.attachCustomKeyEventHandler(e => { if (e.type !== "keydown") return true; const k = e.key.toLowerCase(), c = e.ctrlKey && !e.altKey;
      if (c && k === "c" && term.hasSelection()) { say("copy", {text: term.getSelection()}); term.clearSelection(); return false; } if (c && k === "v") { e.preventDefault(); say("paste"); return false; }
      const name = c && (e.key === "`" || e.code === "Backquote") ? "terminal" : c && e.shiftKey && k === "p" ? "commands" : c && e.shiftKey && k === "f" ? "find" : ""; if (name) { e.preventDefault(); say("command", {name}); return false; } return true; });
    show(id); },
  write(id, data) { const x = open.get(id); if (x) x.term.write(data); }, paste: text => { const x = open.get(now); if (x) x.term.paste(text); },
  ended(id, code) { const x = open.get(id); if (x) { x.code = code; x.term.write(`\r\n\x1b[2m[süreç bitti, çıkış kodu ${code}]\x1b[0m\r\n`); draw(); } },
  gone(id) { const x = open.get(id); if (!x) return; x.term.dispose(); x.box.remove(); open.delete(id); show(now === id ? [...open.keys()].pop() || 0 : now); }, focus: () => open.get(now)?.term.focus(),
  wear(look, more) { for (const [k, v] of Object.entries(look)) document.documentElement.style.setProperty("--" + k, v); size = more.size; font = more.font; theme = {background: look.side, foreground: look.text, cursor: look.accent, selectionBackground: look.line, ...(more.light ? {black: "#232325", white: "#6b6b70", brightWhite: "#232325", yellow: "#8a5a00", green: "#23794a", cyan: "#22769c", brightBlack: "#75757c"} : {})}; for (const x of open.values()) { x.term.options.theme = theme; x.term.options.fontSize = size; x.term.options.fontFamily = font; } fit(); },
  look: id => { const x = open.get(id || now); if (!x) return ""; const b = x.term.buffer.active, out = []; for (let i = 0; i < b.length; i++) out.push(b.getLine(i).translateToString(true)); return out.join("\n").trimEnd(); }};
new ResizeObserver(() => fit()).observe($("screens")); $("new").onclick = e => say("shells", {});
new QWebChannel(qt.webChannelTransport, c => { py = c.objects.py; say("ready"); });
