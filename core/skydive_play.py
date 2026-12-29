"""What Skydive knows about playing: the words that teach the model the plan (core/reflex.py), the plans that worked before, and the film
that shows it what happened since it last looked.

    HOW        the plan language, as the model reads it
    keep/kept  the best plan of each game, by the window's title; the next round begins with it
    sheet      many moments in one picture: a second of play costs one picture, not ten
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

from core.library import fold

ROOT = Path(__file__).resolve().parent.parent
KEPT = ROOT / "memory" / "skydive_games.json"
MOST = 40                                                 # games remembered

HOW = (
    "HIZLI OYUN: sıra tabanlı oyunda (2048, dama, bulmaca) olağan hamlelerle oyna. Gerçek zamanlı oyunda sana sorarak yetişilmez; bir kez plan yaz, saniyede onlarca bakışla ben oynarım:\n"
    '{"action":"play","region":[x,y,w,h],"seconds":60,"objects":[{"name":"top","x":..,"y":..}],"rules":[...]}. Ölçüler bu görüntünün pikseli; region yalnız oyunun alanı (skor ve düğmeler dışarıda). '
    "Nesneyi x,y ile tam üstünden göster, rengini ve boyunu oradan öğrenirim. Aynından çoksa \"many\":true; iki aynı renkli şeyi ayırmak için \"in\":[x,y,w,h]; rengi belirsiz ama hareketliyse \"moving\":true; "
    "çok renkli bir karakteri resminden tanımam için \"look\":[genişlik,yükseklik] (x,y tam ortası).\n"
    'Kurallar: {"do":"mouse","object","axis":"x|y|both","meet":çizgi} fare onu izler (meet: topun varacağı çizgi, raketin y\'si); {"do":"steer","player","object","axis":"x|y","keys":["left","right"],"meet"} '
    'oyuncuyu tuşla ona götürür, "away":true kaçırır; {"do":"click","object"} çıkana tıklar; {"do":"press|hold","keys":"space" ya da ["w","d"],"when":...}. when: {"object","player","within":0.2} (çarpmaya bu kadar saniye kala; '
    'ekranın gecikmesini hesaba katma, o eklenir), {"object","in":[x,y,w,h]} (o alana girince), {"changed":[x,y,w,h]} (orası görünüş değiştirince).\n'
    'PLATFORM OYUNU (Ateş ve Su, Mario benzeri): her karakter için ayrı bir {"do":"path","player":"ateş","keys":{"left":"a","right":"d","jump":"w"},"path":[{"x","y"},{"x","y","jump":true},{"x","y","wait":when}]}. '
    "Karakterler aynı anda yürür. Noktalar karakterin ORTASININ duracağı yerdir (zeminin yarım boy üstü). Çukur ve havuzdan önce kenara yakın bir kalkış noktası, sonra karşıya \"jump\":true; yukarıdaki basamağa da öyle, "
    "her basamak ayrı nokta. wait: o adıma başlamadan beklenir (ör. öbürü düğmenin üstüne gelene dek: {\"object\":\"su\",\"in\":[düğmenin çevresi]}). Ateş kırmızı havuza, Su mavi havuza girebilir, ikisi de yeşile giremez; "
    "elmasları yolun üstünde al, sonunda herkes kendi kapısında dursun. Yolu karakterlerin ŞU AN durduğu yerden başlat; bölüm kayıyorsa yalnız görünen kısmı çiz, sonra yenisini istersin.\n"
    'ÜÇ BOYUTLU, tek kişilik oyun ya da nişan alıştırması: {"do":"aim","object":"hedef","fire":"left"} görüşü hedefe çevirir ve ateş eder; yürümek için yanına hold kuralı. Başka insanlara karşı oynanan oyunda nişan alma.\n'
    "Oyun başlamadıysa önce başlat; play'i oyun ekranını görünce ver. Tur bitince sonucu görürsün: kaybedildiyse ya da takıldıysa planı düzelt, yeniden başlat; istenen yapıldıysa done.")

# Shooters in a browser window, against other people: the program in front is only "chrome".
AGAINST_PEOPLE = re.compile(r"\b(?:krunker|shell ?shock\w*|venge|ev\.io|1v1\.lol|surviv|warbrokers|war brokers|deadshot|voxiom|kirka|repuls|smash karts)\b", re.I)


# ── the plans that worked ──────────────────────────────────────────────────
def _key(title: str) -> str:
    said = re.sub(r"\b(?:google chrome|chrome|oyna|play|online|free|ucretsiz|oyunu|game|games|bolum|level)\b|\d+", " ", fold(title))
    return " ".join(re.findall(r"[a-z]{2,}", said)[:5])


def _all(path=None) -> dict:
    from core import statefile
    return statefile.read(path or KEPT, {})


def keep(title: str, plan: dict, mapping: dict, seconds: float, whole: bool, path=None) -> bool:
    """The plan stands when it lasted longer than the one before, or walked its way to the end."""
    from core import statefile
    name = _key(title)
    if not name or seconds < 6 and not whole:
        return False
    rows = _all(path)
    old = rows.get(name) or {}
    if (whole, seconds) < (bool(old.get("whole")), float(old.get("seconds") or 0)):
        return False
    rows.pop(name, None)
    rows[name] = {"plan": {k: plan[k] for k in ("region", "objects", "rules", "still", "thumb") if k in plan}, "w": mapping["w"], "h": mapping["h"], "seconds": round(seconds, 1), "whole": whole}
    return bool(statefile.write(path or KEPT, dict(list(rows.items())[-MOST:])))


def _thumb(picture, region):
    """The game's field, 24 x 14 grey dots: enough to know a screen again."""
    import cv2
    x, y, w, h = (int(v) for v in region)
    part = picture[max(0, y):y + h, max(0, x):x + w]
    return cv2.resize(part, (24, 14), interpolation=cv2.INTER_AREA).mean(axis=2).round().astype(int).ravel().tolist() if part.size else []


