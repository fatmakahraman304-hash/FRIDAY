"""One answer to "what could this click / key / form do?" for every agent that acts for the user.

Before this file each agent kept its own word list (screen_agent, web_agent, projector_agent,
full_authority, audit_mode), and the lists disagreed: "Siparişi tamamla" was safe in one,
"Place order" was risky but not *money* in another — and Tam Yetki answers "yes" to anything that
is not money. Now they all ask `classify()` and get one of:

    para              paying, buying, ordering, subscribing, trials that turn paid, booking, donating,
                      topping up, sending money            → always the owner's yes, in every mode
    gizli_bilgi       a password, card number, one-time code, PIN, IBAN → the owner types it
    silme             deleting, uninstalling, resetting, "don't save"
    dışarı_gönderme   sending a message, posting, sharing, publishing, signing up
    sistem            installing, granting permission, accepting terms, signing out, anything the
                      model itself called risky
    güvenli           everything else

The decision does not rest on the button's words alone. The page address, the window title and
the text around the control (an amount, a basket, "Toplam") make it a payment context, and in a
payment context any activating move whose meaning is unclear — a click on "Devam", an unlabeled
button, Enter, Space — is treated as money and asked.

Turkish: matching is done on a folded form (İ→i, I→ı, then ç ğ ı ö ş ü → c g i o s u) so suffixes
("siparişi", "SİPARİŞİNİZİ", "ödemeyi") and missing diacritics ("siparis") all match.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MONEY, SECRET, DELETE, OUTBOUND, SYSTEM, SAFE = "para", "gizli_bilgi", "silme", "dışarı_gönderme", "sistem", "güvenli"
KINDS = (MONEY, SECRET, DELETE, OUTBOUND, SYSTEM, SAFE)          # most serious first
NEVER_AUTO = frozenset({MONEY, SECRET})                           # no mode answers these for the owner

LABELS_TR = {MONEY: "para", SECRET: "gizli bilgi", DELETE: "silme", OUTBOUND: "dışarı gönderme",
             SYSTEM: "sistem", SAFE: "güvenli"}

# Moves that set something off. Hover, scroll, move, wait and a right click (it only opens a menu)
# do not; typing is judged by the field it goes into.
ACTIVATING = frozenset({"click", "double_click", "triple_click", "middle_click", "modifier_click", "mouse_up",
                        "press", "smart_click", "submit", "tap", "left_click", "key", "enter"})
TYPING = frozenset({"type", "clear_and_type", "smart_type", "fill_form", "fill"})
ACTIVATING_KEYS = re.compile(r"(^|\+)(enter|return|space|spacebar|kp_enter|numpadenter)$")


@dataclass(frozen=True)
class Risk:
    kind: str = SAFE
    reason: str = ""

    @property
    def ask(self) -> bool:
        """Does this need the owner's yes (unless Tam Yetki covers it)?"""
        return self.kind != SAFE

    @property
    def auto_ok(self) -> bool:
        """May Tam Yetki answer it for the owner? Never for money or secrets."""
        return self.kind not in NEVER_AUTO

    @property
    def label(self) -> str:
        return LABELS_TR.get(self.kind, self.kind)

    def __bool__(self) -> bool:                       # "if risk:" reads as "if it needs asking"
        return self.ask


SAFE_RISK = Risk(SAFE, "")

_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u",
                       "\u0307": ""})


def fold(text) -> str:
    """Turkish-aware lower case without diacritics: 'SİPARİŞİ Onayla' → 'siparisi onayla'."""
    s = str(text or "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)
    return re.sub(r"\s+", " ", s).strip()


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in parts))


