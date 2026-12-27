"""The tools with which Kod Ajanı understands a project, checks it and remembers it. Mixed into engine.Session.

They are few on purpose: a small model that must choose among sixty tools chooses badly. What git, gh and the test programs do themselves goes
through `run`, with its questions and its protection; check_project only knows which of them this project has.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from code_chat import index
from code_chat.memory import KINDS, Memory
from code_chat.studio import _tool

TOOLS = [
    _tool("project_map", "Projenin haritası: diller, giriş dosyaları, modüller, adresler, tablolar ve isteğe uyan dosyalar. Tanımadığın projede önce bunu çağır.", request="Neyle ilgilendiğin"),
    _tool("find_symbol", "Bir işlevin, sınıfın ya da değişkenin nerede tanımlandığını ve nerelerde kullanıldığını bul. Adını ya da davranışını değiştirmeden önce kullan.", ["name"], name="Ad", path="Hangi dosyadan bakıldığı"),
    _tool("inspect_code", "Kodu incele. what: file (bir dosyanın özeti), unused (kullanılmayan), twins (aynısı yazılmış), risks (güvenlik).", ["what"],
          what={"type": "string", "enum": ["file", "unused", "twins", "risks"]}, path="file için dosya yolu"),
    _tool("check_project", "Projenin kendi denetimlerini çalıştır; hangileri varsa bulur. Kod değiştirdikten sonra bununla dene. what: all, syntax, lint, types, test, build, risks.", ["what"],
          what={"type": "string", "enum": ["all", "syntax", "lint", "types", "test", "build", "risks"]}, target="Yalnız bir test dosyası ya da testi (isteğe bağlı)"),
    _tool("project_memory", "Bu projenin kalıcı hafızası. Kalıcı bir karar, nedeni, bilinen hata ya da proje tercihi çıkınca add ile tek cümle yaz. Yanlışsa fix, geçersizse forget.", ["action"],
          action={"type": "string", "enum": ["add", "search", "fix", "forget"]}, text="Metin ya da aranan", kind={"type": "string", "enum": [k for k in KINDS if k != "is"]}, id="fix ve forget için kaydın kimliği"),
]
NAMES = {t["name"] for t in TOOLS}
LOOKS = {"project_map", "find_symbol", "inspect_code"}

_FRAMES = [re.compile(r'File "([^"\n]+)", line (\d+)'), re.compile(r"\(?((?:[A-Za-z]:)?[^\s():'\"]+\.(?:[cm]?[jt]sx?|vue|svelte)):(\d+):\d+\)?"), re.compile(r"^\s*([^\s(:]+\.\w{1,5})\((\d+),\d+\):", re.M),
           re.compile(r"(?:^|\s|-->\s*)((?:[A-Za-z]:)?[\w./\\-]+\.(?:py|go|rs|c|cc|cpp|h|hpp|java|kt|cs|php|rb|swift|dart|scss|css)):(\d+)", re.M), re.compile(r"\bin ((?:[A-Za-z]:)?[\w./\\-]+\.(?:php|cs)):?(?:line| on line)? ?(\d+)")]
_WHAT = re.compile(r"^(?:E\s+)?((?:[\w.]+\.)?[A-Z]\w*(?:Error|Exception|Warning|Interrupt|Exit)\b.*|error(?:\[\w+\]|\sTS\d+)?:.*|.*\berror TS\d+:.*|FAILED .*|npm ERR! .*|panic: .*)$", re.M)
_HINTS = ((r"ModuleNotFoundError: No module named '([\w.]+)'|ImportError: No module named (\w+)", "“{0}” paketi kurulu değil ya da dosya adı yanlış. Projede böyle bir dosya yoksa pip ile kur."),
          (r"Cannot find (?:module|package) '([^'.][^']*)'", "“{0}” kurulu değil: npm install ile kur."), (r"EADDRINUSE|Address already in use", "Bu adres başka bir programca kullanılıyor; başka bir port seç."),
          (r"no such table: (\w+)", "“{0}” tablosu yok; veritabanı kurulumu ya da göç çalışmamış."), (r"UnicodeDecodeError|UnicodeEncodeError", "Dosyayı encoding=\"utf-8\" ile aç."),
          (r"ConnectionRefusedError|ECONNREFUSED", "Bağlanılan program çalışmıyor."), (r"\b(?:401|403) (?:Client Error|Unauthorized|Forbidden)", "Sunucu izni reddetti; anahtar ya da yetki eksik."))


def where(output: str, folder: Path) -> str:
    """What failed, and the lines of the project it happened in, taken out of a program's output. '' when nothing is recognised."""
    folder, spots = Path(folder).resolve(), []
    for shape in _FRAMES:
        for m in shape.finditer(output):
            p = Path(m[1])
            p = (p if p.is_absolute() else folder / p)
            try:
                p = p.resolve()
                if folder not in p.parents or not p.is_file() or "node_modules" in p.parts or "site-packages" in p.parts:
                    continue
            except (OSError, ValueError):
                continue
            spot = (p, int(m[2]))
            if spot in spots:
                spots.remove(spot)
            spots.append(spot)
    said = list(dict.fromkeys(x.strip()[:300] for x in _WHAT.findall(output)))[-3:]
    if not spots and not said:
        return ""
    from core.code_checks import Protection
    guard, out = Protection(folder), ["[Hatanın yeri]"] + said
    for p, line in spots[-3:][::-1]:
        rel = p.relative_to(folder).as_posix()
        if guard.reason(rel):
            continue
        rows = p.read_text(encoding="utf-8", errors="replace").splitlines()
        out.append(f"{rel}:{line}")
        out += [f"{'>' if n == line else ' '} {n:4} {rows[n - 1][:200]}" for n in range(max(1, line - 2), min(len(rows), line + 2) + 1)]
    for shape, hint in _HINTS:
        m = re.search(shape, output)
        if m:
            out.append("İpucu: " + hint.format(*(g for g in m.groups() if g)))
    return "\n".join(out)


