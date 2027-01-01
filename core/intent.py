"""What kind of thing did the user just say?

The voice model decides on its own whether to call a tool; this module is the
safety net under that decision. A tool that changes something (installs, builds,
sends, deletes) asks `kind(text)` first, and when the words are a question about
the state of things ("Blender'ı yükledin mi?"), a how-to question, a "what if"
("ileride ev istesem nasıl yapar?") or plain chat, it does not act — it answers
what was asked instead.

Kinds:
    task        — a command: "duvar yap", "Blender'ı kur", "make it red"
    feedback    — a verdict on the last result: "beğenmedim", "olmamış", "güzel olmuş"
    status      — a question about state: "yükledin mi?", "bitti mi?", "is it done?"
    how         — "nasıl yapılır?", "how do I …?" (wants an explanation, not the act)
    hypothetical— "ileride … istesem", "if I asked …", "yapabilir mi?" (capability)
    chat        — greetings, thanks, feelings, opinions, small talk
"""
from __future__ import annotations

import re
import unicodedata


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").replace("İ", "i").replace("I", "ı").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t.replace("ı", "i")).strip()


# ── how Turkish says it ──────────────────────────────────────────────────────
# Speech arrives without question marks and with the words in any order ("gönderdin mi mesajı", "kapat ışıkları"),
# so the sentence is read by its endings, not by its last word:
#   the question particle or a question word  → asked, not ordered (unless it is a polite "açar mısın")
#   a conditional ("silsem", "olsa")          → supposed, not ordered (unless an order follows: "ararsa söyle")
#   a bare verb stem, -sene, -iver, -alım, "… lazım/istiyorum" → an order
#   a finished verb ("kapattım", "geldi", "gidiyorum") → told, not ordered
_Q_PARTICLE = r"\b(mi|mu|misin|musun|miyim|miyiz|muyuz|midir|mudur|miydi|muydu|miydin|muydun|misiniz|musunuz|miymis)\b"
_PARTICLE = re.compile(_Q_PARTICLE)
_ASK = re.compile(r"\b(ne|nedir|neler|neyi|neye|neyin|nasil|neden|nicin|niye|kac|kacta|kacinci|hangi|hangisi|hangisini|kim|kimdir|"
                  r"kimin|kimi|nere\w*|nerde\w*)\b")

# imperative stems. The second group is also an ordinary noun or adjective ("aç", "yaz", "at"), so it counts
# only where an order stands: first, last, before a softener, or after "ve / sonra / da".
_STEMS = ("caldir calistirt yap kapat sil ekle cikar degistir getir goster gonder kaydet indir yukle baslat durdur olustur ciz tasi buyut "
          "kucult boya cevir uygula ogret gelistir duzelt duzenle duzenleyip hazirla oku guncelle incele arastir listele "
          "yazdir kilitle aktar yansit calistir kopyala yapistir sadelestir genislet daralt uzat kisalt yukselt "
          "alcalt dondur aynala kapla koy birak bitir devam uyandir hatirlat sustur dinle konus soyle gonderme yolla ilet "
          "paylas ertele temizle bosalt sikistir ayir birlestir bol kaydir sar yavaslat hizlandir ayarla dusur yukari "
          "kaldir indirme siparis tasarla unut unutma vazgec vazgectim yenile dene tekrarla kontrol test iptal render "
          "koyulastir ac kapa yaptir calma kes sus gizle sondur yak kis kapatma kapama silme acma yapma degistirme "
          "izle seyret kur bagla baglan ozetle hesapla olc isimlendir adlandir kapayip acip getirt cagir calistirma dur bekle "
          "basla gec don gir cik gel git otur kos cal sec isaretle doldur topla cizdir yazdirma tamamla onayla reddet").split()
_NOUNISH = set("ac yaz at ara bak bul al ver sor kos gec don cal kur dur kes kis sar yak bol sec devam test kontrol render "
               "siparis iptal gel git gir cik otur sus yap dene koy dinle bekle birak yukari ayir kapa izle cikar".split())
