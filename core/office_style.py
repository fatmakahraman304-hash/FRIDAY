"""The office's own drawing standard, measured from the user's permit drawings (a 231 000-object AutoCAD file).

What is here is only HOW things are drawn: layers with their colour and pen, letter heights, dimension styles, sheet and
title-block sizes, the order of the sheets, finishes, build-ups. No plan, name, licence or parcel number of that project
is kept; those are asked from the user (Ayarlar → Eklenti ayarları) and stay empty on the sheet when unknown.

core/arch_office.py draws by it, core/office_sheets.py lays the sheets out and writes DXF / PDF, plugins/architect.py puts
RULES into every design brief and answers "çizim kuralların ne?" with them.
"""
from __future__ import annotations

# ── layers: name → (AutoCAD colour, lineweight in 1/100 mm, −3 = default, ink on white paper) ─────────────────────────
LAYERS = {
    "duvar": (255, 40, (15, 15, 15)), "COLUMN4": (3, 50, (0, 130, 40)), "020": (130, 20, (0, 125, 150)),
    "AXIS2": (1, 20, (205, 25, 25)), "0002": (30, 20, (215, 105, 0)), "KESİT": (6, 40, (190, 0, 170)),
    "0.20": (171, 20, (40, 60, 150)), "kap-penc": (130, 18, (0, 110, 140)), "022": (41, 20, (150, 100, 20)),
    "MERDİVEN": (50, 20, (120, 105, 0)), "02": (42, 20, (130, 95, 0)), "002": (30, 20, (205, 95, 0)),
    "OLÇÜ": (42, -3, (130, 95, 0)), "OLCU": (122, 20, (0, 120, 90)), "HATCH": (8, 13, (150, 150, 150)),
    "TARAMA": (9, 13, (165, 165, 165)), "yazı": (141, 15, (40, 120, 170)), "15": (60, 15, (110, 125, 0)),
    "03": (210, 30, (190, 0, 90)), "030": (230, 30, (170, 0, 90)), "06": (5, 60, (0, 0, 190)), "furniture": (210, 20, (175, 0, 90)),
    "SOZGEÇ": (21, 13, (160, 60, 50)), "LEJANT": (254, 25, (60, 60, 60)), "çerçeve": (65, 25, (95, 105, 40)),
    "YENİ_PARSEL_SINIR": (5, -3, (0, 0, 190)), "TEFRİŞ": (8, 13, (110, 110, 110)), "ELEKTRİK": (1, 20, (200, 30, 30)),
}
# FRIDAY's own layers (furniture, ceiling, electrical and site drawings) → the office's
FROM_FRIDAY = {"DUVAR": "duvar", "PENCERE": "0.20", "KAPI": "0.20", "MERDIVEN": "MERDİVEN", "OLCU": "MERDİVEN", "YAZI": "kap-penc",
               "KESIT": "KESİT", "CATI": "030", "AKS": "AXIS2", "DOSEME": "duvar", "BALKON": "0.20", "ZEMIN": "06", "GORUNUS": "002",
               "CERCEVE": "LEJANT", "MOBILYA": "TEFRİŞ", "TAVAN": "TARAMA", "AYDINLATMA": "002", "ELEKTRIK": "ELEKTRİK",
               "LINYE": "KESİT", "PARSEL": "YENİ_PARSEL_SINIR", "CEKME": "03", "YOL": "TARAMA"}

# ── letter heights and symbols in metres of the building at 1/100 (0.45 = 4.5 mm on paper) ────────────────────────────
TITLE, UNDER_TITLE, ROOM, AREA, LEVEL, NOTE, TAG, STEP, AXIS_LETTER, CUT_LETTER = 0.45, 0.30, 0.20, 0.131, 0.131, 0.125, 0.10, 0.15, 0.40, 0.40
AXIS_R, TAG_R, LEVEL_R = 0.30, 0.12, 0.115
CHAIN_GAP, INNER_GAP = 0.35, 0.25                    # outer chains 35 cm apart, the paired inner ones 25
DIMS = {                                            # name: letters, mark size, extension past the line, extension offset, the mark
    "ICOLCU": (0.125, 0.05, 0.08, 0.03, "dot"),
    "DIS ÖLCU": (0.14, 0.05, 0.10, 0.10, "tick"),
    "VAZIYET ÖLCU": (0.42, 0.14, 0.30, 0.25, "tick"),        # the site plan is 1/200: letters that are read on paper
}
FIRST_CHAIN = 1.05
COLUMN = (0.25, 0.50)
PARAPET_T, GROUND = 0.25, -0.05
RAIL = 0.90

# ── the sheet, in cm at 1/100 ─────────────────────────────────────────────────────────────────────────────────────────
SHEET_H, SHEET_TALL, EDGE, TITLE_W = 2920, 3851, 50, 1500

FINISH = {"wet": ("Seramik", ("2 el sıva +", "Pl. Boya", "h:230 Fayans"), ("3 el sıva +", "Pl. Boya")),
          "dry": ("K.Mozaik", ("3 el sıva +", "Pl. Boya"), ("3 el sıva +", "Pl. Boya"))}
BUILD_GROUND = ("Karamozaik + harç", "Grobeton 10 cm", "Blokaj 15 cm", "S. toprak")
BUILD_CELLAR = ("Seramik / epoksi + şap 8 cm", "B/A radye 40 cm", "Koruma betonu 5 cm", "Bohçalama su yalıtımı", "Grobeton 10 cm", "Blokaj 15 cm")
BUILD_FLOOR = ("Karamozaik + harç", "B/A Plak {ts} cm", "Sıva (3 el)", "Plastik boya (3 el)")
BUILD_ROOF = ("İzolasyon", "B/A Plak {ts} cm", "Sıva + Pl. boya")

