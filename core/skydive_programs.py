"""Skydive at the drawing table: which design program is meant, whether it is there, and how a fluent user works in it.

    named      "autocad", "d5 render", "3ds max" as they are spoken -> the name the program is opened by
    missing    the program he asked for is not on this computer: said at once, with what is there instead
    how        what the model must know when such a program is in front or spoken of: its commands, its keys, the quickest way
    script     command lines ("LINE", "0,0", "500,0", "") for programs that are drawn in by typing; nothing that starts other programs

Used by core/skydive.py. No Qt; the look into the computer can be handed in.
"""
from __future__ import annotations

import re

from core.swallowed import note as _swallowed

# what he may call it (as core/skydive.plain() leaves it) -> the name it is opened by
NAMES = {
    "autocad": "AutoCAD", "auto cad": "AutoCAD", "otocad": "AutoCAD", "oto kad": "AutoCAD", "otokad": "AutoCAD", "civil 3d": "Civil 3D", "revit": "Revit", "sketchup": "SketchUp", "sketch up": "SketchUp",
    "skecap": "SketchUp", "archicad": "Archicad", "arsi kad": "Archicad", "arsikad": "Archicad", "lumion": "Lumion", "d5": "D5 Render", "d5 render": "D5 Render", "blender": "Blender", "rhino": "Rhino",
    "rhinoceros": "Rhino", "3ds max": "3ds Max", "3d max": "3ds Max", "3d studio max": "3ds Max", "twinmotion": "Twinmotion", "photoshop": "Photoshop", "fotosop": "Photoshop", "illustrator": "Illustrator",
    "indesign": "InDesign", "premiere": "Premiere Pro", "after effects": "After Effects", "navisworks": "Navisworks", "freecad": "FreeCAD", "librecad": "LibreCAD", "qgis": "QGIS", "zwcad": "ZWCAD",
    "unreal engine": "Epic Games Launcher", "maya": "Maya", "cinema 4d": "Cinema 4D",
}
_KNOWN = {"AutoCAD": "autocad", "Revit": "revit", "SketchUp": "sketchup", "Archicad": "archicad", "Lumion": "lumion", "D5 Render": "d5", "Photoshop": "photoshop", "Blender": "blender"}      # core/arch_env.py

# program file in front (start of its name) or word in his sentence -> how
_TYPED = ("acad", "librecad", "zwcad", "rhino", "gcad", "brics")
_HOW = (
    (r"acad|zwcad|gcad|brics|librecad", r"\b(?:auto ?cad|oto ?[ck]ad|librecad|zwcad|dwg)\w*",
     "ÇİZİM KOMUTLA YAPILIR, fareyle tıklama: {\"action\":\"commands\",\"lines\":[\"LINE\",\"0,0\",\"500,0\",\"500,300\",\"C\"]}. Her satır yazılıp Enter'a basılır; boş satır komutu bitirir. Koordinatlar mutlaktır, "
     "ondalık noktayla, x ile y virgülle; bağıl için @dx,dy. AutoCAD: L çizgi, PL çoklu çizgi, REC, C daire, A yay, O öteleme, TR buda, EX uzat, F yuvarla, M taşı, CO kopyala, RO döndür, MI aynala, SC ölçekle, "
     "H tarama, DLI/DAL ölçü, T yazı, B blok, I yerleştir, LA katman (-LAYER komut satırında), Z E hepsini göster, U geri al. Türkçe AutoCAD'de İngilizce komutun başına _ koy (_LINE). Önce -LAYER ile katmanları aç "
     "(DUVAR, KAPI, PENCERE, OLCU), sonra dıştan içe çiz, sonunda ZOOM E. Bir projenin bütün planı, 3B modeli ya da AutoLISP isteyen iş için autocad_live aracı daha hızlı ve kesindir; kullanıcı izlerken de çalışır."),
    (r"rhino", r"\brhino\w*",
     "Komut satırına yazılır: {\"action\":\"commands\",\"lines\":[\"Box\",\"0,0,0\",\"10,6,0\",\"3\"]}. Line, Polyline, Rectangle, ExtrudeCrv, Loft, BooleanDifference, Move, Copy, Rotate, Mirror, _Zoom _All _Extents, dört görünüş için _4View."),
    (r"revit", r"\brevit\w*",
     "Revit iki harfli kısayolla (Enter'sız, tıklama yok, press yerine type ile \"WA\"): WA duvar, DR kapı, WN pencere, CM bileşen, RM mahal, RT etiket, GR aks, LL kot, DI ölçü, AL hizala, MV taşı, CO kopyala, RO döndür, "
     "MM/DM aynala, OF ötele, TR köşe birleştir, SL böl, VG görünürlük, WT pencereleri döşe, ZF sığdır. Duvarı çizerken yönü fareyle göster, boyu yazıp Enter. Bitince Esc iki kez. Bütün bina için ifc_model aracı modeli yazar, Revit açar."),
    (r"sketchup", r"\bsketch ?up\w*",
     "Tek harf araçlar: L çizgi, R dikdörtgen, C daire, A yay, P it/çek, M taşı (ctrl kopya), Q döndür, S ölçekle, F ötele, T metre, B boya, E sil, Space seç, O yörünge, H kaydır, Z yakınlaş, shift+Z hepsi. "
     "Ölçü, çizimin hemen ardından tıklamadan yazılır ve Enter: dikdörtgen 5,3 (Türkçe Windows'ta 5;3), it/çek 3. Önce taban, sonra P ile yükselt, sonra kapı ve pencere boşlukları."),
    (r"archicad", r"\b(?:archicad|arsi ?[ck]ad)\w*",
     "F2 plan, F3 3B görünüş, ctrl+T seçili aracın ayarları, ctrl+D sürükle, ctrl+E döndür, ctrl+M aynala, ctrl+U çoğalt; araçlar soldaki kutuda (duvar, kapı, pencere, döşeme, çatı). "
     "Ölçü için çizerken R sonra uzunluk, A sonra açı, Enter. Bütün bina için ifc_model aracının dosyasını aç."),
    (r"lumion", r"\blumion\w*",
     "Gezinme hold_key ile: W A S D ileri, sol, geri, sağ, Q yukarı, E aşağı, shift hızlı; bakış sağ tuş basılı sürükleme (drag, button right). Solda malzeme, nesne, hava ve manzara; sağ altta fotoğraf ve film kipi. "
     "ctrl+1..9 kamerayı saklar, shift+1..9 geri çağırır (fotoğraf kipinde). Modeli İçe aktar ile al (OBJ, FBX, SKP)."),
    (r"d5", r"\bd5\w*",
     "W A S D Q E ile gez, sağ tuşla bak, sol üstte İçe aktar, sağda malzeme ve ortam, üstte görüntü ve video. Render'dan önce kamerayı sahne olarak sakla, bitişi wait_until ile bekle."),
    (r"twinmotion|3dsmax|maya", r"\b(?:twinmotion|3ds? max|maya)\w*",
     "3ds Max: W taşı, E döndür, R ölçekle, M malzeme, F3 tel kafes, alt+W tek görünüş, Z odakla, F9 render. Twinmotion: W A S D Q E gez, ortam ve medya alt çubukta."),
    (r"photoshop", r"\b(?:photoshop|fotosop)\w*",
     "V taşı, M seçim, L kement, W hızlı seçim, C kırp, B fırça, S klon, E silgi, G dolgu, T yazı, ctrl+J katman çoğalt, ctrl+T dönüştür, ctrl+shift+I seçimi ters çevir, shift+F5 içerik duyarlı doldur, [ ] fırça boyu, D ve X renkler. "
     "Bir şeyi silmek, eklemek, ayar yapmak için photoshop aracı daha hızlıdır."),
    (r"blender", r"\bblender\w*",
     "Kullanıcının açık Blender'ında blender_studio aracı (action edit ya da script, request: isteği eksiksiz) sahneyi gözünün önünde değiştirir; ev, bina, malzeme, ışık, render için onu kullan. Elle: shift+A ekle, G R S taşı döndür ölçekle "
     "(X Y Z ekseni, sonra sayı, Enter), Tab düzenleme, E uzat, I içe al, ctrl+R döngü kes, ctrl+B pah, numpad 0 1 3 7 görünüşler, Z gölgelendirme, F12 render. Fare görünüm alanının üstünde olmalı."),
)
_FORBIDDEN = re.compile(r"^[\W_]*(?:shell|sh|start|script|scr|netload|appload|arx|vbaload|vbarun|vbastmt|vbaide|load|runscript|_?-?runpythonscript|editpythonscript|loadscript|del|erasefile|quit|exit|cikis|recover|etransmit|publish|"
                        r"securityoptions|trustedpaths|secureload|sysvar|options|config)\b|\((?:command|vl-|startapp|load|arxload|autoload|open|dos_)|\bstartapp\b|\bshell\b", re.I)