# common Turkish verb stems: as a sentence's last word they are an order, and they tell "kaldırsam" (a verb) from "Hasan"
_VERBS = set("""ac acikla aciklat adlandir ag ak aktar al alcalt algila alistir an anlas anlat ara arala arastir art artir as asil at
ata atla avla ayarla ayik ayikla ayir azal azalt bagisla bagla bak bakin baglan bas basla baslat batir bayil bekle bekletme belirle belirt bez
beze bil bildir bile bin birak biriktir birles birlestir bit bitir bol bos bosal bosalt boya boz bozul bul bulas bulustur bur buyu buyult buyut cag cagir
cak cal caldir calis calistir carp cek cekil cevir cevirt cevrele ciftle cik cikar cikart ciz cizdir cogalt cok cokert cop coz cozdur dagit dal
daralt daya de degis degistir dek del denetle dene denkle derle devret devir dik dikle dil dile dinle diz dizdir dik dog dogra dogrula
dogrult dok doku dokun doldur dolas dolastir don dondur donustur dose dov duplike dur durdur durula dus dusun dusur duy duyur duzelt duzenle duzle eg
egil ek ekle ekletme eksilt ele elle emret en engelle eri erit ertele es esitle esle eslestir esnet et etiketle evir evet ez filtrele fircala
firlat formatla gec gecir geciktir gel genislet genisle ger gerdir getir getirt gez gezdir gir giris git giy gizle gom gonder gor gorun goster goturt gotur gozat
gul guncelle guzellestir hafiflet harca hatirla hatirlat havalandir haz hazirla hazirlat hedefle hesapla hizala hizlandir hisset ic icer iliskilendir ilerle ilerlet ilet incele inceltt incelt
in indir inan ip iptal ise iste isaretle isit islat isle isimlendir it itele izle kac kaldir kal kalinlastir kap kapa kapat kapla kar karala karart karis
karistir karsila karsilastir kas kat katla kay kaydet kaydir kaynat kaz kazan kenarla kes kesistir kestir kilitle kir kirala kirp kirpt kis kisalt kisitla kiyasla koklat kontrol
kopar kopyala kopyalat kork koru kos koy koyulastir koyult kucult kullan kur kurcala kurtar kurtul kus lekele listele mahvet mirildan mola mutlu nakset ne negatif numaralandir
nitele nokta odakla ode odul oku okut okutt ol olc olcekle olcul oldur olustur on onar onayla oner optimize ortala ort ot otele otur oturt oy oyna oynat ozetle ozellestir oz
parla parlat patlat pakle paketle paylas pis pisir planla poz programla puanla raporla resimle renklendir reddet rotala sabitle sac sag sagla sakla salla san sar sat savur say saydir
sayfala sec seg sekillendir sendele ser serbest sergile sev seyret sez sifirla sifrele sik sikistir sil sildir simule sinirla sirala siva siyir sok sokul sol son sondur sonlandir sor sorgula
soy soyle sozles sul sula sun sunum sur surdur sus sustur suz tak takip takla tamamla tamir tan tani tanimla tanit tara tart tasarla tasi tasit tat taz tazele tekrarla temizle
temizlet teslim test tikla titret topla toparla toplat tut tutustur tuz tuzla ucur uc ugra ulas ulastir unut uret us uygula uyandir uyar uyarla uydur uyu uyut uz uzaklastir uzat uzlas
var vazgec ver vur yak yakala yakinlastir yaklas yaklastir yap yapistir yaptir yar yarat yardim yarat yas yasla yat yatir yavasla yavaslat yay yayinla yaz yazdir ye yedekle yedir yeg yenile
yerlestir yetis yetistir yik yika yikat yil yirt yogunlastir yoket yokla yolla yont yor yorumla yudum yukle yuksel yukselt yumusat yurut yuru yut yuvarla yuvarlat yuz zenginlestir ziple ziyaret zorla
modelle renderla renderle olculendir olceklendir boyutlandir agaclandir aydinlat animasyonla netlestir keskinlestir bulaniklastir grupla kesitle gorsellestir
cevapla ayirt rezerve saydamlastir dokula katla ofsetle extrude yuvarla pahla golgelendir isiklandir havalandir dijitallestir vektorlestir
duraklat yanitla loslastir kostur sina bindir seslendir altyazila etkinlestir planlat ozetlet""".split())
_ALL_STEMS = set(_STEMS) | _NOUNISH
_VOICE = ("", "ma", "me", "abil", "ebil", "yabil", "yebil", "il", "ul", "in", "un", "n", "lar", "ler", "ayim", "tir", "dir")


def _conditional(word: str) -> bool:
    """kaldırsam, eklesek, yapmasan, olsa, biterse — a verb with -sa/-rsa, not a name ending in -san."""
    m = re.match(r"^(\w+?)(?:y?s[ae](?:m|k|n|niz|lar|ler|ydi\w*)?)$", word)
    if not m or _COND_NOT.match(word):
        return False
    root = m.group(1)
    if re.search(r"([aeiu]r|m[ae]z|iyor|uyor|mis|mus|acak|ecek|di|du|ti|tu)$", root) and len(root) > 3:
        return True                                      # biterse, olmazsa, geliyorsa
    if root in ("ol", "var", "yok", "ne"):
        return root != "ne"
    for v in _VOICE:
        if root.endswith(v):
            base = root[:len(root) - len(v)] if v else root
            if base in _VERBS or (base.endswith("d") and base[:-1] + "t" in _VERBS):
                return True
    return False

_ORDER_FORM = re.compile(r"^\w{2,}?(?:(?<=[a-z]{2})(?:sana|sene)|[iu]ver(?:sene|sen|in)?|(?:y?[ae]lim))$")
_NEED = re.compile(r"\b(\w+m[ae]n(i|iz|izi)?|\w+m[ae]n[iu]) (lazim|gerek|gerekiyor|istiyorum|rica ediyorum|isterim)\b"
                   r"|\b(istiyorum|isterim|lazim|olsun|olmasin|kalsin|dursun|gitsin|yapilsin|acilsin|kapansin|baslasin)\b")
