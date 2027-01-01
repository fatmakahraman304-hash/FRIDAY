"""The Holo Masa's workshop, the part that is kept on disk: the Marks of a drawing, and the folder a thing is made from.

    mark(ref, note, tested)     the drawing as it stands now is kept as the next Mark
    rows(ref), back(ref, n)     the Marks there are; one of them stands on the table again (undo brings back what stood there)
    produce(data)               every part as an STL of its own in millimetres, and a list of what it is made of and how

The trials themselves (load, fall, tilt) are worked out on the page: web/holo/strength.js, web/holo/forge.js.
"""
from __future__ import annotations

import html
import json
import re
import struct
import time
from pathlib import Path

MOST = 40
BED = 220                                                                       # mm; what fits on an ordinary home printer


def _file(ref: str) -> Path:
    from core import holo_engine
    if not re.fullmatch(r"[\w.-]+", ref or ""):
        raise ValueError("Masadaki çizim değil; Mark yalnız FRIDAY'in çizdiği modelde saklanır.")
    return holo_engine.folder() / "marks" / f"{ref}.json"


def _read(ref: str) -> list[dict]:
    try:
        got = json.loads(_file(ref).read_text(encoding="utf-8"))
        return [m for m in got if isinstance(m, dict) and isinstance(m.get("plan"), dict) and isinstance(m.get("n"), int)]
    except (OSError, ValueError):
        return []


def _write(ref: str, marks: list[dict]) -> None:
    from core import statefile
    path = _file(ref)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not statefile.write(path, marks):
        raise OSError("Mark kaydedilemedi.")


def _now(ref: str) -> dict:
    from core import holo_engine
    now = holo_engine._drawings.get(ref)
    if now is None:
        raise holo_engine.Nothing("Mark yalnız FRIDAY'in çizdiği modelde saklanır. ‘Bunu parça parça çiz’ dersen çizerim.")
    return now


def mark(ref: str, note: str = "", tested: str = "", kg: float = 0) -> dict:
    plan, marks = _now(ref)["plan"], _read(ref)
    same = next((m for m in marks if m["plan"] == plan), None)
    if same is None:
        same = {"n": max((m["n"] for m in marks), default=0) + 1, "plan": plan, "at": int(time.time())}
        marks.append(same)
    for key, new in (("note", note.strip()[:120]), ("tested", tested.strip()[:900]), ("kg", round(float(kg or 0), 4))):
        if new or key not in same:
            same[key] = new
    _write(ref, marks[-MOST:])
    return same


def rows(ref: str) -> list[dict]:
    """For the page: number, what is known of it, and whether it is the one on the table."""
    from core import holo_engine
    if not re.fullmatch(r"[\w.-]+", ref or ""):
        return []
    now = holo_engine._drawings.get(ref, {}).get("plan")
    return [{"n": m["n"], "now": m["plan"] == now, "note": " · ".join(x for x in (m.get("note"), _weight(m.get("kg")), (m.get("tested", "")[:110].rsplit(" ", 1)[0] + "…") if len(m.get("tested", "")) > 110 else m.get("tested", "")) if x)} for m in _read(ref)]


def _weight(kg) -> str:
    return "" if not kg else f"≈ {kg * 1000:.0f} gram" if kg < 1 else f"≈ {kg / 1000:.1f} ton".replace(".", ",") if kg >= 1000 else f"≈ {kg:.1f} kg".replace(".", ",")


def back(ref: str, n: int) -> dict:
    from core import holo_engine
    now, marks = _now(ref), _read(ref)
    one = next((m for m in marks if m["n"] == int(n or 0)), None)
    if one is None:
        there = ", ".join(f"Mark {m['n']}" for m in marks)
        raise holo_engine.Nothing(f"Böyle bir Mark yok. Olanlar: {there}." if there else "Daha hiç Mark saklamadın; ‘bunu Mark olarak sakla’ de.")
    return {**holo_engine._redrawn(ref, one["plan"], [*now["past"], now["plan"]], ""), "did": f"Mark {one['n']} masada.", "changed": [], "keep": True}


def follow(old: str, new: str) -> None:
    """A copy of a ready model got a key of its own: its Marks go along."""
    if old != new and _read(old) and not _read(new):
        _write(new, _read(old))


def forget(ref: str) -> None:
    try:
        _file(ref).unlink(missing_ok=True)
    except ValueError:
        return