# Patterns run on fold()ed text. A word start is \b; Turkish suffixes are allowed by not closing a stem.
_MONEY = _rx(
    # Turkish
    r"\bsatin ?al", r"\bsatinal", r"\b(hemen|simdi|tek tikla|tek tikla) al\b", r"\bsiparis\w* (ver|tamamla|onayla|gonder|olustur|bitir)",
    r"\bsiparis ver", r"\bode(\b|me|meyi|mesini|yin|yi|r\b|nce|ndi)", r"\bodemeye gec", r"\balisveris\w* (tamamla|bitir)", r"\bkasaya (git|gec)",
    r"\bpara\w* (gonder|transfer|yolla|cek|yatir|aktar)", r"\btransfer\w* (yap|et\b|onayla|baslat)", r"\byer(ini)? ayirt", r"\bhavale", r"\beft\b", r"\bfast ile", r"\biban\w* gonder",
    r"\bbakiye\w* (yukle|ekle)", r"\b(kontor|tl|lira) yukle", r"\babone ol", r"\babonelig\w* (baslat|yenile|al)",
    r"\babonelik baslat", r"\buyelig\w* (baslat|al|yukselt)", r"\bpremium\w*\b.*\b(gec|al|ol|baslat)",
    r"\byukselt\b", r"\bpaketi? (al|yukselt|satin)", r"\bdeneme\w* (suresi\w* )?(baslat|basla)",
    r"\bucretsiz deneme\w* (baslat|basla)", r"\bdenemeye basla", r"\brezervasyon\w* (yap|tamamla|onayla|olustur)",
    r"\brezerve et", r"\bbagis\w* (yap|gonder|ol)", r"\bbagisla", r"\bkirala", r"\bbahis", r"\bkupon\w* (oyna|yatir)",
    r"\bfatura\w* ode", r"\bteklif ver", r"\bkart\w* ile ode", r"\bodemeyi tamamla", r"\bsatin almayi tamamla",
    r"\bbilet\w* al\b", r"\bsepeti onayla", r"\bkredi kartiyla", r"\btaksitle al",
    # English
    r"\bbuy\b", r"\bbuy now", r"\bpurchase", r"\bpay\b", r"\bpay now", r"\bcheck ?out\b", r"\b(place|create) (your |an |the )?order",
    r"\border now", r"\b(complete|confirm|submit|finish) (your |the )?(order|purchase|payment|booking|reservation)",
    r"\bsubscribe\b", r"\bstart (your |a )?(free )?trial", r"\btry (it )?free", r"\bupgrade( now| plan| to)?\b",
    r"\bdonate", r"\bsend money", r"\btransfer (money|funds)", r"\btop ?up", r"\badd (funds|money|credit)",
    r"\bbook now", r"\breserve\b", r"\brent\b", r"\bplace (a )?bet", r"\bbid\b", r"\b1-click", r"\bproceed to (checkout|payment)",
    r"\bget (it )?now\b.*\$", r"\bconfirm and pay", r"\bauthori[sz]e payment")
_SECRET = _rx(r"\bsifre(?!leme|len|li|leyici)", r"\bparola", r"\bpassword", r"\bpasscode", r"\bpin\b(?!( this| all)? (tab|to|it|extension|chat|message|post|window)s?\b)", r"\bcvv", r"\bcvc", r"\bkart\w* numara",
              r"\bcard number", r"\biban\b", r"\bdogrulama kodu", r"\bverification code", r"\bsecurity code", r"\b2fa\b",
              r"\botp\b", r"\bone[- ]time", r"\btek kullanimlik", r"\bguvenlik kodu", r"\btc ?kimlik", r"\btckn")
_UNPICK = "".join(rf"(?<!{w} )" for w in ("secimi", "secimleri", "secimden", "isareti", "isaretini", "sabitlemeyi", "filtreyi", "filtreleri", "vurgulamayi", "kilidi"))
_DELETE = _rx(r"\bsil(in|iniz|me|mek|meyi|indi)?\b", r"\bkalici olarak (sil|kaldir)", r"\bdelete(?!d)", r"\bremove\b",
              _UNPICK + r"\bkaldir(in|iniz|mak|ma)?\b", r"\buninstall", r"\b(cop|kutu)\w*('\w+)? bosalt", r"\bempty (the )?(recycle |rubbish )?(trash|bin|deleted)", r"\bhesab\w* (kapat|sil)",
              r"^bicimlendir(\.\.\.|…)?$", r"\b(disk|surucu|birim|kart|bellek|usb)\w* bicimlendir", r"^format(\.\.\.|…)?$", r"\bformat (the |this )?(disk|drive|card|usb|volume|partition)",
              r"(?<!yakinlastirmayi )\bsifirla", r"\breset\b(?! zoom)", r"\bvarsayilan\w*( ayar\w*)? don(un|dur)?\b", r"\bdon'?t save", r"\bkaydetme\b(?! (ve|sec|yer|ayar|konum|bicim))",
              r"\bkaydetmeden (cik|kapat)", r"\bdiscard(?!ed)", r"\bwipe", r"\bimha et", r"\byok et",
              r"\b(gecmis|veri|onbelle|cerez|tarama|kayit|depolama|sohbet|liste|hepsi|tumu|tum)\w*( \w+)? temizle", r"\bclear (all|history|browsing|data|site|cache|cookies|storage|chat|list|recent)",
              r"\b(abonelig|uyelig|siparis|rezervasyon|randevu|bilet)\w* iptal", r"\bcancel (my |your |the |this )?(subscription|membership|order|booking|reservation|appointment|plan)\b")
