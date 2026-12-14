"""Mimari stüdyo — the architect's drawing set from spoken directions.

One building model (the same plan FRIDAY's Blender engine builds) gives every
drawing an architect hands over: kat planları, A-A / B-B kesitleri, dört
görünüş, çatı planı, alan tablosu; as an AutoCAD DXF (2D set), a 3D DXF, an
A3 PDF set with title blocks and pictures on FRIDAY's screen. The same model
is built in Blender in 3D, and a change ("balkonu kaldır", "salonu 1 m
büyüt") updates plans, sections, elevations and the 3D model together.
The user is the architect: FRIDAY draws exactly what they say.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

PLUGIN = {
    "name": "architect",
    "description": (
        "Mimari stüdyo (kullanıcı mimar): Türkçe tariften bina projesi ve TAM ÇİZİM SETİ üretir — kat planları, "
        "A-A/B-B kesitleri, ön/arka/sol/sağ görünüşler, çatı planı, alan tablosu; AutoCAD DXF (2B set + 3B model), "
        "A3 PDF pafta seti ve ekranda resim. action=design yeni proje ('3+1 iki katlı villa çiz', 'kesit ve görünüşleri "
        "çıkar'); edit son projede YALNIZCA söylenen değişiklik ('balkonu kaldır', 'salonu 1 m büyüt', 'çatıyı kırma yap') "
        "— planlar, kesitler, görünüşler ve 3B birlikte güncellenir; show çizimi ekranda göster (which: plan, kesit, "
        "gorunus, cati, alan, hepsi); blender aynı binayı Blender'da 3B kurar; from_blender son Blender binasının "
        "çizimlerini çıkarır; autocad DXF'i AutoCAD'de açar (kuruluysa DWG'ye de çevirir); check teknik kontrol "
        "(oda alanları, merdiven, pencere/ışık oranı, koridor); areas alan hesabı; teach kullanıcının kuralını öğren "
        "('yatak odaları en az 12 m² olsun', 'benim tarzım…'); rules öğrenilen kurallar; acad AutoCAD komutu/yöntemi "
        "sorusu ('AutoCAD'de tarama nasıl yapılır'); list projeler; sample örnek proje çiz; status son durum."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "design | edit | show | blender | from_blender | autocad | check | "
                                                    "areas | teach | rules | acad | list | sample | status"},
        "request": {"type": "STRING", "description": "design/edit: the user's brief or change, complete, in their words; "
                                                     "teach: the rule; acad: the AutoCAD question"},
        "which": {"type": "STRING", "description": "show: plan | kesit | gorunus | cati | alan | hepsi (default plan)"},
        "project": {"type": "STRING", "description": "Optional project folder name (default: the last one)"},
    }, "required": ["action"]},
}

PLUGIN_SETTINGS = {
    "title": "Mimari stüdyo",
    "fields": [{"key": "acad_path", "type": "text", "label": "AutoCAD (acad.exe) yolu",
                "placeholder": "Otomatik bulmak için boş bırak"}],
}

from core.identity import artifact_home

ROOT = artifact_home(Path.home()) / "Mimari"
_busy = threading.Lock()
_status = "Henüz mimari proje çizilmedi."

SAMPLE = {
    "name": "Örnek Villa", "width": 14, "depth": 10, "floors": 2, "floor_height": 3.0, "wall": 0.25,
    "inner_wall": 0.12, "slab": 0.2,
    "rooms": [{"name": "Salon", "rect": [-6.75, -4.75, 1.5, 0.5]}, {"name": "Mutfak", "rect": [1.5, -4.75, 6.75, 0.5]},
              {"name": "Hol", "rect": [-6.75, 0.5, 1.5, 4.75]}, {"name": "Merdiven", "rect": [1.5, 0.5, 4.0, 4.75]},
              {"name": "WC", "rect": [4.0, 0.5, 6.75, 4.75]}],
    "floor_rooms": {"1": [{"name": "Yatak Odası 1", "rect": [-6.75, -4.75, 0, 0.5]},
                          {"name": "Yatak Odası 2", "rect": [0, -4.75, 6.75, 0.5]},
                          {"name": "Koridor", "rect": [-6.75, 0.5, 1.5, 4.75]},
                          {"name": "Merdiven", "rect": [1.5, 0.5, 4.0, 4.75]},
                          {"name": "Banyo", "rect": [4.0, 0.5, 6.75, 4.75]}]},
    "windows": {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2, "sides": ["front", "back", "left", "right"]},
    "entrance": {"side": "front", "x": -2.0, "width": 1.6, "height": 2.4, "canopy": True},
    "balconies": {"side": "front", "width": 3.4, "depth": 1.4, "from_floor": 1, "positions": [3.5], "rail": "glass"},
    "stairs": {"rect": [1.5, 0.6, 4.0, 4.65]},
    "roof": {"type": "hip", "pitch": 30, "overhang": 0.5},
}

WHICH = {"plan": ("PLANI",), "kesit": ("KESİTİ",), "gorunus": ("GÖRÜNÜŞ",), "görünüş": ("GÖRÜNÜŞ",),
         "cati": ("ÇATI",), "çatı": ("ÇATI",), "alan": ("ALAN",)}


# ── the architect's own rules ────────────────────────────────────────────────
def rules() -> list[str]:
    try:
        from memory import config_manager as cm
        return list((cm.get_plugin_config("architect") or {}).get("rules") or [])
    except Exception:
        return []


def teach(rule: str) -> str:
    from memory import config_manager as cm
    rule = " ".join(str(rule or "").split())[:300]
    if not rule:
        return "Hangi kuralı öğrenmemi istersin?"
    have = rules()
    if rule not in have:
        have.append(rule)
    cm.save_plugin_config("architect", {"rules": have[-60:]})
    return f"Öğrendim; bundan sonra her projede uygulayacağım: {rule}"


def brief_with_rules(request: str) -> str:
    own = rules()
    extra = ("\nThe architect's standing rules (apply them unless this request says otherwise):\n- " + "\n- ".join(own)) \
        if own else ""
    return f"{request}{extra}"


# ── technical check ─────────────────────────────────────────────────────────
BEDROOM = re.compile(r"yatak|oda\b|çocuk|misafir|bedroom", re.I)
LIVING = re.compile(r"salon|oturma|living", re.I)
WET = re.compile(r"wc|banyo|duş|tuvalet|lavabo|bath", re.I)
CORRIDOR = re.compile(r"koridor|hol|antre|giriş|corridor", re.I)


def check(plan: dict) -> list[str]:
    """Common technical checks an architect runs on a sketch. General good practice — not a legal ruling."""
    from core import arch_drawings as ad
    b = ad.Building(plan)
    out = []
    for f in b.levels:
        label = "Zemin kat" if f.level == 0 else f"{f.level}. kat"
        win_area = {}
        for w in f.walls:
            if not w.side:
                continue
            for o in w.openings:
                if o.kind not in ("window", "balcony"):
                    continue
                p = w.point(o.u)
                for r in f.rooms:
                    x0, y0, x1, y1 = (float(v) for v in r["rect"])
                    if min(x0, x1) - 0.3 <= p[0] <= max(x0, x1) + 0.3 and min(y0, y1) - 0.3 <= p[1] <= max(y0, y1) + 0.3:
                        win_area[r["name"]] = win_area.get(r["name"], 0.0) + o.width * o.height
                        break
        for r in f.rooms:
            name = str(r.get("name", ""))
            a = ad.net_area(r, b)
            x0, y0, x1, y1 = (float(v) for v in r["rect"])
            short = min(abs(x1 - x0), abs(y1 - y0))
            if BEDROOM.search(name) and a < 9:
                out.append(f"{label} · {name}: {a:.1f} m² — yatak odası için küçük (genelde ≥ 9 m²).")
            if LIVING.search(name) and a < 16:
                out.append(f"{label} · {name}: {a:.1f} m² — salon için küçük (genelde ≥ 16 m²).")
            if (BEDROOM.search(name) or LIVING.search(name)) and short < 2.5:
                out.append(f"{label} · {name}: dar kenar {short:.2f} m — yaşama odası için dar (genelde ≥ 2.5 m).")
            if CORRIDOR.search(name) and short < 1.1:
                out.append(f"{label} · {name}: genişlik {short:.2f} m — koridor dar (genelde ≥ 1.10 m).")
            needs_light = BEDROOM.search(name) or LIVING.search(name) or re.search(r"mutfak|kitchen", name, re.I)
            if needs_light and a > 0:
                ratio = win_area.get(name, 0.0) / a
                if ratio < 1 / 8:
                    out.append(f"{label} · {name}: pencere alanı döşemenin %{ratio * 100:.0f}'i — gün ışığı için "
                               "genelde en az 1/8 (%12.5) istenir.")
    if b.stairs:
        import math
        x0, y0, x1, y1 = (float(v) for v in b.stairs)
        n = max(2, math.ceil(b.fh / 0.18))
        rise = b.fh / n
        width = min(abs(x1 - x0), abs(y1 - y0))
        L = max(abs(x1 - x0), abs(y1 - y0))
        flights = 1 if L >= n * 0.27 else 2
        tread = (L - (1.2 if flights == 2 else 0)) / (n if flights == 1 else math.ceil(n / 2))
        blondel = 2 * rise * 100 + tread * 100
        if not 60 <= blondel <= 65:
            out.append(f"Merdiven: rıht {rise * 100:.1f} cm, basamak {tread * 100:.1f} cm → 2r+b = {blondel:.0f} cm "
                       "(rahat merdiven için 60–65 cm).")
        if width / (2 if flights == 2 else 1) < 1.0:
            out.append(f"Merdiven kol genişliği {width / (2 if flights == 2 else 1):.2f} m — genelde ≥ 1.00 m (konutta).")
    elif b.floors > 1:
        out.append("Birden çok kat var ama merdiven yok.")
    if b.fh < 2.8:
        out.append(f"Kat yüksekliği {b.fh:.2f} m — net yükseklik düşük kalabilir (genelde brüt ≥ 2.80 m).")
    return out


# ── projects ────────────────────────────────────────────────────────────────
def _slug(text: str) -> str:
    low = str(text or "proje").translate({ord("İ"): "i", ord("I"): "ı"}).lower()
    s = re.sub(r"[^0-9a-zçğıöşü]+", "-", low).strip("-")
    return (s or "proje")[:40]


def projects() -> list[Path]:
    if not ROOT.is_dir():
        return []
    return sorted((p for p in ROOT.iterdir() if (p / "plan.json").is_file()), key=lambda p: p.stat().st_mtime)


def project_dir(name: str = "") -> Path | None:
    found = projects()
    if name:
        for p in reversed(found):
            if name.lower() in p.name.lower():
                return p
    return found[-1] if found else None


def draw(plan: dict, folder: Path, architect: str = "") -> dict:
    """Every drawing of the plan into folder; returns the files made."""
    from core import arch_drawings as ad
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    ds = ad.drawing_set(plan)
    files = {"pngs": []}
    for k, d in enumerate(ds, 1):
        png = folder / f"{k:02d}-{_slug(d.title)}.png"
        ad.write_png(d, png, 55)
        files["pngs"].append((d.title, png))
    (folder / "cizimler.json").write_text(json.dumps([{"title": t, "file": p_.name} for t, p_ in files["pngs"]],
                                                     ensure_ascii=False), encoding="utf-8")
    files["dxf"] = ad.write_dxf(ds, folder / "cizim-seti.dxf")
    files["dxf3d"] = ad.write_dxf_3d(plan, folder / "model-3b.dxf")
    files["pdf"] = ad.write_pdf(ds, folder / "pafta-seti.pdf",
                                {"project": plan.get("name", "Proje"), "architect": architect,
                                 "date": time.strftime("%d.%m.%Y")})
    b = ad.Building(plan)
    (folder / "alan-tablosu.txt").write_text(ad.area_text(b), encoding="utf-8")
    notes = check(plan)
    (folder / "teknik-kontrol.txt").write_text("\n".join(notes) or "Kontrollerde sorun görülmedi.", encoding="utf-8")
    files["check"] = notes
    files["areas"] = ad.area_text(b)
    return files


def _architect_name() -> str:
    try:
        from memory import config_manager as cm
        return cm.get_user_name() or ""
    except Exception:
        return ""


def new_project(request: str, plan: dict | None = None) -> tuple[Path, dict, dict]:
    if plan is None:
        from plugins import _blender_brain as brain
        plan = brain.make_plan(brief_with_rules(request))
        if request:
            plan.setdefault("brief", request)
    folder = ROOT / f"{time.strftime('%Y%m%d-%H%M')}-{_slug(plan.get('name') or request)}"
    n = 2
    while folder.exists():
        folder = folder.with_name(f"{folder.name.rsplit('-v', 1)[0]}-v{n}")
        n += 1
    files = draw(plan, folder, _architect_name())
    return folder, plan, files


def edit_project(folder: Path, instruction: str) -> tuple[Path, dict, dict]:
    from plugins import _blender_brain as brain
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    new = brain.edit_plan(plan, instruction)
    new.setdefault("user_rules", plan.get("user_rules") or [])
    history = list(plan.get("history") or []) + [instruction]
    new["history"] = history[-30:]
    version = 1 + len(history)
    out = folder.parent / f"{folder.name.split('-v')[0]}-v{version}"
    files = draw(new, out, _architect_name())
    return out, new, files


def _summary(folder: Path, plan: dict, files: dict) -> str:
    from core import arch_drawings as ad
    b = ad.Building(plan)
    lines = [f"{plan.get('name', 'Proje')}: {b.floors} kat, {b.W:g} × {b.D:g} m, kat yüksekliği {b.fh:g} m, "
             f"{'kırma' if b.roof_type == 'hip' else 'beşik' if b.roof_type == 'gable' else 'teras'} çatı.",
             "Çizimler: " + ", ".join(t for t, _p in files["pngs"]) + ".",
             f"AutoCAD: {files['dxf'].name} (2B set) ve {files['dxf3d'].name} (3B model) — birim metre.",
             f"PDF: {files['pdf'].name} (A3 paftalar).",
             files["areas"]]
    if files["check"]:
        lines.append("Teknik kontrol notları:\n- " + "\n- ".join(files["check"][:12]))
    else:
        lines.append("Teknik kontrol: sorun görülmedi.")
    lines.append(f"Klasör: {folder}")
    return "\n".join(lines)


def _show(player, files, which="plan"):
    if player is None or not hasattr(player, "show_image"):
        return
    keys = WHICH.get(str(which or "plan").lower())
    chosen = [(t, p) for t, p in files["pngs"] if keys is None or any(k in t for k in keys)] or [files["pngs"][0]]
    player.show_image(str(chosen[0][1]), chosen[0][0])


def _files_of(folder: Path) -> dict:
    try:
        pngs = [(e["title"], folder / e["file"]) for e in json.loads((folder / "cizimler.json").read_text(encoding="utf-8"))]
    except Exception:
        pngs = []
    return {"pngs": pngs, "dxf": folder / "cizim-seti.dxf", "dxf3d": folder / "model-3b.dxf",
            "pdf": folder / "pafta-seti.pdf"}


# ── AutoCAD ─────────────────────────────────────────────────────────────────
def autocad_paths() -> dict:
    """{'acad': path, 'console': accoreconsole path} of the newest AutoCAD found."""
    found = {}
    try:
        from memory import config_manager as cm
        own = str((cm.get_plugin_config("architect") or {}).get("acad_path") or "").strip().strip('"')
    except Exception:
        own = ""
    if own and Path(own).is_file():
        found["acad"] = Path(own)
        if (Path(own).parent / "accoreconsole.exe").is_file():
            found["console"] = Path(own).parent / "accoreconsole.exe"
    if os.name != "nt":
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", "")):
        if not base:
            continue
        autodesk = Path(base) / "Autodesk"
        if not autodesk.is_dir():
            continue
        for d in sorted(autodesk.glob("AutoCAD*"), reverse=True):
            if (d / "acad.exe").is_file():
                found.setdefault("acad", d / "acad.exe")
                if (d / "accoreconsole.exe").is_file():
                    found.setdefault("console", d / "accoreconsole.exe")
    return found


def to_dwg(dxf: Path) -> Path | None:
    """With AutoCAD installed: the DXF saved as a DWG by AutoCAD's own console."""
    console = autocad_paths().get("console")
    if not console:
        return None
    dwg = dxf.with_suffix(".dwg")
    script = dxf.with_suffix(".scr")
    script.write_text(f'_.ZOOM _E\n_.SAVEAS 2018 "{dwg}"\n_.QUIT _Y\n', encoding="utf-8")
    try:
        subprocess.run([str(console), "/i", str(dxf), "/s", str(script)], capture_output=True, timeout=180,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        print(f"[Mimari] DWG'ye çevrilemedi: {exc}")
    finally:
        script.unlink(missing_ok=True)
    return dwg if dwg.is_file() else None


def open_in_autocad(path: Path) -> str:
    acad = autocad_paths().get("acad")
    if acad:
        subprocess.Popen([str(acad), str(path)])
        return f"AutoCAD'de açılıyor: {path.name}"
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606 — the user's own file, their default CAD program
            return f"AutoCAD bulunamadı; {path.name} varsayılan CAD programında açılıyor."
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(path)])
        return f"{path.name} varsayılan programda açılıyor."
    except Exception as exc:
        return f"AutoCAD bulunamadı ve dosya açılamadı ({exc}). Dosya: {path}"