# ── what it is made from ─────────────────────────────────────────────────────
def how(look: str, mm) -> str:
    """How such a part is usually made. Only from what it is and how big: a hint, not a decision."""
    a, _b, c = sorted(mm)
    flat = a <= 25 and c > a * 6
    if look in ("steel", "dark_steel", "chrome", "paint_red", "paint_blue", "aluminium", "copper", "brass", "titanium", "gold", "iron"):
        return "Lazer ya da su jetiyle levhadan kesim, gerekiyorsa büküm" if flat and a <= 12 else "Torna, CNC ya da hazır profil ve boru; deneme için önce plastikten yazdır"
    if look in ("wood", "light_wood"):
        return "Levhadan dekupaj ya da CNC router" if flat else "Hazır kereste, torna ya da CNC"
    if look in ("glass", "dark_glass"):
        return "Camcıda kestir; deneme için pleksi"
    if look in ("concrete", "stone", "brick", "tile", "plaster", "earth", "grass", "water"):
        return "Yerinde yapılır; maketi 3D yazıcıdan çıkar"
    if look in ("fabric", "leather"):
        return "STL'yi kalıp ölçüsü için kullan, kumaştan ya da deriden kes"
    if look == "rubber":
        return "Hazır lastik ya da TPU filamentle 3D yazıcı"
    return "3D yazıcı (PETG ya da ABS)" + ("" if c <= BED else f"; {BED} mm tablaya sığmaz, parçalara bölerek yazdır")


def _plain(name: str, other: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w -]", " ", str(name))).strip()[:60].strip() or other


def unpack(data: bytes) -> tuple[dict, list[bytes]]:
    """What web/holo/forge.js packed: the length of the list, the list, the STL files one after the other."""
    size = struct.unpack_from("<I", data)[0] if len(data) > 4 else 0
    try:
        about = json.loads(data[4:4 + size].decode("utf-8"))
        files = [data[4 + size + int(p["at"]):4 + size + int(p["at"]) + int(p["size"])] for p in about["parts"]]
    except (ValueError, KeyError, TypeError):
        raise ValueError("Üretim dosyaları yarım geldi; yeniden dene.") from None
    if not files or any(len(f) != int(p["size"]) or len(f) < 84 or len(f) != 84 + 50 * struct.unpack_from("<I", f, 80)[0] for f, p in zip(files, about["parts"])):
        raise ValueError("Üretim dosyaları yarım geldi; yeniden dene.")
    return about, files


def produce(data: bytes, where: Path | None = None) -> dict:
    """A new folder, never over an older one. → {"path", "parts", "title"}"""
    from core import image_studio
    about, files = unpack(data)
    title = _plain(about.get("title"), "Model")
    home = Path(where or image_studio.out_dir())
    out, n = home / f"{title} üretim", 2
    while out.exists():
        out, n = home / f"{title} üretim {n}", n + 1
    half = out.with_name(out.name + ".part")
    half.mkdir(parents=True, exist_ok=True)
    for old in half.iterdir():                                                  # left by one that was cut off
        old.unlink()
    names = []
    for i, (p, stl) in enumerate(zip(about["parts"], files), 1):
        names.append(f"{i:02d} {_plain(p.get('name'), 'Parça')}.stl")
        (half / names[-1]).write_bytes(stl)
    (half / "Üretim listesi.html").write_text(page(about, names), encoding="utf-8")
    half.rename(out)
    return {"path": str(out), "parts": len(files), "title": title}


def page(about: dict, names: list[str]) -> str:
    e, num = html.escape, lambda v: f"{float(v):g}".replace(".", ",")
    body = "".join(f"<tr><td>☐</td><td><b>{e(str(p.get('name')))}</b><br><small>{e(str(p.get('info') or ''))}</small></td><td>{' × '.join(num(x) for x in p['mm'])} mm</td><td>{e(str(p.get('mat') or 'bilinmiyor'))}</td><td>{e(_weight(p.get('kg')))}</td>"
                   f"<td>{e(how(str(p.get('look') or ''), p['mm'])) if p.get('look') else ''}</td><td>{e(f)}</td></tr>" for p, f in zip(about["parts"], names))
    tests = "".join(f"<li>{e(str(t))}</li>" for t in about.get("tests") or [])
    return ("<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\"><title>" + e(str(about.get("title"))) + " üretim listesi</title><style>body{font:15px/1.5 'Segoe UI',sans-serif;max-width:1100px;margin:30px auto;padding:0 20px;color:#111}"
            "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}tr{break-inside:avoid}small{color:#555}</style></head><body>"
            f"<h1>{e(str(about.get('title')))} üretim listesi</h1><p>{len(names)} parça" + (f", toplam {e(_weight(about.get('kg')))}" if about.get("kg") else "") + ". Her parçanın STL dosyası bu klasörde, milimetre ölçülü.</p>"
            + (f"<h2>Masadaki denemeler</h2><ul>{tests}</ul>" if tests else "<p><b>Masada denenmedi.</b></p>")
            + f"<h2>Parçalar</h2><table><tr><th></th><th>Parça</th><th>En × derinlik × yükseklik</th><th>Malzeme</th><th>Ağırlık</th><th>Nasıl yapılır</th><th>Dosya</th></tr>{body}</table>"
            "<p>Aynı parçadan birkaç tane varsa (dört ayak gibi) hepsi tek dosyadadır. Geçme payı verilmedi: birbirine giren parçalarda 0,2-0,4 mm boşluk bırak. Ölçüler ve ağırlıklar çizimden hesaplandı; kesmeden önce kontrol et. "
            "İnsan taşıyan ya da birini yaralayabilecek bir şeyi bir mühendise hesaplat.</p></body></html>")