_OUTBOUND = _rx(r"\bgonder(in|iniz|mek|meyi|sin|elim)?\b", r"\bsend\b", r"\bpaylas(in|iniz|mak|alim)?\b", r"\bpaylasim\w* (baslat|olustur|kaydet)", r"\bbaglanti\w* olustur", r"\bcreate (a |new |share |shareable |public )*link", r"\bgonderim\w* baslat", r"\bshare\b",
                r"\bpost\b(?! ?code)", r"\bya(yin|yim)la(yin|mak)?\b", r"\byayina al\b", r"\bpublish\b", r"\btweet",
                r"\byanitla", r"\bcevapla(?!r)", r"\byonlendir\b", r"\breply\b", r"\bsubmit\b", r"\bkaydol(un)?\b", r"\bkayit ol(un)?\b", r"\buye ol", r"\bsign ?up\b",
                r"\bcreate (an |a |your |new |my )*account", r"\b(gorus|geri ?bildirim)\w* (bildir|gonder|ver)", r"\bbasvur\b", r"\brandevu\w* (al|olustur|onayla)",
                r"\bhesap (olustur\b|ac\b)", r"\byorum (yap|gonder)", r"\bmesaj\w* gonder", r"\bdavet et", r"\binvite\b",
                r"(?<!go )(?<!scroll )(?<!fast )(?<!skip )(?<!step )\bforward\b(?! \d)", r"\bilet\b")
_SYSTEM = _rx(r"(?<!daha fazla )(?<!daha fazlasini )(?<!daha cok )(?<!yeniden )(?<!sonuclari )(?<!sonuc )\byukle(yin|yiniz)?\b", r"\byuklemeye devam", r"\binstall(?!ed|ation|er|ing)",
              r"\bcontinue to installation", r"(?<!doviz )\bkur(un|unuz)?\b(?! (fark|bilgi|tablo|guncel|cevir|oran|degis|hesap))", r"\bkurulum\w* baslat",
              r"\biz(in|ni) ver(in|iniz|iyorum)?\b", r"\ballow\b", r"\byetkilendir(in|iniz)?\b", r"\byonetici olarak calistir", r"\brun as admin",
              r"\bkabul (et|edin|ediniz|ediyorum|ediyoruz|ederek)\b", r"\bkatiliyorum\b", r"\baccept\b", r"\bagree\b", r"\bonayla(yin|yiniz)?\b", r"\bdogrula(yin|yiniz)?\b", r"\bconfirm\b",
              r"\boturum\w* (kapat|sonlandir)(in|iniz)?\b", r"\bbilgisayar\w* kapat", r"\bsign ?out", r"\blog ?out", r"\bcikis yap(in|iniz)?\b", r"^(guvenli )?cikis$", r"\byeniden baslat", r"\brestart", r"\bkapat ve",
              r"\bshut ?down", r"\bauthori[sz]e\b", r"\bgrant\b", r"\bbagla(n|nin|yin|yiniz)?\b", r"\bconnect\b(?! manager)",
              r"\bfabrika ayar", r"\bfactory (reset|settings)", r"\bhesab\w* (degistir|ekle|kaldir|cik)",
              r"\b(switch|add|remove) account")
# Form field names/autocomplete values that hold a secret (typed only by the owner).
_SECRET_FIELD = _rx(r"\bcc-", r"\bcard", r"\bkart", r"\bcredit", r"\biban", r"one-time-code", r"\botp",
                    r"\bcvc", r"\bcvv", r"\bcsc\b", r"\bpin\b", r"\bpasswor", r"new-password", r"current-password",
                    r"\bsecurity", r"\btckn", r"\bssn\b")
