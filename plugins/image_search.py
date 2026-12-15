"""Photos of anything from the web, shown in FRIDAY's window: "kartal fotoğrafları göster",
"Kapadokya nasıl bir yer". Open-licence sources (Openverse, Wikimedia Commons), no key.
Same sources as the phone's image_search (web/smart.js)."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import io
import json
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

PLUGIN = {
    "name": "image_search",
    "description": (
        "İnternette gerçek fotoğraf ara ve ekranda göster: 'kartal fotoğrafları göster', 'Kapadokya nasıl bir yer, göster', "
        "'Tesla Cybertruck resmi'. Açık lisanslı kaynaklar. Hayali/çizim resim istenirse generate_image kullan."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query": {"type": "STRING", "description": "aranacak şey (İngilizce daha çok sonuç verir)"},
            "count": {"type": "NUMBER", "description": "kaç fotoğraf (en çok 12)"},
        },
        "required": ["query"],
    },
}
UA = {"User-Agent": "FRIDAY-image-search/1.0"}


def _get(url: str, timeout: float = 15.0) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(8 * 1024 * 1024)


def find(query: str, n: int = 9) -> list[dict]:
    """[{thumb, full, title, page}] from Openverse, topped up from Wikimedia Commons."""
    out: list[dict] = []
    q = urllib.parse.quote(query)
    try:
        js = json.loads(_get(f"https://api.openverse.org/v1/images/?q={q}&page_size={n}&mature=false"))
        for x in js.get("results") or []:
            out.append({"thumb": x.get("thumbnail") or x.get("url"), "full": x.get("url"),
                        "title": x.get("title") or query, "page": x.get("foreign_landing_url") or x.get("url")})
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    if len(out) < 4:
        try:
            u = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
                 f"&gsrlimit={n}&gsrsearch={urllib.parse.quote('filetype:bitmap ' + query)}"
                 "&prop=imageinfo&iiprop=url&iiurlwidth=640")
            pages = (json.loads(_get(u)).get("query") or {}).get("pages") or {}
            for p in pages.values():
                ii = (p.get("imageinfo") or [{}])[0]
                if ii.get("thumburl") or ii.get("url"):
                    out.append({"thumb": ii.get("thumburl") or ii.get("url"), "full": ii.get("url"),
                                "title": str(p.get("title", "")).replace("File:", "").rsplit(".", 1)[0],
                                "page": ii.get("descriptionurl") or ii.get("url")})
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return [x for x in out if x.get("thumb")][:n]


def contact_sheet(items: list[dict], cols: int = 3, cell=(400, 300)) -> bytes:
    """One picture with the photos in a grid (the window shows one image at a time)."""
    from PIL import Image
    tiles = []
    for x in items:
        try:
            im = Image.open(io.BytesIO(_get(x["thumb"]))).convert("RGB")
            im.thumbnail(cell)
            tiles.append(im)
        except Exception:
            continue
    if not tiles:
        return b""
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell[0] + (cols + 1) * 8, rows * cell[1] + (rows + 1) * 8), (6, 14, 22))
    for i, t in enumerate(tiles):
        cx, cy = 8 + (i % cols) * (cell[0] + 8), 8 + (i // cols) * (cell[1] + 8)
        sheet.paste(t, (cx + (cell[0] - t.width) // 2, cy + (cell[1] - t.height) // 2))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _show(query: str, n: int, player) -> None:
    try:
        items = find(query, n)
        if not items:
            if player is not None:
                player.write_log(f"SYS: '{query}' için fotoğraf bulunamadı.")
            return
        data = contact_sheet(items)
        if not data:
            return
        path = Path(tempfile.gettempdir()) / f"friday-photos-{abs(hash(query)) % 10**8}.jpg"
        path.write_bytes(data)
        if player is not None:
            player.show_image(str(path), f"Fotoğraflar: {query}")
            player.write_log("SYS: Kaynaklar: " + " · ".join(x["page"] for x in items[:6]))
    except Exception as exc:
        if player is not None:
            player.write_log(f"SYS: Fotoğraf araması olmadı: {exc}")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        query = str((parameters or {}).get("query") or "").strip()
        if not query:
            return "Neyin fotoğrafı?"
        n = max(4, min(12, int(float((parameters or {}).get("count") or 9))))
        threading.Thread(target=_show, args=(query, n, player), daemon=True, name="image-search").start()
        return f"'{query}' fotoğraflarını arıyorum; birkaç saniyede ekranda."
    except Exception as exc:
        return f"Fotoğraf araması başlatılamadı: {exc}"