_SOFTENER = {"bakalim", "artik", "biraz", "hemen", "simdi", "lutfen", "ya", "hadi", "bi", "bir", "o", "zaman", "da", "de", "sunu",
             "bunu", "onu", "su", "bana", "beni", "tamam", "gitsin", "daha", "once", "sonra", "bari", "yine", "friday", "jarvis"}
_LINK = {"ve", "sonra", "da", "de", "hadi", "evet", "tamam", "peki", "olur", "hayir", "yok", "lutfen", "bana", "sen", "simdi", "once",
         "friday", "jarvis", "artik", "bi", "bir"}
_TELL = re.compile(r"\b(masal|fikra|hikaye|saka|bilmece|siir)\w*\b")
_EXPLAIN = re.compile(r"\b(anlat|anlatsana|acikla|aciklasana|acikliyor|aciklar|anlatir|tarif et|ogretsene)\b")
_LOOKFIRST = re.compile(r"\b(bak|baksana|arastir|bul|ara|kontrol et|ogren|sor|soyle|goster)\b( \w+){1,}")

_POLITE = re.compile(r"\b\w+(ar|er|ir|ur|abilir|ebilir|iver|uver|r) (misin|musun|misiniz|musunuz)\b|\blutfen\b|"
                     r"(?<!satin )\b(al|iste|ist|dinle|izle|gor|duy|oku)\w*[ae]bilir (miyim|miyiz)\b|\b(oynaya|dinleye|izleye|baka|aca|baslaya|devam ede)lim mi\b|\boyun\w* ne dersin\b|"
                     r"\b(?!yap|ol)\w+[ae]bilir miyiz\b|\b\w+m[ae]y[ae] ne ders(in|iniz)\b|"
                     r"\brica (etsem|ediyorum|edecegim)\b|^(can|could|would|will) you\b|\bplease\b")
_COND_NOT = re.compile(r"^(doksan\w*|bursa\w*|hadise\w*|insa|insaat\w*|gulsen|bahtisen|converse|karsa|aksa\w*|kasa|masa|kisa|yoksa|mesela|hisse|kose|ise|herkese|firsat\w*|insan\w*|usak|arsa\w*|nese\w*|eksen|lisans\w*|"
                       r"\w+(sana|sene)|\w+iversen|esas\w*|asansor\w*|piyasa\w*|pansiyon|hassas|klasor\w*|kesin|nasilsa|neyse|kimse\w*|"
                       r"aksam|yuksek\w*|yasak|aksak|kesek|topsa|adrese?|ayse|hatice\w*|musa|elbise\w*|adrese|sese|derse|mese|tasa\w*|yasa\w*|kurse|merkese|noktasa|salsa|hepse|sirasa|bolmesa)$")
# "bir gün önceden hatırlat" is a day before, "öbür gün" the day after tomorrow, "mümkün olan en kısa sürede" as soon as it can be
_WOULD = re.compile(r"\b(acaba|mumkun(?! olan| oldug)|ileride|ilerde|(?<!yogun )(?<!guzel )(?<!iyi )(?<!uzun )(?<!zor )bir gun(?! (once\w*|evvel\w*|sonra\w*|kala|var\w*|icin|boyunca|ertele\w*|ileri))|ne olurdu|becerebilir)\b"
                    r"|\b(miydin|muydun|miydi)\b|\b(?!gereken\b|erken\b)\w+(ken|kesilirse|giderse) (de )?(\w+ )*\w+ (misin|musun|mu|mi)\b"
                    r"|\b(sen|siz)\b.*\b(da|de)\b \w+(abil|ebil)\w* (misin|musun|misiniz|musunuz)\b"
                    r"|\byap(ar|abilir) mi\b|\bif i (asked|said|wanted)\b|\bwould you be able\b|\bcould you ever\b|\bis it possible\b"
                    r"|\b(istesem|desem|dersem)\b.*\b(yapar|yapabilir|kurar|acar|eder)\b")
_STATUS = re.compile(
    r"\b\w{2,}(di|du|ti|tu|dim|din|dun|tin|tun|dik|duk|tik|tuk|diniz|dunuz|mis|mus|yor|iyor|uyor) " + _Q_PARTICLE +
    r"|\b(hazir|acik|kapali|yuklu|kurulu|bagli|aktif|guncel|dolu|bos|tamam|var|yok|calisir|kilitli|sarjda\w*|bitmek uzere|calisir durumda) " + _Q_PARTICLE +
    r"|\b(hala|halen) .*" + _Q_PARTICLE +
    r"|\b(nereye|nerede|nerde|ne zaman|neyi|hangi|hangisini|kaci?|neler|ne)\b[^?]*\b\w+(din|dun|tin|tun|dik|duk|tik|tuk|mistik|mustuk|miştik)\b"
    r"|\b(ne durumda|ne asamada|kacinci asama\w*|ne kadar kaldi|ne kadar surer|ne zaman (biter|cikar|hazir|bitecek|cikacak|gelir)|"
    r"durum ne|durumu ne|ne oldu|ne yapiyor?sun|neler yapiyor?sun|nasil gidiyor|nerde kaldi\w*|nerede kaldi\w*|kac (dakika|saat|gun|adim) kaldi)\b"
    r"|\b(pil|pilin|sarj|sarjin)\b.*\bkac\b|\bkac\b.*\b\w*(im|um|imiz|umuz|n) var\b|\b(simdi|su an|su anda)\b.*\b\w+yor\b"
    r"|\bhangi (\w+ )?(bagli|acik|calisiyor|caliyor|yuklu|asama\w*|adim\w*)\b|\bkacinci \w+(yiz|yim|sin|siniz|da|de)\b"
    r"|\b(ne|neler) (degisti|eklendi|silindi|geldi|bitti|kaldi)\b|\bkac \w+ kaldi\b|\bdegil mi\b"
    r"|\b(is it done|did you|have you|is it (ready|installed|finished|running)|what'?s the status|how far)\b")
