"""
Döviz kurları: "dolar kaç TL", "100 euro kaç lira", "sterlin ne kadar".
Avrupa Merkez Bankası'nın günlük referans kurları (Frankfurter, ücretsiz,
anahtarsız; core/open_data.currency). Web uygulamasında aynı servis kullanılır.
"""

PLUGIN = {
    "name": "currency",
    "description": (
        "Döviz kuru ve çevirme: 'dolar kaç TL', '250 euro kaç lira', 'sterlin ne kadar'; altın ve gümüş: 'gram altın', '3 çeyrek kaç lira' (base='çeyrek altın', amount=3). "
        "base: çevrilecek para (dolar, euro, sterlin, TL, altın …), targets: virgülle hedefler, amount: miktar. 'Dolar bu ay ne kadar arttı' → since=ay. Yatırım tavsiyesi verme."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "base": {"type": "STRING", "description": "dolar | euro | sterlin | TL | USD …"},
            "targets": {"type": "STRING", "description": "örn. TRY ya da TRY,EUR"},
            "amount": {"type": "NUMBER"},
            "since": {"type": "STRING", "description": "Ne kadar değişti: hafta | ay | 3 ay | yıl | bir tarih"},
        },
        "required": ["base"],
    },
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import open_data
        p = parameters or {}
        try:
            amount = float(p.get("amount") or 1)
        except (TypeError, ValueError):
            amount = 1.0
        return open_data.currency(str(p.get("base") or "USD"), str(p.get("targets") or "TRY"), amount, str(p.get("since") or ""))
    except Exception as exc:
        return f"Kur alınamadı: {exc}"
