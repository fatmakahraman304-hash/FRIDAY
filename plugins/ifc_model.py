"""Gelen IFC modeli: 'bu IFC'de ne var', 'mahal listesini Excel yap', 'yeni gelen modelde ne değişmiş'."""
from __future__ import annotations

from core.swallowed import note as _swallowed

PLUGIN = {
    "name": "ifc_model",
    "description": (
        "Başkasından gelen IFC modelini (Revit, ArchiCAD, Allplan …) okur, dosyayı değiştirmez. 'bu IFC'de ne var', 'kaç kapı var', 'mahal alanları', 'modelde eksik var mı' → report; "
        "'mahal / kapı / pencere listesini Excel yap' → excel; 'yeni gelen modelde ne değişmiş', 'iki IFC'yi karşılaştır' → compare (file = yeni, other = eski). "
        "Dosya adı söylenmediyse boş bırak: en yeni IFC'ler alınır. Sayılar dosyada yazandır; yazmayanı uydurma. FRIDAY'ın kendi projesini çizmek için architect."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "report | excel | compare"},
        "file": {"type": "STRING", "description": "IFC dosyasının adı ya da yolu (boş: en yenisi)"},
        "other": {"type": "STRING", "description": "compare: eski dosya (boş: aynı klasördeki bir önceki)"},
    }, "required": ["action"]},
}


def _all(limit: int = 4000) -> list:
    """IFC files in the user's folders, newest first."""
    import os

    from plugins.file_to_device import SKIP_DIRS, roots
    found = {}
    for root in roots():
        for here, dirs, files in os.walk(root):
            deep = len(os.path.relpath(here, root).split(os.sep))
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")] if deep < 6 else []
            for f in files:
                if f.lower().endswith(".ifc"):
                    p = root / os.path.relpath(os.path.join(here, f), root)
                    try:
                        found[p.resolve()] = p.stat().st_mtime
                    except OSError as exc:                         # gone or not readable: not a file to offer
                        _swallowed(exc)
            if len(found) >= limit:
                break
    return sorted(found, key=found.get, reverse=True)


def _find(name: str, among: list):
    from pathlib import Path
    direct = Path(name).expanduser()
    if direct.is_file():
        return direct
    want = name.casefold().removesuffix(".ifc")
    words = want.replace("_", " ").replace("-", " ").split()
    return next((p for p in among if p.stem.casefold() == want), None) or \
        next((p for p in among if words and all(w in p.name.casefold() for w in words)), None)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import ifc_read, outcome
        p = parameters or {}
        action = str(p.get("action") or "report").strip().lower()
        if action not in ("report", "excel", "compare"):
            return "report, excel ya da compare."
        name, other = str(p.get("file") or "").strip()[:240], str(p.get("other") or "").strip()[:240]
        files = _all()
        path = _find(name, files) if name else (files[0] if files else None)
        if path is None:
            return f"'{name}' adında IFC dosyası bulamadım." if name else "Masaüstü, İndirilenler ve Belgeler'de IFC dosyası yok."

        def show(title, text):
            if player is not None and hasattr(player, "show_content"):
                player.show_content(title, text)
        if action == "compare":
            rest = [f for f in files if f != path.resolve()]
            old = _find(other, rest) if other else next((f for f in rest if f.parent == path.resolve().parent), None)
            if old is None:
                return "Karşılaştıracak eski IFC dosyasını bulamadım; adını söyle."
            if not other and not name and old.stat().st_mtime > path.stat().st_mtime:
                path, old = old, path
            lines, how = ifc_read.compare(ifc_read.read(old), ifc_read.read(path))
            head = f"{old.name} → {path.name}: {len(lines)} fark, {how}. Duvar ve döşemenin biçim değişikliğine bakılmaz."
            show("IFC — ne değişti", head + "\n\n" + ("\n".join(f"- {x}" for x in lines) or "Fark yok."))
            return outcome.untrusted("ifc", head + "\n" + "\n".join(lines[:40]) + (f"\n… {len(lines) - 40} fark daha ekranda" if len(lines) > 40 else ""))
        model = ifc_read.read(path)
        if action == "excel":
            from actions.file_controller import _get_documents
            out = ifc_read.write_xlsx(model, _get_documents() / "FRIDAY" / "IFC")
            n = {w: sum(i["kind"] == w for i in model["items"]) for w in ("kapı", "pencere")}
            return f"Listeler yazıldı: {len(model['rooms'])} mahal, {n['kapı']} kapı, {n['pencere']} pencere. Dosya: {out}"
        show(f"IFC — {path.name}", ifc_read.report(model, long=True))
        return outcome.untrusted("ifc", ifc_read.report(model)[:6000])
    except ifc_read.IfcError as exc:                                    # a file that is no model: his answer, not a fault of the tool
        return f"status=failed {path.name}: {exc}."
    except Exception as exc:
        return f"error: IFC modeli: {exc}"