_HOW_EN = re.compile(r"\bhow (do|can|does|to)\b|\bwhat (is|does|are)\b|\bwhy\b")
_ABILITY = re.compile(r"\b(ne|neler) (yapabil|biliyor|bilir)\w*\b")
_FEEDBACK = re.compile(
    r"\b(begenmedim|begendim|begenmedi\w*|sevmedim|sevdim|bayildim|olmamis|olmus|yakismamis|yakismis|"
    r"tam istedigim|istedigim gibi|boyle olmaz|bu olmadi|simdi oldu|iste (bu|boyle)|eline saglik|aferin|bravo|"
    r"harika|super|mukemmel|berbat|cirkin|rezalet|sacmala\w*|fena degil|idare eder|ne bicim|yavassin|hizlisin|"
    r"(yine|gene|hala) (yanlis|ayni hata\w*|bozuk)|yanlis (anladin|anliyorsun|duydun|yaptin|cizdin|olmus)|"
    r"anlamadin|anlamiyorsun|(oyle|bunu|boyle) (ben )?(demedim|istemedim)|daha iyiydi|daha guzeldi|"
    r"hosuma git\w*|hic (guzel|iyi|gercekci|hos)|kotu ol\w+|iyi is|yanlis bu|cok (kotu|sacma|kalabalik)|sevmedi\w*|"
    r"i don'?t like|you misunderstood|that's not what i said|looks (good|bad))\b|\bbu \w+ degil \w+$")
_CHAT = re.compile(r"^(selam|merhaba|naber|ne haber|nasilsin|gunaydin|iyi (aksamlar|geceler|gunler)|tesekkur\w*|sag ?ol\w*|"
                   r"eyvallah|tamam|peki|anladim|evet|hayir|olur|hos ?ca ?kal|gorusuruz|kolay gelsin|allah \w+|aynen|bence( de)?|"
                   r"neyse|hmm*|hm|sey|ee+|of|uf|ya|hadi ya|hi|hello|thanks|thank you|ok|okay)\b")
_CHAT_Q = re.compile(r"^(nasilsin|naber|ne haber|iyi misin)\b")
_TOLD = re.compile(r"\b\w{2,}(yorum|yoruz|yorlar|yor|dim|dum|tim|tum|dik|duk|tik|tuk|diler|dular|tiler|tular|di|du|ti|tu|"
                   r"misti\w*|mustu\w*|mistim|mustum|mis|mus|misler|muslar|acagim|ecegim|acagiz|ecegiz|acak|ecek|"
                   r"meyecegim|mayacagim|irim|erim|arim|urum|iriz|eriz|ariz|uruz)\b")
_TOLD_NOT = {"simdi", "kendi", "hadi", "pardi", "yedi", "kedi", "cadi", "hindi", "adi", "tadi", "yardim", "adim", "bidi", "gidi", "vazgectim",
             "altti", "gunduz", "ustu", "ortu", "kutu", "kotu", "odti", "sinirti", "dortu", "gumus", "yumus", "yemis", "gecmis", "gelecek", "icecek",
             "yiyecek", "dilim", "bolum", "resmi", "ismi", "cami", "yatirim", "tasarim", "cizim", "urum", "verim", "durum", "yarim"}
_ABOUT = re.compile(r"\b\w*(gunum|yogunum|yorgunum|hastayim|mutluyum|uzgunum|acim)$|^hos bulduk|\b\w+(deyim|dayim|teyim|tayim|deyiz|dayiz)\b|^(ben|biz|hava|bugun hava|canim|karnim|basim)\b|^(sen|siz)\b.*\b(iyisin|guzelsin|harikasin|\w+sin|\w+sun)\b")
_HAVE = re.compile(r"\b\w{2,}(?:[iu]m|[ae]m|[iu]m[iu]z|[ae]m[iu]z) (?:var|yok)$")                     # "yarın sınavım var": told, nothing ordered
_EN_ORDER = re.compile(r"\b(make|build|create|install|open|close|delete|remove|add|change|show|send|save|render|start|stop|"
                       r"fix|move|paint|draw|turn|set|play)\b")