ACAD_EXPERT = (
    "You are a senior architect and AutoCAD expert teaching a practising architect in Turkish. Answer with the exact "
    "AutoCAD commands (English command names with the underscore prefix, e.g. _HATCH), the order of clicks/options, "
    "layer and annotation-scale advice, and common mistakes. Keep it practical and short. Question: ")


# ── Blender ─────────────────────────────────────────────────────────────────
def build_in_blender(plan: dict, player=None) -> str:
    from plugins import blender_studio as bs
    import tempfile
    binary = bs.executable()
    bs.ROOT.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="proje-", dir=bs.ROOT))
    bs.building_project(binary, folder, str(plan.get("brief") or plan.get("name") or "bina"), plan=plan, player=player)
    pointer = folder / "latest.tmp"
    pointer.write_text(folder.name, encoding="utf8")
    pointer.replace(bs.ROOT / "latest.txt")
    if player is not None and hasattr(player, "show_image"):
        try:
            png, _ = bs.views_sheet(binary, folder / "scene.blend", folder)
            if png:
                player.show_image(str(folder / "views.png"), f"3B: {plan.get('name', 'Bina')}")
        except Exception as exc:
            print(f"[Mimari] 3B önizleme alınamadı: {exc}")
    return str(folder / "scene.blend")