def checks(folder: Path, what: str, target: str = "") -> tuple[list[tuple[str, str]], list[str]]:
    """([(name, command)], what this project has no check for). Only what is really installed."""
    from core.code_checks import _has_module, detect_stack
    folder, stack = Path(folder), detect_stack(folder)
    have: dict[str, str] = {}
    py = stack["python"]
    if py:
        if stack["test_name"] in ("pytest", "unittest"):
            words = stack["test_cmd"][1:]
            have["test"] = "python " + " ".join(words) + (f" {target}" if target and stack["test_name"] == "pytest" else "")
            if target and stack["test_name"] == "unittest":
                have["test"] = "python -m unittest " + target.removesuffix(".py").replace("\\", ".").replace("/", ".")
        if _has_module(py, "ruff"):
            have["lint"] = "python -m ruff check ."
        elif shutil.which("ruff"):
            have["lint"] = "ruff check ."
        elif _has_module(py, "flake8"):
            have["lint"] = "python -m flake8"
        if _has_module(py, "mypy"):
            have["types"] = "python -m mypy ."
    pkg = folder / "package.json"
    if pkg.is_file() and shutil.which("npm") and (folder / "node_modules").is_dir():
        try:
            scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}
        except (ValueError, OSError):
            scripts = {}
        for key, names in (("lint", ("lint",)), ("types", ("typecheck", "type-check", "types", "tsc")), ("test", ("test:run", "test:unit", "test")), ("build", ("build",))):
            name = next((n for n in names if n in scripts and "no test specified" not in scripts[n]), "")
            if name and key not in have:
                have[key] = f"npm run {name}" + (f" -- {target}" if target and key == "test" else "")
        if "types" not in have and (folder / "tsconfig.json").is_file() and (folder / "node_modules" / "typescript").is_dir():
            have["types"] = "npx tsc --noEmit"
    for mark, exe, rows in (("go.mod", "go", {"lint": "go vet ./...", "test": "go test ./...", "build": "go build ./..."}), ("Cargo.toml", "cargo", {"lint": "cargo check", "test": "cargo test", "build": "cargo build"}),
                            ("pubspec.yaml", "flutter", {"lint": "flutter analyze", "test": "flutter test"}), ("pom.xml", "mvn", {"test": "mvn -q test", "build": "mvn -q package"})):
        if (folder / mark).is_file() and shutil.which(exe):
            for k, v in rows.items():
                have.setdefault(k, v)
    if list(folder.glob("*.sln")) + list(folder.glob("*.csproj")) and shutil.which("dotnet"):
        have.setdefault("build", "dotnet build")
        have.setdefault("test", "dotnet test")
    want = ("lint", "types", "test", "build") if what == "all" else (what,)
    return [(k, have[k]) for k in want if k in have], [k for k in want if k not in have and k in ("lint", "types", "test", "build")]


SAY = {"syntax": "Sözdizimi", "lint": "Kod kuralları", "types": "Türler", "test": "Testler", "build": "Derleme", "risks": "Güvenlik"}