def _stem(word: str) -> str:
    """'yapsana', 'yapiver', 'yapin' → 'yap' when that is an order, else ''."""
    if word in _ALL_STEMS:
        return word
    for cut in ("ivermeni", "iversene", "uversene", "iversen", "uversen", "iverin", "sanaya", "sana", "sene", "iver", "uver", "yiver",
                "iniz", "unuz", "yin", "yun", "in", "un"):
        if word.endswith(cut) and len(word) > len(cut) + 1:
            root = word[:-len(cut)]
            for r in (root, root[:-1] if root.endswith("y") else root,
                      root[:-1] + "t" if root.endswith("d") else root):         # gidiver → git
                if r in _ALL_STEMS and not (cut in ("in", "un") and r in _NOUNISH):
                    return r
            if cut in ("yin", "yun", "in", "un", "iniz", "unuz") and len(root) >= 4 and root in _VERBS:
                return root                              # "yanıtlayın", "bildirin": the polite plural of any verb
    return ""


# verbs that are also something else at the end of a sentence ("evet var", "bir yıl")
_NOT_LAST = {"var", "bit", "son", "on", "ne", "ol", "en", "es", "sol", "cok", "say", "an", "bos", "evet",
             "bas", "kar", "dil", "tuz", "yas", "yil", "gul", "oy", "sac", "yar", "ot", "mola", "us", "ek", "kac", "kal", "de"}


_CARRIED = {"mesaj", "mail", "sms", "posta", "eposta", "email", "ileti", "cevap", "yanit", "haber", "bilgi", "siparis", "izin", "ara"}


def _order(words: list[str]) -> bool:
    """Is there an imperative in these words?"""
    if len(words) > 1 and words[-1] in _VERBS - _NOT_LAST:
        return True                                      # Turkish ends an order with the bare verb
    if len(words) >= 4 and words[-1] == "de" and _conditional(words[1]):
        return True                                      # "Ali ararsa meşgul de"
    for i, w in enumerate(words):
        if i and w in ("at", "ver", "yaz", "cek") and words[i - 1] in _CARRIED:
            return True                                  # "… için mesaj at yoksa süresi dolacak"
        if _ORDER_FORM.match(w) and w not in ("bakalim", "olalim", "halim", "salim", "zalim", "talim", "selim", "kalim", "bizsene"):
            return True
        root = _stem(w)
        if not root:
            if (w in ("et", "edin") and i) or (w == "ol" and i and words[i - 1] not in ("sag", "var", "eksik")):
                return True
            continue
        if root not in _NOUNISH or w != root:
            return True
        before, after = words[:i], words[i + 1:]
        if len(words) > 2 and words[-1] in ("de", "diye") and root == "yaz":
            return True                                  # "anneme yaz geliyorum de"
        if not after or not before or after[0] in _SOFTENER or before[-1] in _LINK:
            return True
        if len(after) <= 3 and not _TOLD.search(" ".join(after)) and any(b.endswith(("i", "u", "a", "e")) for b in before[-1:]):
            return True                                  # "bana şunu aç televizyonda"
    return False


# "Ahmet'e yaz geç kalıyorum", "anneme mesaj at akşam geliyorum": who, the order, and then the message in the user's own words.
# What follows is what is to be written, not something being told to FRIDAY; "Ahmet'e yaz dedim" is.
_DICTATED = re.compile(r"^(?:\w+ ){0,4}?(?!(?:bana|sana|bize|size|buraya|oraya|suraya|nereye)\b)\w*(?:e|a)(?: \w+(?:tan|ten|dan|den))? (?:(?:bir |bi )?(?:mesaj|mail|sms|ileti|e ?posta|e ?mail|elektronik posta) (?:at|yaz|gonder|cek|yolla)|yaz|soyle|ilet|bildir|haber ver|cevap (?:ver|yaz)|yanit (?:ver|yaz))\b (?!d[ei]|demi|mi\b|mu\b|mis|mus|diye\b|da$|de$|sana$|sene$)\w+")


_EMBEDDED = re.compile(r"\b(?:ne|neyi|neler|nere\w*|kac\w*|hangi\w*|kim\w*|nasil|neden)\b.*\b\w+(?:dig|dug|tig|tug|acag|eceg)(?:im|in|imiz|iniz|lar|ler|um|un)?[iu](?:n[iu])?\b")


def _wished(words: list[str], conditional: list[str]) -> bool:
    """One verb with -sen and nothing that follows from it: "ışığı kapatsan". "Kapatsan elektrik gider mi" supposes, "sen olsan" too."""
    if len(conditional) != 1 or len(words) < 2 or _PARTICLE.search(" ".join(words)) or _ASK.search(" ".join(words)):
        return False
    m = re.fullmatch(r"(\w+?)y?s[ae]n(?:iz)?", conditional[0])
    if not m or m[1] in ("ol", "bil", "gor", "de", "iste", "duy", "sev", "anla") or re.search(r"(?:[aeiu]r|m[ae]z|iyor|uyor|mis|mus|di|du|ti|tu)$", m[1]) and m[1] not in _VERBS:
        return False
    after = words[words.index(conditional[0]) + 1:]
    return not after or (len(after) <= 3 and after[0] in ("su", "bu", "sunu", "bunu", "onu", "suna", "buna", "ona", "ya", "artik", "hadi", "bi", "bir", "lutfen", "bana"))