# In a payment context these are still not money: going back, leaving, looking.
_SAFE_NAV = _rx(r"^(geri|back|iptal|cancel|vazgec|kapat|close|yardim|help|ana sayfa|home|menu|ara|search)$",
                r"\bsiparis gecmis", r"\border history", r"\bsiparislerim", r"\bmy orders", r"\bkartvizit",
                r"\bsepete git\b", r"\bsepeti (gor|goruntule)", r"\bview (cart|basket)", r"\bdevam(i)? (oku|et alisverise)",
                r"\bcontinue shopping", r"\balisverise devam", r"\bincele\b", r"\bdetay")

_PAY_PLACE = _rx(r"checkout", r"\bodeme", r"payment", r"\bsepet", r"\bcart\b", r"basket", r"\bkasa\b", r"siparis",
                 r"\border\b", r"billing", r"\bfatura", r"/pay\b", r"\bpay\b", r"purchase", r"satin al", r"subscribe",
                 r"abonelik", r"booking", r"rezervasyon", r"\bbagis", r"donate", r"wallet", r"cuzdan", r"\bbakiye",
                 r"paypal", r"stripe", r"iyzico", r"papara", r"3d ?secure")
_AMOUNT = re.compile(r"(?:[₺$€£]\s?\d|\d[\d.,]{0,20}\s?(?:₺|tl\b|try\b|usd\b|eur\b|gbp\b|\$|€|£)|"
                     r"\btutar\b|\bamount due\b|\bodenecek\b|\bara toplam\b|\bsubtotal\b)")
# "Toplam" is a sum of money unless what is summed is said to be something else: "Toplam alan: 248 m²", "Toplam 12 öğe".
_SUM = re.compile(r"\b(?:toplam|total)\b(?!\s*[:=]?\s*(?:alan|insaat alani|kat|adet|oge|sayfa|dosya|boyut|area|items?|files?|pages?|size|results?)\b)"
                  r"(?!\s*[:=]?\s*\d[\d.,]{0,12}\s*(?:m2|m²|m3|m³|metrekare|m\b|cm\b|mm\b|km\b|adet|oge|sayfa|dosya|kat\b|kb|mb|gb|%|items?|files?|pages?|results?))")
_FIELDS = frozenset({"edit", "combobox"})                          # a click puts the cursor in, or opens a list: it sends nothing
_GENERIC = _rx(r"^$", r"^(devam|devam et|continue|next|ileri|tamam|ok|evet|yes|onayla|confirm|gonder|submit|bitir|"
               r"finish|done|kaydet|save|uygula|apply|go|git|>|→|›)$")
_MAIL_PLACE = _rx(r"gmail", r"outlook", r"whatsapp", r"telegram", r"teams", r"slack", r"discord", r"\bmesaj",
                  r"message", r"compose", r"e-?posta", r"\bmail\b", r"\byanitla", r"messenger", r"instagram")


def money_text(text) -> bool:
    """Does this text speak of paying, buying, ordering … (core/full_authority.money uses this)?"""
    return bool(_MONEY.search(fold(text)))


def _words_kind(text: str) -> tuple[str, str]:
    t = re.sub(r"&(?=\w)", "", fold(text))                # "K&aldır": the letter to press with Alt
    if not t:
        return SAFE, ""
    for kind, rx in ((MONEY, _MONEY), (SECRET, _SECRET), (DELETE, _DELETE), (OUTBOUND, _OUTBOUND), (SYSTEM, _SYSTEM)):
        m = rx.search(t)
        if m:
            return kind, m.group(0).strip()
    return SAFE, ""


def payment_context(url: str = "", title: str = "", context: str = "") -> bool:
    place = fold(f"{url} {title}")
    return bool(_PAY_PLACE.search(place) or (_AMOUNT.search(said := fold(context)[:6000]) or _SUM.search(said)))