def latest_blender_plan() -> dict | None:
    from plugins import blender_studio as bs
    try:
        name = (bs.ROOT / "latest.txt").read_text(encoding="utf8").strip()
        return json.loads((bs.ROOT / name / "plan.json").read_text(encoding="utf8"))
    except Exception:
        return None


# ── the tool ────────────────────────────────────────────────────────────────
def _log(player, text):
    if player is not None and hasattr(player, "write_log"):
        try:
            player.write_log(text)
        except Exception:
            pass


def _say(player, text):
    say = getattr(player, "request_say", None)
    if callable(say):
        try:
            say(text)
        except Exception:
            pass


def _background(player, title, work):
    """Long work off the voice thread; the result is shown and spoken when it is done."""
    global _status
    if not _busy.acquire(blocking=False):
        return "Bir önceki mimari işi hâlâ çiziyorum; bitince bunu da yaparım."

    def run():
        global _status
        try:
            text = work()
            _status = text.split("\n", 1)[0]
            if player is not None and hasattr(player, "show_content"):
                player.show_content(title, text)
            _say(player, f"[ARCHITECT_DONE] {text[:700]} | Mimara bir-iki Türkçe cümleyle ne çizildiğini ve "
                         "kontrol notlarını söyle; dosya yollarını okuma.")
        except Exception as exc:
            _status = f"{title} yapılamadı: {exc}"
            _log(player, f"SYS: {_status}")
            _say(player, f"[ARCHITECT_FAILED] {_status[:300]} | Bunu bir cümleyle dürüstçe söyle.")
        finally:
            _busy.release()
    threading.Thread(target=run, daemon=True, name="architect").start()
    return f"[STARTED] {title} başladı; bitince ekranda göstereceğim."


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _status
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        request = str(p.get("request") or "").strip()
        which = str(p.get("which") or "plan").strip().lower()

        if action == "teach":
            return teach(request)
        if action == "rules":
            own = rules()
            return ("Öğrendiğim kuralların:\n- " + "\n- ".join(own)) if own else "Henüz bana bir mimari kural öğretmedin."
        if action == "status":
            return _status
        if action == "list":
            found = projects()
            return ("Mimari projeler: " + ", ".join(p_.name for p_ in found[-10:])) if found else "Henüz mimari proje yok."
        if action == "acad":
            if not request:
                return "AutoCAD'de neyi soruyorsun?"
            from core import gemini
            return gemini.text(ACAD_EXPERT + request, tier=gemini.SMART) or "Şu an yanıt alınamadı."

        if action == "sample":
            folder, plan, files = new_project("", dict(SAMPLE))
            _show(player, files, which)
            _status = f"Örnek proje çizildi: {folder.name}"
            return _summary(folder, plan, files)

        if action == "design":
            if not request:
                return "Nasıl bir bina çizeyim? Kat sayısı, oda programı, ölçüler, çatı… ne istiyorsan söyle."

            def work():
                folder, plan, files = new_project(request)
                _show(player, files, which)
                return _summary(folder, plan, files)
            return _background(player, "Mimari proje", work)

        folder = project_dir(str(p.get("project") or ""))
        if action == "from_blender":
            plan = latest_blender_plan()
            if not plan:
                return "Blender'da çizimini çıkarabileceğim bir bina yok; önce Blender'da bina yaptır ya da design kullan."
            folder, plan, files = new_project("", plan)
            _show(player, files, which)
            return _summary(folder, plan, files)
        if folder is None:
            return "Henüz bir mimari proje yok. Önce 'design' ile bir bina tarif et ya da 'sample' ile örnek çizdir."
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))

        if action == "edit":
            if not request:
                return "Projede neyi değiştireyim?"

            def work():
                out, new, files = edit_project(folder, request)
                _show(player, files, which)
                return f"Değişiklik: {request}\n" + _summary(out, new, files)
            return _background(player, "Proje değişikliği", work)
        if action == "show":
            files = _files_of(folder)
            if not files["pngs"]:
                files = draw(plan, folder, _architect_name())
            if which in ("hepsi", "all", "tümü"):
                if files["pdf"].is_file():
                    return _open_file(files["pdf"])
            _show(player, files, which)
            return f"{which} ekranda. Klasör: {folder}"
        if action == "areas":
            from core import arch_drawings as ad
            return ad.area_text(ad.Building(plan))
        if action == "check":
            notes = check(plan)
            return ("Teknik kontrol:\n- " + "\n- ".join(notes)) if notes else "Teknik kontrolde sorun görülmedi."
        if action == "autocad":
            files = _files_of(folder)
            target = files["dxf3d"] if "3" in which else files["dxf"]
            if not target.is_file():
                files = draw(plan, folder, _architect_name())
                target = files["dxf3d"] if "3" in which else files["dxf"]
            dwg = to_dwg(target)
            return open_in_autocad(dwg or target) + (f" (DWG: {dwg.name})" if dwg else "")
        if action == "blender":
            return _background(player, "Blender'da 3B bina", lambda: f"Bina Blender'da 3B kuruldu: {build_in_blender(plan, player)}")
        return f"Bilinmeyen işlem: {action}"
    except Exception as exc:                                   # a plugin never raises
        return f"Mimari stüdyo hata verdi: {type(exc).__name__}: {exc}"


def _open_file(path: Path) -> str:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        return f"Pafta seti açılıyor: {path.name}"
    except Exception as exc:
        return f"Pafta seti açılamadı ({exc}): {path}"