# What the user said NOT to do, and the steps that would do it all the same.
_NOT_TO = {"sil": "delete|remove|clear|erase|trash|uninstall", "gonder": "send|post|publish|share|tell|message", "at": "send|post|message|trash|delete", "yaz": "send|tell|message|write|type",
           "paylas": "share|post|publish|send", "ac": "open|launch|play|start|turn_on|^on$|unlock", "kapat": "close|shutdown|sleep|power|turn_off|^off$|quit|restart", "cal": "play",
           "ara": "call|dial", "baslat": "start|run|launch|develop", "indir": "download|install", "yukle": "upload|install", "kaydet": "save", "tasi": "move", "kilitle": "lock",
           "yap": "send|delete|remove|buy|order|publish|shutdown|install|develop", "degistir": "edit|rename|replace|change|set", "calistir": "run|start|launch|execute", "yayinla": "publish|release|merge|post"}
_DONT = re.compile(r"(?:^|\s)(" + "|".join(sorted(_NOT_TO, key=len, reverse=True)) + r")m[ae](?:y[iu]n(?:[iu]z)?)?(?: (?:sakin|lutfen|artik|simdi|daha|onu|bunu|sunu|hic))*$")


def forbids(said: str, name: str, args: dict | None) -> bool:
    """"Sakın silme", "hayır gönderme" — and the call would do just that. Only the last clause counts: "silme, taşı" wants the moving."""
    clauses = [c.strip() for c in re.split(r"[.,;:!?]+", _norm(said)) if c.strip()]
    m = _DONT.search(clauses[-1]) if clauses else None
    if not m or len(clauses[-1].split()) > 7:
        return False
    step = " ".join(str(v).lower() for k, v in (args or {}).items() if k in ("action", "mode", "op", "command"))
    words = f"{name} {step}" if not step or name in ("send_message", "open_app") else step
    return any(re.search(_NOT_TO[m[1]], w) for w in re.split(r"\s+", words) if w)


def _told(t: str) -> bool:
    return any(m.group(0) not in _TOLD_NOT for m in _TOLD.finditer(t))


def kind(text: str) -> str:
    t = re.sub(r"\bbir kac(?=\w* )", "birkac", _norm(text))       # "bir kaç radyo bul": a few, not how many
    mark = t.endswith("?")
    parts = [p.strip() for p in re.split(r"[.,;:!?]+", t) if p.strip()]
    t = " ".join(re.findall(r"[\w']+", t))
    if not t:
        return "chat"
    words = t.replace("'", " ").split()
    words = [w for w in words if len(w) > 1 or w in ("o",)]
    while words and words[0] in ("friday", "jarvis", "ya", "yani", "sey", "ee", "bi", "hey") and len(words) > 1:
        words = words[1:]
    t2 = " ".join(words)
    if not t2:
        return "chat"
    if re.search(r"\bnerede kaldi\w* (oradan |ordan )?(devam|basla|surdur)", t2):
        return "task"                                    # "nerede kaldıysak devam et": a place, not a question
    if _DICTATED.match(re.sub(r"^(?:friday|jarvis|hey|ya|hadi|lutfen|tamam|evet|simdi) ", "", t.replace("'", ""))):
        return "task"
    order = _order(words) or bool(_NEED.search(t2)) or bool(_EN_ORDER.search(t2) and not mark)
    particle = bool(_PARTICLE.search(t2))
    asks = particle or bool(_ASK.search(t2)) or mark or bool(_HOW_EN.search(t2))
    if _CHAT_Q.search(t2) or re.search(r"^(hos ?ca ?kal|bence( de)?|sag ?ol|kolay gelsin)$", t2) or re.search(r"^allah \w+ (olsun|versin|korusun)$", t2):
        return "chat"
    conditional = [w for w in words if _conditional(w)]
    explain = bool(_EXPLAIN.search(t2)) and not _TELL.search(t2)
    strong = _WOULD.search(t2)

    if not mark and _wished(words, conditional):
        return "task"                                    # "şunu bir düzeltsen", "bir baksan şu dosyaya": asked for softly
    if not mark and len(words) >= 3 and words[-2] in ("mi", "mu") and words[-1] in _VERBS and _order(words[-1:]):
        return "task"                                    # "cv mi güncelle": his CV, written apart; a question never ends with a bare verb
    if not mark and particle and len(words) >= 4 and words[-1] in _VERBS - _NOT_LAST and not _ASK.search(t2) and _order(words[-2:]):
        return "task"                                    # "takvime spin kursu mu cumartesi yediye ekle": the particle was misheard, the order was not
    # supposed
    if strong and not (_POLITE.search(t2) and re.search(r"\b(simdi|hemen|lutfen)\b", t2)):
        if not (order and not asks):
            return "hypothetical"
    if conditional and "rica etsem" not in t2:
        wish = re.search(r"\b(iyi olur|guzel olur|sevinirim)\b", t2)
        if wish and not asks:
            return "task"
        if not order or (asks and not _order(words[-2:])):
            return "hypothetical" if not _ABILITY.search(t2) else "how"
    # politely ordered
    if _POLITE.search(t2) and not _STATUS.search(t2):
        return "how" if explain else "task"
    if explain and not particle:
        return "how"
    # asked inside an order: "saat kaçta çıkacağımı yaz Ayşe'ye", "ne varsa kapat", "kaçta kalkacaksam ona göre alarm kur"
    if order and asks and not particle and not mark and (_EMBEDDED.search(t2) or re.search(r"\bne varsa\b|\bona gore\b", t2)):
        return "task"
    # asked
    if asks:
        look = _LOOKFIRST.match(t2) or _LOOKFIRST.search(" ".join(words[:3]) + " x x")
        if order and look and not mark:
            return "task"                                # "bir bak bakalım mail gelmiş mi"
        if _FEEDBACK.search(t2) and not particle and not _ASK.search(re.sub(r"\bne bicim\b", "", t2)):
            return "feedback"
        if _STATUS.search(t2) or (mark and "durum" in t2):
            return "status"
        if order and not particle and not mark and _order(words[-2:]) and len(words) > 3 \
                and not re.search(r"\b(kac|kaca|kacta) \w+", t2):
            return "task"                                # "ne varsa sil", "neden olmuyor bi düzelt"
        return "how"
    # judged, with or without a correction: the last clause decides ("yanlış anladın, müziği kapat")
    if _FEEDBACK.search(t2):
        rest = _FEEDBACK.sub(" ", t2).split()
        return "task" if order and _order(rest) else "feedback"
    if _CHAT.search(t2) and not (order and len(words) > 1):
        return "chat"
    if order:
        # someone else did it, or it is being told: "Ahmet ışığı kapatmış yine", "arkadaşım araba al-mış"
        last = parts[-1].split() if parts else words
        if _told(" ".join(last)) and not _order(last) and not _NEED.search(t2):
            return "chat"
        return "task"
    if _told(t2) or _ABOUT.search(t2) or len(words) <= 2 or _HAVE.search(t2):
        return "chat"
    return "task"                                        # "iki katlı, havuzlu bir villa": what is wanted, unsaid verb