# ── said to the model that composes a plan: how the office builds ─────────────────────────────────────────────────────
DESIGN = (
    "The office's standing construction standard — use it wherever the request does not say otherwise; the request's own words always win:",
    'outer and party walls 25 cm ("wall": 0.25), inner walls 10 cm ("inner_wall": 0.10), reinforced-concrete slab 15 cm ("slab": 0.15)',
    "floor to floor 2.94 m (17 risers of 17.29 cm, treads 30 cm) unless a height is given",
    'flat terrace roof with a parapet ("roof": {"type": "flat"}) unless another roof is asked for',
    "WC windows 60/60, other windows wide sliding glass; every bathroom and WC on an outside wall when the plan allows it",
    "room dimensions in whole 5 cm steps, columns fall where the walls meet, so keep the walls of the floors above each other",
)

# ── said to the user ──────────────────────────────────────────────────────────────────────────────────────────────────
RULES = {
    "Genel": ("Çizim birimi cm, 1 birim = 1 cm; ölçüler cm, kotlar metre (+2.94), ondalık ayırıcı nokta.",
              "Paftalar model alanında yan yana; her birinin çerçevesi ve sağında 15 cm genişliğinde anteti var.",
              "Vaziyet 1/200; plan, kesit, görünüş 1/100. Yazı Arial, kapı-pencere etiketi Times."),
    "Pafta sırası": ("MO1 vaziyet ve tablolar; sonra M:2'den başlayarak zemin kat, üst katlar, çatı planı, A-A + B-B kesitleri, "
                     "ön + arka görünüş, sağ + sol yan görünüş; havuz varsa -1.20 planı ve +0.20 planı + C-C, D-D kesitleri.",
                     "Tefriş, tavan ve elektrik planları aynı antetle sona eklenir."),
    "Plan": ("Akslar uzun yönde rakam, kısa yönde harf; balon iki uçta. Dış duvar 25, iç duvar 10, içi boş; yalnız kolon (25x50) eğik taralı.",
             "Dışta dört kenarda sıra sıra ölçü: boşluklar, duvarlar, akslar, toplam (aralık 35 cm). İçte mekânı kesintisiz geçen, duvarı da yazan çift zincir (aralık 25 cm).",
             "Kapı ve pencere daire içinde kodla ve genişlik/yükseklikle: GK giriş, K iç kapı, P doğrama.",
             "Mahal adı büyük harf, altında a:25.76m2 ve iki çeyreği dolu daireyle kot. Islak hacim, teras ve balkonda karolaj.",
             "Tefriş az: vitrifiye, tezgâh, evye, ocak, X işaretli gömme dolap; koltuk ve yatak kat planına girmez.",
             "Merdiven basamakları numaralı, yanında M1 (17X17.29/30); üstte kalan kol kesikli. Kesit izi macenta, ucunda boş üçgen ve harf.",
             "Başlık altta: ZEMİN KAT PLANI ÖLÇEK : 1/100, altında İNŞAAT ALAN ve İMAR ALAN."),
    "Çatı": ("Parapet çift çizgi, meyil 1% oku, süzgeç, her düzlem ve parapet için kot.",),
    "Kesit": ("Akslar üstte. Kesilen betonarme eğik taralı; döşeme, kiriş, parapet ölçülü, içte çift düşey zincir, iki yanda üçgen kot.",
              "Katman açılımı alt alta yazılır; basamak numaralı, korkuluk 90 cm; zemin altında blokaj ve sıkıştırılmış toprak."),
    "Görünüş": ("Akslar üstte, arka görünüşte ters sırada. Yatay ölçü zinciri yok; bütün yükseklikler üçgen kotla.",
                "Döşeme hizası kesikli; doğrama kasalı, kanat açılımı kesikli üçgen, sürme oklu; malzeme cephenin üstünde yazılı."),
    "Teslim öncesi": ("Zincir toplamı = dış ölçü, rıht adedi x rıht = kat yüksekliği, kat alanları toplamı = tablo, pafta numarası kesintisiz; kendim kontrol ederim.",),
}


def rules_text() -> str:
    return "Ofisin çizim standardı (kendi projenden öğrendim):\n" + "\n".join(
        f"{head}:\n" + "\n".join(f"- {line}" for line in lines) for head, lines in RULES.items())


def design_rules() -> str:
    return DESIGN[0] + "\n- " + "\n- ".join(DESIGN[1:])


def level(z: float) -> str:
    """+2.94, +5.565, +0.00, -0.05: a third decimal only when there is one."""
    z = 0.0 if abs(z) < 5e-4 else round(z, 3)
    s = f"{z:+.3f}"
    return s[:-1] if s.endswith("0") else s


def cm(metres: float) -> str:
    """The number on a dimension line: whole centimetres, a half only when there is one (252.5)."""
    v = round(metres * 100, 1)
    return f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"


def area(m2: float) -> str:
    return f"a:{m2:.2f}m2"


def firm() -> dict:
    """The names for the title block, as the user entered them; empty ones stay empty on the sheet."""
    try:
        from memory import config_manager as config
        saved = config.get_plugin_config("architect") or {}
    except Exception:
        saved = {}
    return {k: str(saved.get(k) or "").strip() for k in ("office_architect", "office_architect_no", "office_engineer", "office_engineer_no", "office_drawn_by")}
