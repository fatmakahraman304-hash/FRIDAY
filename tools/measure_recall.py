"""How often does FRIDAY's recall find the right fact? Turkish questions against facts stored the way they really are
(English keys and values, core prompt rule). No model, no network, a throw-away memory.

    python tools/measure_recall.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FACTS = {
    "identity": {"name": "Deniz", "birthday": "14 March", "city": "Izmir", "job": "architect", "nationality": "Turkish",
                 "university": "Example Technical University"},
    "relationships": {"sister_name": "Elif, older sister", "brother": "Can, studies law", "mother": "Ayla, retired teacher",
                      "best_friend": "Mert", "professor": "Dr. Kaya, studio critic", "neighbour": "Selim", "cat": "Boncuk, grey"},
    "preferences": {"favorite_food": "manti", "favorite_color": "dark green", "coffee": "no sugar", "music": "jazz while drawing",
                    "drink_evening": "herbal tea", "favorite_film": "Playtime", "sport": "swimming twice a week"},
    "projects": {"villa_gokce": "two floors, courtyard, north light", "thesis": "earth buildings in Anatolia",
                 "museum_competition": "jury in May"},
    "wishes": {"travel_japan": "wants to see Kyoto temples", "buy_camera": "a used film camera"},
    "notes": {"wake_up": "gets up at 6:30", "car": "blue hatchback", "allowance_day": "first Monday", "phone": "Android",
              "gym_day": "Tuesday", "home_address": "third floor, sea side", "computer": "laptop with 16 GB memory"},
}
# question → the key that answers it
ASKED = [
    ("kız kardeşimin adı ne", "sister_name"), ("abim ne okuyor", "brother"), ("annem ne iş yapıyordu", "mother"),
    ("doğum günüm ne zaman", "birthday"), ("hangi şehirde yaşıyorum", "city"), ("mesleğim ne", "job"),
    ("en sevdiğim yemek", "favorite_food"), ("en sevdiğim renk", "favorite_color"), ("kahvemi nasıl içerim", "coffee"),
    ("hangi müziği dinlerim", "music"), ("en sevdiğim film", "favorite_film"), ("hangi sporu yapıyorum", "sport"),
    ("tezimin konusu", "thesis"), ("müze yarışması", "museum_competition"), ("nereye seyahat etmek istiyorum", "travel_japan"),
    ("arabam ne renk", "car"), ("kaçta uyanıyorum", "wake_up"), ("telefonum ne", "phone"), ("kedimin adı", "cat"),
    ("komşumun adı", "neighbour"), ("hocamın adı", "professor"), ("en yakın arkadaşım kim", "best_friend"),
    ("hangi üniversitedeyim", "university"), ("evim kaçıncı katta", "home_address"), ("bilgisayarımın özellikleri", "computer"),
    ("villa kaç katlı", "villa_gokce"), ("what is my sister's name", "sister_name"), ("favorite color", "favorite_color"),
    ("birthday", "birthday"), ("hangi kamerayı almak istiyordum", "buy_camera"),
]

# Written after the dictionary was finished and never used to improve it: what an unseen question can expect.
UNSEEN_FACTS = {
    "identity": {"surname": "Ornek", "age": "24", "hometown": "Kars", "school_year": "fourth year"},
    "relationships": {"father": "Hasan, carpenter", "grandmother": "Zehra, lives in Kars", "cousin": "Ece", "boss": "Ms. Tan",
                      "dog": "Karabas", "roommate": "Pelin"},
    "preferences": {"tea": "strong, one sugar", "favorite_book": "Invisible Cities", "favorite_season": "autumn",
                    "favorite_architect": "Sinan", "dessert": "kunefe", "language_practice": "Italian"},
    "projects": {"library_project": "reading hall facing north", "garden_pavilion": "timber, 40 m2"},
    "wishes": {"bicycle": "wants a folding bike", "holiday": "Black Sea in July"},
    "notes": {"shoe_size": "42", "bedtime": "after midnight", "weekly_meeting": "Thursday 14:00", "allergy_free_note": "none",
              "exam_week": "second week of June", "rent_day": "fifth of the month"},
}
UNSEEN = [
    ("soyadım ne", "surname"), ("kaç yaşındayım", "age"), ("memleketim neresi", "hometown"), ("babamın mesleği ne", "father"),
    ("babaannem nerede yaşıyor", "grandmother"), ("kuzenimin adı", "cousin"), ("patronumun adı neydi", "boss"),
    ("köpeğimin ismi", "dog"), ("çayımı nasıl içiyorum", "tea"), ("en sevdiğim kitap", "favorite_book"),
    ("en sevdiğim mimar", "favorite_architect"), ("hangi tatlıyı severim", "dessert"), ("hangi dili çalışıyorum", "language_practice"),
    ("kütüphane projem", "library_project"), ("bahçedeki pavyon", "garden_pavilion"), ("bisiklet istiyor muydum", "bicycle"),
    ("tatilde nereye gidecektim", "holiday"), ("ayakkabı numaram", "shoe_size"), ("kaçta yatıyorum", "bedtime"),
    ("haftalık toplantım ne zaman", "weekly_meeting"), ("sınavlarım ne zaman", "exam_week"), ("kiramı ne zaman ödüyorum", "rent_day"),
    ("en sevdiğim mevsim", "favorite_season"), ("ev arkadaşımın adı", "roommate"),
]


def measure(FACTS=FACTS, ASKED=ASKED) -> dict:
    """{question: rank of the right fact, 0 = not found}"""
    with tempfile.TemporaryDirectory() as tmp:
        from memory import continuity, memory_manager as mm
        base = Path(tmp)
        paths = {n: base / f for n, f in (("MEMORY_PATH", "long_term.json"), ("BACKUP_PATH", "long_term.json.bak"),
                                          ("ARCHIVE_PATH", "long_term_archive.json"))}
        with mock.patch.multiple(mm, **paths), mock.patch.object(continuity, "data_dir", lambda: base), \
                mock.patch.object(mm, "_log", lambda *_a: None):
            mm.update_memory({c: {k: {"value": v} for k, v in items.items()} for c, items in FACTS.items()})
            out = {}
            for question, key in ASKED:
                lines = [x for x in mm.search_memory(question, limit=8).splitlines() if "/" in x.split(":")[0]]
                out[question] = next((i + 1 for i, x in enumerate(lines)
                                      if x.split(":")[0].split("/", 1)[1].lower() == mm._pretty(key).lower()), 0)
    return out


def report(title: str, ranks: dict) -> None:
    n = len(ranks)
    print(f"\n{title}")
    for question, rank in ranks.items():
        print(f"{rank or '—':>3}  {question}")
    print(f"ilk sırada {sum(r == 1 for r in ranks.values())}/{n} · ilk üçte {sum(1 <= r <= 3 for r in ranks.values())}/{n} · "
          f"hiç bulunamadı {sum(r == 0 for r in ranks.values())}/{n}")


if __name__ == "__main__":
    report("Bilinen sorular", measure())
    report("Hiç görülmemiş sorular", measure(UNSEEN_FACTS, UNSEEN))