def is_statement(text: str) -> bool:
    """The user told something about the world ("o dosyayı ben silmiştim"), nothing to do about it."""
    t = " ".join(re.findall(r"[\w']+", _norm(text)))
    words = t.split()
    short = len(words) == 2 and words[0] not in ("evet", "tamam", "olur", "peki", "aynen", "tabii", "tabi", "ok", "tamamdir")       # "evet onayladım" is a yes
    return kind(text) == "chat" and (len(words) >= 3 or short) and _told(t)


ACTS = {"task", "feedback"}


def should_act(text: str) -> bool:
    """Only commands and corrections change things; questions and chat get an answer."""
    return kind(text) in ACTS


def not_a_command(text: str, status: str = "") -> str:
    """What a tool tells the model when it was called for something that is not a command."""
    k = kind(text)
    what = {"status": "a question about the current state", "how": "a question about HOW something is done",
            "hypothetical": "a hypothetical / capability question", "chat": "conversation"}.get(k, "not a command")
    return (f"NOT EXECUTED: the user's words were {what}, not a request to do it now. Answer them in their language"
            + (f" — current state: {status}" if status else "") + ". Do it only if they then ask for it.")


# tools (or tool actions) that only look — they may answer any kind of question
_LOOK_NAME = re.compile(r"(search|recall|weather|time|clock|date|status|screen|read|get_|list|find|look|check|info|news|"
                        r"translat|calc|describe|inspect|query|web|memory|vision|camera|explain|define|knowledge|"
                        r"lookup|fetch|price|stock|currency|wiki|summar|scan_research|capabilit|help)", re.I)
_LOOK_ACTIONS = {"status", "list", "inspect", "info", "get", "read", "search", "guide", "lessons", "knowledge",
                 "preview", "show", "help", "query", "find", "check", "describe", "explain", "history", "state",
                 "errors", "logs", "report"}