class Insight:
    @property
    def index(self) -> index.Index:
        return index.of(self.folder, self.store.parent / "dizin")

    @property
    def memory(self) -> Memory:
        return Memory(self.folder, self.store.parent)

    def _insight(self, ws, name: str, args: dict) -> tuple[str, bool]:
        text = lambda k: str(args.get(k) or "").strip()                                   # noqa: E731
        item = self._item("tool", tool=name, target=text("name") or text("path") or text("target") or text("text") or text("what") or text("request"), status="run", output="", diff="", add=0)
        self._state({"project_map": "Projeyi inceliyor", "find_symbol": "Kodda arıyor", "inspect_code": "Kodu inceliyor", "check_project": "Denetliyor", "project_memory": "Hafızaya bakıyor"}[name])
        ok = True
        if name == "check_project":
            said, ok = self._gate(ws, item, text("what") or "all", text("target"))
        else:
            if name != "project_memory":
                self._beside(lambda: self.index.refresh(self._check))
            said = getattr(self, "_see_" + name)(text)
        self._update(item, status="fail" if said.startswith("Hata") else "ok", output=said[:8000])
        return said, ok

    def _see_project_map(self, text) -> str:
        return self.index.map(9000, text("request"))

    def _see_find_symbol(self, text) -> str:
        name, near = text("name"), text("path")
        found = self.index.find(name, near)
        used = self.index.references(name, near or (found[0]["path"] if found else ""))
        if not found and not used:
            close = self.index.symbols(name.rsplit(".", 1)[-1][:max(3, len(name) - 3)], 8)
            return f"“{name}” bulunamadı." + (" Benzerleri: " + ", ".join(f"{s['name']} ({s['path']}:{s['line']})" for s in close) if close else "")
        spots = {(r["path"], r["line"]) for r in found}
        used = [r for r in used if (r["path"], r["line"]) not in spots]
        return "\n".join(["Tanımı:"] + [f"- {r['path']}:{r['line']} {r['kind']} {r['inside'] + '.' if r['inside'] else ''}{r['name']}" + (f" — {r['about']}" if r["about"] else "") for r in found[:20]]
                         + [f"Kullanıldığı {len(used)} satır:"] + [f"- {r['path']}:{r['line']} {r['text']}" for r in used[:80]] + (["…"] if len(used) > 80 else []))

    def _see_inspect_code(self, text) -> str:
        what = text("what")
        if what == "file":
            rel = text("path").replace("\\", "/").removeprefix("./")
            return self.index.outline(rel) or f"Hata: {rel} dizinde yok (gizli, korumalı ya da adı yanlış olabilir)."
        rows = self._beside({"unused": self.index.unused, "twins": self.index.twins, "risks": self.index.risks}.get(what, self.index.risks))
        note = {"unused": "Adı projede başka yerde geçmeyenler. Dışarıdan ya da adıyla çağrılanlar yanlış görünebilir; silmeden önce bak. Yalnız Python.", "twins": "Gövdesi aynı olan Python işlevleri.",
                "risks": "Kalıpla bulunan riskli satırlar. Her birini okuyup gerçekten sorun mu karar ver."}.get(what, "")
        return note + "\n" + ("\n".join("- " + r for r in rows[:150]) or "Bir şey bulunmadı.")

    def _see_project_memory(self, text) -> str:
        if not self.settings["project_memory"] or self.temporary:
            return "Hata: proje hafızası bu sohbette kapalı."
        m, what = self.memory, text("action")
        if what == "search":
            return "\n".join(f"- [{n['id']}] {KINDS[n['kind']]}: {n['text']}" for n in m.search(text("text"))) or "Bununla ilgili kayıt yok."
        return m.add(text("text"), text("kind")) if what == "add" else m.fix(text("id"), text("text")) if what == "fix" else m.forget(text("id")) if what == "forget" else "Hata: action add, search, fix ya da forget olmalı."

    def _gate(self, ws, item: dict, what: str, target: str) -> tuple[str, bool]:
        """The project's own checks, one after the other, each through `run` with its question to the user."""
        rows, out, ok = [], [], True
        if what in ("all", "syntax"):
            bad = ws.syntax_problems()
            rows.append(("syntax", not bad, "; ".join(bad[:5])))
        runs, none = self._beside(lambda: checks(self.folder, what, target)) if what not in ("syntax", "risks") else ([], [])
        for kind, command in runs:
            said, ok = self._tool(ws, "run", {"command": command, "timeout": max(300, self.settings["command_seconds"])})
            if not ok:
                rows.append((kind, None, "izin verilmedi"))
                break
            empty = kind == "test" and re.search(r"no tests ran|Ran 0 tests|exit code 5\b", said)
            good = bool(re.search(r"^exit code 0\b", said, re.M)) and not re.search(r"^exit code (?!0\b)", said, re.M)
            rows.append((kind, None if empty else good, "çalışacak test yok" if empty else command))
            if not good and not empty:
                out.append(f"── {SAY[kind]} ──\n{said[-5000:]}")
        if what in ("all", "risks"):
            self._beside(lambda: self.index.refresh(self._check))
            mine = [r for r in self._beside(self.index.risks) if what == "risks" or r.rsplit(":", 1)[0] in ws.changed]
            rows.append(("risks", not mine, "; ".join(mine[:8])))
        head = "\n".join(f"{SAY[k]}: " + ("geçti" if good else "çalışmadı" if good is None else "KALDI") + (f" ({why})" if why else "") for k, good, why in rows)
        if none:
            head += "\nBu projede olmayan denetimler: " + ", ".join(SAY[k].lower() for k in none) + ". Bunlara 'geçti' deme."
        return (head + ("\n\n" + "\n\n".join(out) if out else "")).strip(), ok