def with_colours(d: dict, plan, mapping: dict, picture) -> dict:
    """The plan as it can be used again without a look by a model: colours and sizes instead of places."""
    k = mapping.get("k") or 1
    things = []
    for o in d.get("objects") or []:
        t = plan.things.get(str(o.get("name")))
        if t is not None and t.color is not None:
            o = {**o, "color": "#%02x%02x%02x" % tuple(reversed(t.color)), "size": round(max(1.0, t.area) ** 0.5 * k, 1)}
        things.append(o)
    return {**d, "objects": things, "thumb": _thumb(picture, d.get("region") or (0, 0, picture.shape[1], picture.shape[0]))}


def again(title: str, picture, mapping: dict, path=None) -> dict | None:
    """The plan that went well here before, when the screen looks as it did then and everything the plan speaks of is there."""
    import numpy as np

    from core import reflex
    row = _all(path).get(_key(title)) if _key(title) else None
    d = (row or {}).get("plan") or {}
    if not d.get("thumb") or (row["w"], row["h"]) != (mapping["w"], mapping["h"]) or float(row.get("seconds") or 0) < 10 and not row.get("whole"):
        return None
    now = _thumb(picture, d["region"])
    if len(now) != len(d["thumb"]) or float(np.abs(np.array(now) - np.array(d["thumb"])).mean()) > 14:
        return None
    try:
        plan = reflex.Plan.from_model(d, picture, mapping)
    except (ValueError, TypeError, KeyError):
        return None
    x, y, w, h = (int(v) for v in d["region"])
    part = picture[max(0, y):y + h, max(0, x):x + w, ::-1].copy()
    for t in plan.things.values():
        if t.color is not None and t.look is None and not t.many:
            size = t.area * float(mapping.get("k") or 1) ** 2
            if not any(size * 0.3 <= b[4] <= size * 3.2 for b in reflex.blobs(part, t.color, t.tol + 12, 3)):
                return None
    return {"action": "play", "seconds": 120, **{n: d[n] for n in ("region", "objects", "rules", "still") if n in d}}


def kept(title: str, path=None) -> str:
    """The plan for the model to begin with, or ''."""
    row = _all(path).get(_key(title)) if _key(title) else None
    if not row:
        return ""
    return (f"BU OYUNDA DAHA ÖNCE EN İYİ GİDEN PLAN ({row['w']}x{row['h']} görüntüde, {row['seconds']:.0f} sn{', yolu bitirdi' if row['whole'] else ''}): {json.dumps({k: v for k, v in row['plan'].items() if k != 'thumb'}, ensure_ascii=False)[:2500]}\n"
            "Aynı ekran ve bölümse yerleri şimdiki görüntüye göre düzeltip kullan; değilse yalnız örnek al.")


# ── film ───────────────────────────────────────────────────────────────────
def sheet(rows: list, wide: int = 1280) -> tuple[bytes, int]:
    """(jpeg, columns) of pictures (blue, green, red) one after another, left to right and down, each with its number."""
    import cv2
    import numpy as np
    n = len(rows)
    cols = 2 if n <= 4 else 3 if n <= 9 else 4
    w = wide // cols
    h = max(1, round(w * rows[0].shape[0] / rows[0].shape[1]))
    out = np.zeros((h * -(-n // cols), w * cols, 3), np.uint8)
    for i, picture in enumerate(rows):
        y, x = i // cols * h, i % cols * w
        out[y:y + h, x:x + w] = cv2.resize(picture, (w, h), interpolation=cv2.INTER_AREA)
        cv2.rectangle(out, (x, y), (x + w - 1, y + h - 1), (255, 255, 255), 1)
        cv2.putText(out, str(i + 1), (x + 6, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(out[:, :, ::-1]).save(buf, "JPEG", quality=66)
    return buf.getvalue(), cols
