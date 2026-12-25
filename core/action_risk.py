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
    r"\bsiparis ver", r"\bode(\b|me|meyi|mesini|yin|yi|r\b|nce|ndi)", r"\bodemeye gec", r"\bkasaya (git|gec)",
    r"\bpara\w* (gonder|transfer|yolla|cek)", r"\bhavale", r"\beft\b", r"\bfast ile", r"\biban\w* gonder",
    r"\bbakiye\w* (yukle|ekle)", r"\b(kontor|tl|lira) yukle", r"\babone ol", r"\babonelig\w* (baslat|yenile|al)",
    r"\babonelik baslat", r"\buyelig\w* (baslat|al|yukselt)", r"\bpremium\w*\b.*\b(gec|al|ol|baslat)",
    r"\bplani? yukselt", r"\bpaketi? (al|yukselt|satin)", r"\bdeneme\w* (suresi\w* )?(baslat|basla)",
    r"\bucretsiz deneme\w* (baslat|basla)", r"\bdenemeye basla", r"\brezervasyon\w* (yap|tamamla|onayla|olustur)",
    r"\brezerve et", r"\bbagis\w* (yap|gonder|ol)", r"\bbagisla", r"\bkirala", r"\bbahis", r"\bkupon\w* (oyna|yatir)",
    r"\bfatura\w* ode", r"\bteklif ver", r"\bkart\w* ile ode", r"\bodemeyi tamamla", r"\bsatin almayi tamamla",
    r"\bbilet\w* al\b", r"\bsepeti onayla", r"\bkredi kartiyla", r"\btaksitle al",
    # English
    r"\bbuy\b", r"\bbuy now", r"\bpurchase", r"\bpay\b", r"\bpay now", r"\bcheck ?out\b", r"\bplace (your )?order",
    r"\border now", r"\b(complete|confirm|submit|finish) (your |the )?(order|purchase|payment|booking|reservation)",
    r"\bsubscribe\b", r"\bstart (your |a )?(free )?trial", r"\btry (it )?free", r"\bupgrade( now| plan| to)?\b",
    r"\bdonate", r"\bsend money", r"\btransfer (money|funds)", r"\btop ?up", r"\badd (funds|money|credit)",
    r"\bbook now", r"\breserve\b", r"\brent\b", r"\bplace (a )?bet", r"\bbid\b", r"\b1-click", r"\bproceed to (checkout|payment)",
    r"\bget (it )?now\b.*\$", r"\bconfirm and pay", r"\bauthori[sz]e payment")
_SECRET = _rx(r"\bsifre", r"\bparola", r"\bpassword", r"\bpasscode", r"\bpin\b", r"\bcvv", r"\bcvc", r"\bkart numara",
              r"\bcard number", r"\biban\b", r"\bdogrulama kodu", r"\bverification code", r"\bsecurity code", r"\b2fa\b",
              r"\botp\b", r"\bone[- ]time", r"\btek kullanimlik", r"\bguvenlik kodu", r"\btc ?kimlik", r"\btckn")
_DELETE = _rx(r"\bsil\b", r"\bsil(in|me|mek|meyi|indi)?\b", r"\bkalici olarak", r"\bdelete", r"\bremove\b",
              r"\bkaldir", r"\buninstall", r"\bcop\w* bosalt", r"\bempty (the )?(trash|bin)", r"\bhesab\w* (kapat|sil)",
              r"\bbicimlendir", r"\bformat\b", r"\bsifirla", r"\breset\b", r"\bdon'?t save", r"\bkaydetme\b",
              r"\bkaydetmeden (cik|kapat)", r"\bdiscard", r"\bwipe")
_OUTBOUND = _rx(r"\bgonder", r"\bsend\b", r"\bpaylas", r"\bshare\b", r"\bpost\b", r"\byayinla", r"\bpublish", r"\btweet",
                r"\byanitla", r"\breply\b", r"\bsubmit\b", r"\bkaydol", r"\buye ol", r"\bsign ?up\b", r"\bcreate account",
                r"\bhesap olustur", r"\byorum (yap|gonder)", r"\bmesaj\w* gonder", r"\bdavet et", r"\binvite\b",
                r"\bforward\b", r"\bilet\b")
_SYSTEM = _rx(r"(?<!daha fazla )(?<!daha fazlasini )\byukle\b", r"\binstall", r"\bkur\b", r"\bkurulum\w* baslat", r"\bizin ver", r"\ballow\b",
              r"\bkabul (et|ediyorum)", r"\baccept\b", r"\bagree\b", r"\bonayla\b", r"\bconfirm\b", r"\boturumu? kapat",
              r"\bsign ?out", r"\blog ?out", r"\bcikis yap", r"\byeniden baslat", r"\brestart", r"\bkapat ve",
              r"\bshut ?down", r"\bauthori[sz]e\b", r"\bgrant\b", r"\bbagla\b", r"\bconnect\b",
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
    t = fold(text)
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
