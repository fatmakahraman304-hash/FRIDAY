"""Turkish questions, English notes.

What FRIDAY remembers is written in English (the session's own rule, so every model reads it the same way), and its
owner asks in Turkish: "kız kardeşimin adı ne" shares no letter with `sister_name`. This is the small dictionary
between them: rows of words that mean the same thing in a person's life. No model, no download, nothing to wait for.

A Turkish word is a stem; its endings are recognised by shape ("kardeş" + "imin"). A stem that softens is written twice
("renk reng"). A row is only used for searching — it never changes what is stored.
"""
from __future__ import annotations

import re
from functools import lru_cache

_ROWS = """
kardes sister brother sibling
abla sister
abi agabey brother
anne mother mom
baba father dad
ebeveyn parent
es karim kocam wife husband spouse partner
sevgili nisanli girlfriend boyfriend partner fiance fiancee
cocuk cocug child children kid son daughter
ogul oglu son
kiz daughter girl
dede grandfather
nine anneanne babaanne grandmother
amca dayi enist uncle
teyze hala yenge aunt
kuzen yegen cousin nephew niece
aile family
akraba relative family
arkadas dost friend
komsu neighbour neighbor
hoca ogretmen profesor danisman teacher professor instructor tutor advisor
patron mudur boss manager
musteri client customer
meslektas colleague coworker
ad isim ism name called
soyad surname lastname
dogum dogdu dogdug birth birthday born
yas age
sehir memleket city town hometown
ulke country
yasa otur live lives home city address
ev konut home house address apartment
adres address
daire apartment flat
kat floor floors storey storeys
oda room rooms
meslek meslegi job profession occupation work
is calis job work works occupation
okul school university
universite universitesi university college
ders lesson class course
sinav exam test
odev homework assignment
sinif class grade
tez thesis dissertation
dil language languages
sev favorite favourite likes loves preferred
tercih preference prefers preferred
nefret hate hates dislikes
yemek yemeg ye food dish meal eats
tatli dessert sweet
meyve fruit
icecek icecegi ic drink drinks
kahve coffee
cay tea
su water
renk reng color colour
muzik muzig sarki dinle music song songs listens
film sinema movie film cinema
dizi series show
kitap kitab oku book books reads reading studies
yazar author writer
oyun game games
spor sport sports exercise gym
antrenman workout training gym
yuz swim swims swimming
kos run runs running
hobi hobby hobbies
seyahat gezi tatil yolculug git travel trip vacation visit holiday
ucak ucag ucus plane flight
araba otomobil arac car vehicle
bisiklet bicycle bike
telefon phone mobile
bilgisayar laptop computer pc
kamera fotograf makine camera photo
saat o'clock time hour watch
uyan kalk wake wakes gets up
uyu uyku yat sleep sleeps bed bedtime
sabah morning
aksam gece evening night
gun day
hafta week weekly
ay month
yil sene year
toplanti gorusme meeting
randevu appointment
kedi cat
kopek kopeg dog
hayvan pet animal
proje project projects
yarisma competition contest
muze museum
bina yapi building
bahce garden courtyard yard
avlu courtyard
havuz pool
teslim deadline due submission
butce budget
fiyat price cost
harclig allowance
al satinal buy buying
iste istek istiyor want wants wish wishes
hediye gift present
beden numara size
ayakkabi shoe shoes
giysi kiyafet clothes clothing
alerji alerjik allergy allergic
ilac medicine medication
doktor doctor
tasarim design designs
cizim ciz drawing draws
hava weather
deniz sea
kuzey north
guney south
dogu east
bati west
parsel arsa plot land parcel
cephe facade
kolon sutun column columns
kiris beam beams
doseme slab
cati roof
merdiven stairs staircase
duvar wall walls
pencere window windows
kapi door doors
malzeme material materials
ahsap timber wood wooden
beton concrete
celik steel
tugla brick
juri jury
maket model
cekme setback
bodrum basement
asansor elevator lift
otopark garaj parking garage
mutfak mutfag kitchen
banyo bathroom
santiye construction
ruhsat permit
muhendis engineer
muteahhit yuklenici contractor
"""

_ENDINGS = re.compile(
    r"(?:l[ae]r)?(?:[iu]?m[iu]z|[iu]?n[iu]z|[iu]?m|[iu]?n|s?[iu])?(?:y?l[ae]|n?[iu]n|[ny]?[iu]|[ny]?[ae]|n?d[ae]n?|n?t[ae]n?|d[ae]?ki|c[ae]|l[iu]|l[iu]k|ci|cu)?"
    r"(?:y?d[iu]\w*|y?m[iu]s\w*|d[iu]r|y?[iu]m|s[iu]n)?$")
_VERB = re.compile(r"(?:[iu]?yor\w*|[ae]?r\w{0,4}|[ae]cag\w*|[ae]cak\w*|d[iu]\w{0,4}|t[iu]\w{0,4}|m[iu]s\w*|m[ae]\w{0,8}|"
                   r"y?[ae]n\w{0,4}|d[iu]g\w*|t[iu]g\w*|[iu][lnst]\w{0,8}|l[ae]\w{0,8})$")


@lru_cache(maxsize=1)
def _table() -> tuple:
    rows = [frozenset(row.split()) for row in _ROWS.strip().splitlines()]
    index: dict[str, set[str]] = {}
    for row in rows:
        for word in row:
            index.setdefault(word, set()).update(row)
    return index, tuple(sorted(index, key=len, reverse=True))


@lru_cache(maxsize=2048)
def same_meaning(word: str) -> frozenset[str]:
    """Words that mean what this (folded) word means, without the word itself. Empty when it is not known."""
    index, stems = _table()
    if word in index:
        return frozenset(index[word] - {word})
    for stem in stems:                                     # the longest stem that leaves a real ending
        if len(stem) >= 2 and word.startswith(stem) and len(word) > len(stem):
            rest = word[len(stem):]
            if _ENDINGS.match(rest) or (len(stem) >= 3 and _VERB.match(rest)):
                return frozenset(index[stem])
    return frozenset()