# What each tool only looks up, counts or tells, where its own word for it is not in the list above. Without a row here a
# question about it ("bu ay ne harcadım", "kaç basamak olur", "günüm nasıl geçti") was answered with NOT EXECUTED.
# "*": every step of that tool. tests/test_questions_answered.py asks them one by one.
_LOOKS = {
    "web_search": "*", "day_report": "*", "site_tools": "*", "native_diagnostics": "*", "capacity_simulation": "*", "window_flash": "*", "plugin_review": "*", "normal_map": "*",
    "control_center": "*", "expenses": {"summary"}, "project_memory": {"ask", "brief"}, "timers": {"watch"}, "meeting_notes": {"last", "find"}, "doc_compare": {"compare"}, "ifc_model": {"compare"},
    "file_controller": {"largest", "disk_usage", "recent"}, "disk_cleanup": {"scan", "where"}, "laptop_battery": {"health"}, "youtube_studio": {"stats", "comments", "templates", "analyze"}, "youtube_video": {"summarize", "find", "get_info", "trending"}, "computer_settings": {"list_windows", "wifi_status", "wifi_list"}, "computer_control": {"busiest", "copy"},
    "pc_security": {"password_check", "file_check", "link_check"}, "memory_care": {"copies", "recent", "doubles"}, "self_update": {"check", "history"}, "smart_home": {"timers", "check"}, "deadlines": {"plan"}, "calendar_days": {"when", "count", "add"}, "browser_control": {"get_text", "get_url"}, "whatsapp": {"contacts", "unread", "catch_up"}, "message_assistant": {"unread", "catch_up"}, "autocad_live": {"measure"}, "web_studio": {"check"},
    "background_tasks": {"agenda_day", "agenda_week", "result", "agents", "cognitive_list", "cognitive_status", "task_checkpoint_history"},
    "file_processor": {"summarize", "analyze", "stats", "word_count", "ocr", "extract_text", "review", "transcribe", "validate", "filter", "translate_hint"},
    "desktop_control": {"current_wallpaper", "stats"}, "awareness": {"recent"}, "mcp_servers": {"tools"}, "architect": {"areas", "cost", "schedule", "versions", "rules", "acad", "env"},
    "model_check": {"status", "news"}, "hearing": {"status", "mic", "words"}, "dev_agent": {"status", "open", "changes"}, "game_updater": {"download_status", "schedule_status"}, "photoshop": {"shortcuts"}, "survey": {"brief", "materials"}, "folder_backup": {"changes"}, "focus_mode": {"stats"}, "blender_studio": {"shadows"}, "self_check": {"full"},
    "flashcards": {"review", "aloud"}, "android_device": {"look", "apps"}, "apps": {"connected"}, "wiz_light": {"discover"}, "home_devices": {"scan", "clients"}, "studio_utilities": "*",
}
_LOOK_OPS = {"", "list", "top", "read", "status"}
_APP_LOOKS = re.compile(r"(?:^|_)(FETCH|GET|LIST|SEARCH|FIND|READ|QUERY|LOOKUP)(?:_|$)")
_APP_ACTS = re.compile(r"(?:^|_)(SEND|CREATE|DELETE|UPDATE|INSERT|ADD|REMOVE|MOVE|TRASH|PATCH|MODIFY|POST|REPLY|WRITE|UPLOAD|SHARE|ARCHIVE|MARK|SET|RUN|EXECUTE|CLEAR|EDIT|INVITE|ACCEPT|CANCEL)(?:_|$)")


def is_read_only(name: str, args: dict | None = None) -> bool:
    """A tool call that only looks. An explicit action decides first (todo_list action=add changes
    things, blender_studio action=status only looks); without one, the tool's name does."""
    args = args or {}
    step = next((v for key in ("action", "mode", "operation") if (v := str(args.get(key) or "").lower().strip())), "")
    looks = _LOOKS.get(name)
    if looks and (looks == "*" or step in looks):
        return str(args.get("op") or "").lower().strip() in _LOOK_OPS
    if name == "apps" and step == "run":                       # "bugün takvimimde ne var": reading a calendar or a mailbox
        slug = str(args.get("tool_slug") or "").upper()
        return bool(_APP_LOOKS.search(slug)) and not _APP_ACTS.search(slug)
    for key in ("action", "mode", "op", "command"):
        v = str(args.get(key) or "").lower().strip()
        if v:
            return v in _LOOK_ACTIONS
    return bool(_LOOK_NAME.search(name or ""))


def guard(name: str, args: dict, said: str) -> str:
    """For every tool call: '' when it may run; NOT EXECUTED when the user's words were a status question,
    a how-to question or a hypothetical and the tool would change something."""
    if not said or is_read_only(name, args):
        return ""
    if forbids(said, name, args):
        return "NOT EXECUTED: the user said NOT to do this. Say in two or three words that you leave it, and do not call it again for this."
    k = kind(said)
    if k in ("status", "how", "hypothetical"):
        return not_a_command(said)
    # a plain question that is not a polite request ("bu kaç para?", "neden çalışmıyor?")
    # never changes anything either
    if k == "chat" and _is_question(said) and not _POLITE.search(_norm(said)):
        return not_a_command(said)
    # told, not asked for: nothing is deleted, sent, bought or switched off because of it
    if cannot_undo(name, args) and is_statement(said):
        return not_a_command(said)
    return ""


def cannot_undo(name: str, args: dict | None) -> bool:
    return bool(_CANNOT_UNDO.search(f"{name} {' '.join(str(v) for k, v in (args or {}).items() if k in ('action', 'mode', 'op', 'command'))}"))


_CANNOT_UNDO = re.compile(r"(delete|remove|uninstall|erase|format|clear|send|post|publish|share|buy|order|pay|shutdown|restart|"
                          r"sleep|lock|cancel|install|message|email|call|sil|gonder|kapat)", re.I)


def _is_question(text: str) -> bool:
    t = _norm(text)
    return t.endswith("?") or re.search(_Q_PARTICLE + r"\s*\??$", t) is not None