def classify(label: str = "", *, action: str = "click", key: str = "", url: str = "", title: str = "",
             context: str = "", field: dict | None = None, model_risky=None, model_reason: str = "",
             typed: str = "", role: str = "") -> Risk:
    """The risk of one move. `label` is the control's own words (text, name, aria label, href);
    `context` the text around it on the page or window; `field` the element typed into; `role` what kind of control is clicked, as the system reports it."""
    action = str(action or "click").lower().strip()
    key = str(key or "").lower().strip().replace(" ", "")
    label_f = fold(label)

    # Typing: only what it goes into matters — and a secret is the owner's to type, always.
    if action in TYPING:
        f = field or {}
        blob = " ".join(str(f.get(k) or "") for k in ("type", "name", "autocomplete", "text", "id", "placeholder"))
        if (str(f.get("type") or "").lower() == "password" or f.get("protected")
                or _SECRET.search(fold(f"{blob} {label}")) or _SECRET_FIELD.search(fold(blob))):
            return Risk(SECRET, "gizli bilgi alanı")
        if "\n" in str(typed or ""):                 # a newline submits: judge it like Enter on this field
            action, key = "press", "enter"
        else:
            return SAFE_RISK

    activating = action in ACTIVATING or (action == "press" and bool(key))
    if not activating:
        return SAFE_RISK
    if action == "press" or action == "key":
        if not ACTIVATING_KEYS.search(key) and not re.search(r"(^|\+)(enter|return|space)", key):
            kind, why = _words_kind(label)              # a shortcut: only its target's words can make it risky
            return Risk(kind, why) if kind != SAFE else SAFE_RISK

    if re.match(r"(?:kaydet|save)\b(?!me)", label_f):   # over a Save button the model's "kaydetme işlemi" is the noun (saving), not "don't save"
        model_reason = re.sub(r"\bkaydetme\b", "kayıt", fold(model_reason))
    kind, why = _words_kind(label)
    pay = payment_context(url, title, context)
    if pay and kind in (SYSTEM, OUTBOUND):           # "Onayla", "Gönder", "Submit" on a payment page pays
        return Risk(MONEY, f"ödeme sayfasında '{why}'")
    if kind != SAFE:
        return Risk(kind, f"'{why}'")

    if role in _FIELDS and action == "click":
        return SAFE_RISK
    if pay and not _SAFE_NAV.search(label_f):
        return Risk(MONEY, "ödeme sayfasında ne yapacağı belli olmayan hamle")
    if action in ("press", "key") and _MAIL_PLACE.search(fold(f"{url} {title}")) and _GENERIC.search(label_f):
        return Risk(OUTBOUND, "mesaj penceresinde gönderme tuşu")

    if model_risky is True or str(model_risky).lower() == "true":
        mk, mwhy = _words_kind(model_reason)
        return Risk(mk if mk != SAFE else SYSTEM, f"model riskli dedi: {(mwhy or model_reason)[:60]}")
    mk, mwhy = _words_kind(model_reason)               # the model's own words for the move ("mesajı gönder")
    if mk != SAFE:
        return Risk(mk, f"modelin açıklaması: '{mwhy}'")
    return SAFE_RISK


def classify_text(*texts: str) -> Risk:
    """A risk for a question that comes only as words (core/confirm.request callers that pass no Risk)."""
    kind, why = _words_kind(" ".join(str(t or "") for t in texts))
    return Risk(kind, why) if kind != SAFE else SAFE_RISK


_MONEY_TOOL = _rx(r"\bpay", r"\brefund", r"\bcharg", r"\btransfer", r"\bwithdraw", r"\bdeposit", r"\binvoice", r"\border", r"\btrade", r"\btrading",
                  r"\bbuy", r"\bsell", r"\bpurchas", r"\bsubscri", r"\bdonat", r"\bbook(ing)?\b", r"\breserv", r"\bwallet", r"\bbank", r"\bmoney",
                  r"\bprice plan", r"\bbilling", r"\bodeme", r"\bsiparis", r"\biade", r"\bbanka", r"\bpara\b", r"\bcuzdan", r"\brezervasyon", r"\bbagis")
_SECRET_TOOL = _rx(r"\btoken", r"\bcredential", r"\bsecret", r"\bapi ?key", r"\bprivate key", r"\banahtar")


def tool_risk(name: str, description: str = "", arguments: str = "") -> Risk:
    """The risk of calling somebody else's tool. Nothing on a screen tells what it does, only its own words, so a noun is
    enough ("createPayment"): too careful costs one question, too easy costs money."""
    label = re.sub(r"[_\-./]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name or "")))
    said, sent = fold(f"{label} {description}"), fold(arguments)
    for kind, more, own in ((MONEY, _MONEY_TOOL, _MONEY), (SECRET, _SECRET_TOOL, _SECRET)):
        m = more.search(said) or own.search(said) or own.search(sent)
        if m:
            return Risk(kind, m.group(0).strip())
    kind, why = _words_kind(f"{label} {arguments}")
    return Risk(kind, why) if kind != SAFE else SAFE_RISK
