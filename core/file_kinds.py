"""Files FRIDAY cannot read inside, but should know: a Revit, SketchUp, ArchiCAD, DWG or Lumion file is named for what it is, with the version of the
program that wrote it, the small picture it carries, and the one thing to ask the sender for.

    about(path)      -> sentences, or "" when the file is of no kind known here
    preview(path)    -> PIL image the program left in the file, or None
"""
from __future__ import annotations

import io
import re
import struct
from pathlib import Path

from core.swallowed import note as _swallowed

_IFC = "IFC olarak dışa aktarılmış hâlini gönderirsen içindekileri okurum, çizimi için DXF ya da PDF yeter"
_DXF = "DXF (ya da PDF) olarak kaydedilmiş hâlini gönderirsen okurum"
_MESH = "OBJ, GLB ya da FBX olarak dışa aktarılırsa Blender da açar"
# ending: (what it is, the program, what to ask for)
KINDS = {
    ".rvt": ("Revit projesi", "Revit", _IFC), ".rfa": ("Revit ailesi", "Revit", _IFC), ".rte": ("Revit şablonu", "Revit", _IFC), ".rft": ("Revit aile şablonu", "Revit", _IFC),
    ".pln": ("ArchiCAD projesi", "ArchiCAD", _IFC), ".pla": ("ArchiCAD arşivi", "ArchiCAD", _IFC), ".tpl": ("ArchiCAD şablonu", "ArchiCAD", _IFC), ".gsm": ("ArchiCAD kütüphane nesnesi", "ArchiCAD", _IFC), ".bimx": ("BIMx sunumu", "BIMx (telefonda da açılır)", _IFC),
    ".skp": ("SketchUp modeli", "SketchUp", _MESH), ".skb": ("SketchUp yedeği", "SketchUp", "uzantısını .skp yapınca açılır"), ".layout": ("LayOut paftası", "SketchUp LayOut", "PDF olarak dışa aktarılırsa okurum"),
    ".3dm": ("Rhino modeli", "Rhino", _MESH), ".gh": ("Grasshopper tanımı", "Rhino + Grasshopper", "ne yaptığını görmek için Rhino gerekir"), ".max": ("3ds Max sahnesi", "3ds Max", _MESH), ".c4d": ("Cinema 4D sahnesi", "Cinema 4D", _MESH), ".ma": ("Maya sahnesi", "Maya", _MESH), ".mb": ("Maya sahnesi", "Maya", _MESH),
    ".blend": ("Blender dosyası", "Blender", "GLB olarak dışa aktarılırsa öteki programlar da açar"), ".dwt": ("AutoCAD şablonu", "AutoCAD", _DXF), ".dws": ("AutoCAD standart dosyası", "AutoCAD", _DXF), ".dwg": ("AutoCAD çizimi", "AutoCAD", "AutoCAD'de ya da ücretsiz ODA File Converter'da DXF olarak kaydedersen okurum"),
    ".dwf": ("AutoCAD pafta yayını", "Autodesk Design Review", "PDF hâlini iste"), ".dwfx": ("AutoCAD pafta yayını", "Autodesk Design Review", "PDF hâlini iste"), ".dgn": ("MicroStation çizimi", "MicroStation", _DXF), ".vwx": ("Vectorworks projesi", "Vectorworks", _IFC),
    ".ncz": ("Netcad çizimi", "Netcad", _DXF), ".nwd": ("Navisworks modeli", "Navisworks Freedom (ücretsiz)", _IFC), ".nwc": ("Navisworks önbelleği", "Navisworks", _IFC), ".nwf": ("Navisworks dosyası", "Navisworks", _IFC),
    ".sldprt": ("SolidWorks parçası", "SolidWorks", "STEP olarak dışa aktarılırsa çoğu program açar"), ".sldasm": ("SolidWorks montajı", "SolidWorks", "STEP olarak dışa aktarılırsa çoğu program açar"), ".f3d": ("Fusion modeli", "Fusion", "STEP olarak dışa aktarılırsa çoğu program açar"),
    ".ipt": ("Inventor parçası", "Inventor", "STEP olarak dışa aktarılırsa çoğu program açar"), ".step": ("STEP katı modeli", "FreeCAD, Fusion ya da Rhino", _MESH), ".stp": ("STEP katı modeli", "FreeCAD, Fusion ya da Rhino", _MESH), ".iges": ("IGES yüzey modeli", "FreeCAD ya da Rhino", _MESH), ".igs": ("IGES yüzey modeli", "FreeCAD ya da Rhino", _MESH),
    ".ls": ("Lumion sahnesi", "Lumion", "render ya da video olarak iste"), ".drs": ("D5 Render sahnesi", "D5 Render", "render ya da video olarak iste"), ".sta": ("STA4CAD / ideCAD dosyası", "ideCAD ya da STA4CAD", _DXF), ".s2k": ("SAP2000 modeli", "SAP2000", "hesap raporunu PDF iste"), ".sdb": ("SAP2000 modeli", "SAP2000", "hesap raporunu PDF iste"), ".edb": ("ETABS modeli", "ETABS", "hesap raporunu PDF iste"),
    ".ai": ("Illustrator çizimi", "Illustrator", "PDF ya da SVG olarak iste"), ".indd": ("InDesign belgesi", "InDesign", "PDF olarak iste"), ".idml": ("InDesign belgesi", "InDesign", "PDF olarak iste"), ".psb": ("büyük Photoshop belgesi", "Photoshop", "PSD ya da PNG olarak iste"), ".cdr": ("CorelDRAW çizimi", "CorelDRAW", "PDF ya da SVG olarak iste"),
    ".eps": ("EPS çizimi", "Illustrator", "PDF ya da SVG olarak iste"), ".afdesign": ("Affinity Designer belgesi", "Affinity", "PDF ya da SVG olarak iste"), ".sketch": ("Sketch belgesi", "Sketch", "PDF ya da PNG olarak iste"), ".fig": ("Figma dosyası", "Figma", "PDF ya da PNG olarak iste"),
    ".mpp": ("Microsoft Project planı", "Project", "Excel ya da PDF olarak iste"), ".vsdx": ("Visio çizimi", "Visio", "PDF olarak iste"), ".vsd": ("Visio çizimi", "Visio", "PDF olarak iste"), ".pub": ("Publisher belgesi", "Publisher", "PDF olarak iste"), ".one": ("OneNote bölümü", "OneNote", "PDF ya da Word olarak dışa aktar"),
    ".accdb": ("Access veri tabanı", "Access", "tabloları Excel olarak iste"), ".mdb": ("Access veri tabanı", "Access", "tabloları Excel olarak iste"), ".pages": ("Pages belgesi (Mac)", "Pages", "Word ya da PDF olarak iste"), ".numbers": ("Numbers tablosu (Mac)", "Numbers", "Excel ya da PDF olarak iste"), ".key": ("Keynote sunusu (Mac)", "Keynote", "PowerPoint ya da PDF olarak iste"),
    ".bak": ("yedek kopya", "onu yazan program", "asıl uzantısıyla kaydedilmiş hâlini iste"), ".tmp": ("geçici dosya", "onu yazan program", "asıl dosyayı iste"), ".crdownload": ("inmesi bitmemiş dosya", "tarayıcı", "yeniden indir"), ".part": ("inmesi bitmemiş dosya", "tarayıcı", "yeniden indir"),
}
_RUNS = {".exe": "Windows programı", ".msi": "Windows kurulum dosyası", ".bat": "komut dosyası", ".cmd": "komut dosyası", ".scr": "ekran koruyucu (çalışan program)", ".apk": "Android uygulaması", ".jar": "Java programı", ".dll": "program parçası", ".iso": "disk kalıbı", ".img": "disk kalıbı"}
_DWG = {"AC1032": "AutoCAD 2018 ve sonrası", "AC1027": "AutoCAD 2013–2017", "AC1024": "AutoCAD 2010–2012", "AC1021": "AutoCAD 2007–2009", "AC1018": "AutoCAD 2004–2006", "AC1015": "AutoCAD 2000–2002", "AC1014": "AutoCAD R14", "AC1012": "AutoCAD R13", "AC1009": "AutoCAD R11/R12"}
_NAMES = {".ls10": ".ls", ".ls11": ".ls", ".ls12": ".ls", ".ls13": ".ls", ".ls8": ".ls", ".ls9": ".ls"}


