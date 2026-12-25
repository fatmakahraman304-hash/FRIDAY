"""Rölöve: 'salon 4,20'ye 3,60, tavan 2,80', 'evin metrajını Excel yap', 'ölçüleri DXF yap', 'bu ölçülerden plan çiz'.

The rooms come from the phone on site or from the laptop (core/survey.py); files are written on the laptop.
"""
from __future__ import annotations

PLUGIN = {
    "name": "survey",
    "description": (
        "Rölöve / mekân ölçüleri (telefon ve laptop aynı listeyi tutar): 'salon 4,20'ye 3,60, tavan 2,80' → add; 'ölçüler', 'toplam kaç metrekare' → list; "
        "'metrajı Excel yap' → excel; 'ölçüleri DXF yap' → dxf; 'bu ölçülerden plan çiz' → brief, sonra dönen metni architect(action=design) isteğine aynen koy; "
        "'salonun ölçüsünü sil' → remove. action: add | list | excel | dxf | brief | remove. Ölçüler metre; söylenmeyen ölçüyü sor, uydurma."
    ),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "add | list | excel | dxf | brief | remove"},
        "room": {"type": "STRING", "description": "Mekân: salon, yatak odası 1"},
        "project": {"type": "STRING", "description": "Hangi yapı ya da proje"},
        "width": {"type": "NUMBER", "description": "En, m"},
        "length": {"type": "NUMBER", "description": "Boy, m"},
        "height": {"type": "NUMBER", "description": "Tavan yüksekliği, m"},
        "openings": {"type": "NUMBER", "description": "Kapı ve pencerelerin toplam alanı, m² (biliniyorsa)"},
        "note": {"type": "STRING", "description": "Kısa not"},
    }, "required": ["action"]},
}


def _folder():
    from actions.file_controller import _get_documents
    return _get_documents() / "FRIDAY" / "Rolove"


def _fold(text: str) -> str:
    return str(text or "").translate(str.maketrans("Iİ", "ıi")).casefold().strip()


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import survey as sv
        from memory import memory_manager as mm
        p = parameters or {}
        action, room, project = str(p.get("action") or "list").strip().lower(), sv.clean(p.get("room"), 40), sv.clean(p.get("project"), 50)
        rows = sv.rooms(mm.load_memory())
        if action == "add":
            if not room:
                return "Hangi mekânın ölçüsü?"
            same = [r for r in rows if _fold(r["room"]) == _fold(room) and (not project or _fold(r["project"]) == _fold(project))]
            old = same[0] if len(same) == 1 else {}
            sizes = [sv.length(p.get(k, old.get(k)), lo, 60 if k != "height" else 20) for k, lo in (("width", .2), ("length", .2), ("height", 1))]
            missing = [n for n, v in zip(("en", "boy", "tavan yüksekliği"), sizes, strict=True) if v is None]
            if missing:
                return f"{room} için {', '.join(missing)} kaç metre?"
            gap = sv.number(p.get("openings", old.get("openings", 0)) or 0, 0, 500)
            if gap is None:
                return "Kapı ve pencere alanı anlaşılmadı; metrekare olarak söyle."
            head = old.get("project") or project or (rows[-1]["project"] if len({r["project"] for r in rows}) == 1 else "")
            mm.remember(sv.key_for(head, old.get("room") or room), sv.value_for(*sizes, gap, p.get("note") or old.get("note", "")), "notes")
            return f"{room} yazıldı: {sv.tr(sizes[0])} × {sv.tr(sizes[1])} m, h {sv.tr(sizes[2])}; {sv.tr(sizes[0] * sizes[1])} m²."
        if action not in ("list", "excel", "dxf", "brief", "remove"):
            return "add, list, excel, dxf, brief ya da remove."
        if project:
            from core.turkish import pick
            rows = pick(project, rows, lambda r: r["project"])
        if not rows:
            return "Kayıtlı ölçü yok. Mekânı, enini, boyunu ve tavan yüksekliğini söyle; yazayım."
        if action == "remove":
            hits = [r for r in rows if room and _fold(r["room"]) == _fold(room)]
            if len(hits) != 1:
                return "Hangisi? " + ", ".join(f"{r['project']} / {r['room']}" for r in hits or rows) + "."
            mm.forget(sv.key_for(hits[0]["project"], hits[0]["room"]), "notes")
            return f"{hits[0]['room']} ölçüsü silindi."
        if action != "list" and len({r["project"] for r in rows}) > 1:
            return "Hangi proje? " + ", ".join(sorted({r["project"] for r in rows})) + "."
        text = sv.as_text(rows)
        if player and hasattr(player, "show_content"):
            player.show_content("RÖLÖVE", text)
        if action == "brief":
            return sv.brief(rows)
        if action == "list":
            return text
        path = (sv.write_xlsx if action == "excel" else sv.write_dxf)(rows, _folder())
        return f"{'Metraj Excel' if action == 'excel' else 'Rölöve DXF'} dosyası hazır: {len(rows)} mekân. Dosya: {path}"
    except Exception as exc:
        return f"Ölçü listesine ulaşamadım: {exc}"