def named(said: str) -> str:
    """The program's own name, or ''. `said`: "autocad i", "oto kadi", "3ds max"."""
    words = str(said or "").strip()
    for end in ("", " i", " u", " yi", " yu", " ini", "i", "u", "yi", "yu"):
        if words.endswith(end) and words[:len(words) - len(end)].strip() in NAMES:
            return NAMES[words[:len(words) - len(end)].strip()]
    return ""


def _installed() -> dict:
    """{key: is it here} for the programs core/arch_env.py knows."""
    from core import arch_env
    if not arch_env._windows():
        return {}
    listed = arch_env.registry_programs()
    return {k: bool(any(re.search(s["reg"], r["name"], re.I) for r in listed) or arch_env.find_exe(s)) for k, s in arch_env.PROGRAMS.items()}


def missing(name: str, installed=_installed) -> str:
    """'' when it may be opened; else what to tell him. In doubt it is tried."""
    key = _KNOWN.get(NAMES.get(str(name or "").strip().lower(), str(name or "").strip()))
    if key is None:
        return ""
    try:
        here = installed()
    except Exception as exc:                              # noqa: BLE001 - not knowing is no reason to refuse
        _swallowed(exc)
        return ""
    if here.get(key, True):
        return ""
    from core.arch_env import PROGRAMS
    others = [PROGRAMS[k]["title"] for k, yes in here.items() if yes]
    return f"{PROGRAMS[key]['title']} bu bilgisayarda kurulu değil, o yüzden açamadım." + (f" Kurulu olan: {', '.join(others)}. İstersen orada yapayım." if others else " Kurunca “aç” demen yeter.")


def how(app: str, said: str) -> str:
    """What to know about the program in front, and about one he speaks of."""
    app = str(app or "").lower()
    out = [text for front, word, text in _HOW if re.match(front, app) or re.search(word, said)]
    return "MİMARİ PROGRAM: " + "\n".join(out[:2]) if out else ""


def takes_commands(app: str) -> bool:
    return str(app or "").lower().startswith(_TYPED)


def script(lines) -> list[str]:
    """The lines as they are typed; ValueError for one that reaches outside the drawing."""
    if not isinstance(lines, list) or not lines:
        raise ValueError("komut satırı yok")
    out = []
    for line in lines[:400]:
        t = str("" if line is None else line).replace("\r", "").replace("\n", " ").strip()
        if _FORBIDDEN.search(t):
            raise ValueError(f"“{t[:30]}” çizimin dışına çıkan bir komut; yazmam")
        if len(t) > 400:
            raise ValueError("satır çok uzun")
        out.append(t)
    return out