def _head(path: Path, n: int = 4096) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def _ole(path: Path) -> dict[str, bytes]:
    from core import ole_read
    if path.stat().st_size > 400_000_000 or _head(path, 8) != ole_read.MAGIC:
        return {}
    try:
        return ole_read.streams(path.read_bytes(), whole=True)
    except (ole_read.Old, struct.error, IndexError, MemoryError) as exc:
        _swallowed(exc)
        return {}


def _revit(path: Path) -> list[str]:
    tree, out = _ole(path), []
    info = tree.get("basicfileinfo", b"")
    text = info.decode("utf-16-le", "ignore") + "\n" + info[1:].decode("utf-16-le", "ignore")
    if year := re.search(r"Format: (20\d\d)", text) or re.search(r"Autodesk Revit[^(\n]{0,30}?(20\d\d)", text):
        out.append(f"Revit {year[1]} ile kaydedilmiş; daha eski bir Revit açamaz")
    if re.search(r"Worksharing: (?!Not enabled)\w", text):
        out.append("ortak çalışma (worksharing) açık")
    part = tree.get("partatom", b"") or tree.get("projectinformation", b"")
    if part:
        said = re.sub(rb"<!--.*?-->", b"", part, flags=re.S).decode("utf-8", "replace")
        if name := re.search(r"<(?:\w+:)?title>([^<]{1,120})</", said):
            out.append(f"içindeki adı “{name[1].strip()}”")
        if kinds := [k.strip() for k in re.findall(r"<(?:\w+:)?part\b[^>]*type=\"user\"[^>]*>\s*<title>([^<]{1,80})</title>", said) if k.strip()]:
            out.append(f"{len(kinds)} tip: " + ", ".join(kinds[:8]) + (" …" if len(kinds) > 8 else ""))
    return out


def about(path) -> str:
    path = Path(path)
    end = path.suffix.lower()
    if end in _RUNS:
        return f"{path.name}: {_RUNS[end]}. İçine bakmadım ve çalıştırmadım; nereden geldiğinden emin değilsen açma."
    end = _NAMES.get(end, end)
    if end not in KINDS:
        return ""
    what, program, ask = KINDS[end]
    size = path.stat().st_size
    facts = [f"{size / 1048576:.1f} MB".replace(".", ",") if size >= 1048576 else f"{max(1, round(size / 1024))} KB"]
    head = _head(path)
    if end in (".rvt", ".rfa", ".rte", ".rft"):
        facts += _revit(path)
    elif end in (".dwg", ".dwt", ".dws") and (v := _DWG.get(head[:6].decode("latin-1"))):
        facts.append(f"{v} biçiminde")
    elif end in (".skp", ".skb") and (m := re.search(r"\{(\d+)\.\d+\.\d+\}", head[:600].replace(b"\0", b"").decode("latin-1"))):
        n = int(m[1])
        if n < 90:
            facts.append(f"SketchUp {2000 + n if n >= 13 else n} ile kaydedilmiş")
    elif end == ".blend" and (m := re.match(rb"BLENDER(?:\d\d-01)?[-_vV]+0?(\d{3})", head)):
        facts.append(f"Blender {int(m[1]) // 100}.{int(m[1]) % 100} ile kaydedilmiş")
    elif end == ".3dm" and (m := re.match(rb"3D Geometry File Format\s+(\d+)", head)):
        facts.append(f"Rhino {int(m[1]) // 10 if int(m[1]) >= 50 else int(m[1])} biçiminde")
    if size < 100:
        return f"{path.name}: {what} olmalı ama içi boş; inmesi yarım kalmış olabilir."
    return f"{path.name}: {what} ({', '.join(facts)}). İçini {program} açar, ben okuyamam; {ask}."


def preview(path):
    """The small picture the program kept inside for the folder window."""
    path = Path(path)
    end = path.suffix.lower()
    raw = b""
    try:
        if end in (".rvt", ".rfa", ".rte", ".rft"):
            data = _ole(path).get("revitpreview4.0", b"")
            raw = data[data.find(b"\x89PNG"):] if b"\x89PNG" in data else b""
        elif end in (".dwg", ".dwt", ".dws"):
            raw = _dwg_picture(path)
        elif end in (".skp", ".skb", ".3dm", ".layout", ".max", ".pln"):
            data = _head(path, 3_000_000)
            at = data.find(b"\x89PNG\r\n\x1a\n")
            raw = data[at:] if at >= 0 else b""
        if not raw:
            return None
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        im.load()
        return im if min(im.size) >= 32 else None
    except Exception as exc:                                           # noqa: BLE001 — a picture that is none is no picture
        _swallowed(exc)
        return None


def _dwg_picture(path: Path) -> bytes:
    """After the header a DWG names where its small picture lies: a bitmap without its file header, or since 2013 a PNG."""
    with open(path, "rb") as f:
        head = f.read(32)
        if len(head) < 32 or not head.startswith(b"AC10"):
            return b""
        at = struct.unpack_from("<I", head, 13)[0]
        f.seek(at)
        table = f.read(21 + 9 * 8)
        if len(table) < 21:
            return b""
        for i in range(min(table[20], 8)):
            if 30 + 9 * i > len(table):
                break
            kind, start, size = struct.unpack_from("<BII", table, 21 + 9 * i)
            if kind not in (2, 6) or not 40 < size < 20_000_000:
                continue
            f.seek(start)
            raw = f.read(size)
            if kind == 6:
                return raw
            depth, colours = struct.unpack_from("<H", raw, 14)[0], struct.unpack_from("<I", raw, 32)[0]
            table_size = 4 * (colours or (1 << depth if depth <= 8 else 0))
            return b"BM" + struct.pack("<IHHI", 14 + len(raw), 0, 0, 14 + struct.unpack_from("<I", raw, 0)[0] + table_size) + raw
    return b""
