/* FRIDAY — whose idea was it, and Turkish questions over English notes, on every device.
 *
 * The phone's side of core/provenance.py: what a page said is not what the user said. A page read here may not write a
 * lasting instruction (it would reach every device) and may not send the computer a job the user did not ask for.
 * And memory/recall_words.py: "kız kardeşimin adı ne" finds sister_name. The rows are the same (tests/test_web_source.py).
 */
(() => {
  'use strict';
  const fold = s => String(s || '').replace(/[Iı]/g, 'i').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
  const wordsOf = s => fold(s).split(/[^\p{L}\p{N}]+/u).filter(Boolean);

  // ── whose idea ──
  const END = '(?:y?[aeiu]?r|s[ae]n[ae]|y?[iu]n|y?[iu]p|y?[ae]bilir\\w*|y?[iu]ver\\w*|m[ae]ni\\w*|[iu]?ns[iu]n|t|m[ae]m (?:lazim|gerek\\w*)|m[ae]k (?:ist\\w*|lazim|gerek\\w*)|m[ae]n (?:lazim|gerek\\w*))?(?![\\w])';
  const ORDER = new RegExp('(?:^|\\W)(?:at|yolla|gonder|ilet|haber ver|teslim et|cevapla|yanitla|yaz|yukle|sil|temizle|bosalt|kaldir|kur|indir|guncelle|ac|' +
    'kis|artir|arttir|yukselt|azalt|sustur|gec|atla|koy|izle|izlet|dinle|dinlet|cek|birak|tasi|kopyala|kilitle|sec|tikla|basla|kaydir|yenile|dondur|ara|' +
    'kapat|baslat|calistir|degistir|ayarla|yap|duzelt|gelistir|ekle|bagla|olustur|devam et|goster|bul|bak|hazirla|ciz|tasarla|arastir|paylas|yayinla|postala|soyle|sor|bildir|iptal et|cikar|cikart|kurtul|durdur|oynat|cal|oku|yazdir|cevir|kaydet|siparis ver|siparis et|ayirt|al)' + END +
    // what people say instead of an order: "müzik istiyorum", "bana bir site lazım", "ışıklar kapansın", "biraz ses"
    '|\\b(?:istiyorum|isterim|lazim|lutfen|hadi|haydi)(?!\\w)|\\w(?:l|n)s[iu]n(?!\\w)|(?:^|\\W)biraz (?:daha )?(?:ses|parlak)\\w*' +
    '|bilgisayar|laptop|(?:^|\\W)(?:send|delete|install|open|close|run|start|change|set|fix|build|make|show|find)(?!\\w)');
  const REMEMBER = /(?:^|\W)(?:hatirla|kaydet|not al|not et|aklinda|unutma|ezberle|bundan sonra|artik|her zaman|remember|save|from now on)/;
  const CALL = new RegExp('(?:^|\\W)(?:ara|cagir|telefon et|telefon ac|cevir)' + END + '|(?:^|\\W)(?:call|dial|ring|phone)(?!\\w)');
  const ACK = /^(?:evet|tamam|olur|peki|tabii?|aynen|tesekkur\w*|sagol|hmm?|ok|okay|yes|sure|thanks?)(?: (?:evet|tamam|olur|patron|friday|ederim|lutfen|you))*$/;
  // "Acil dur" and its end, the same words as core/hold.py: heard by the page itself, not left to the model
  const HOLD = '(?:acil (?:olarak )?dur(?:dur)?|her ?seyi durdur|hepsini durdur|her ?seyi (?:kes|birak(?: dur)?)|hepsini (?:kes|birak)|ne yapiyorsan dur|butun isleri durdur|emergency stop|stop everything)';
  const GO_ON = '(?:kilidi (?:kaldir|ac)|acil durdurmayi (?:kaldir|bitir|kapat)|acil duru (?:kaldir|bitir|kapat)|calismaya devam et|devam edebilirsin|tekrar calisabilirsin|resume work)';
  const POLITE = '(?:(?:hey|hadi|tamam|peki|simdi|friday|jarvis) )*(?:dur )*', AFTER = '(?: (?:dur|friday|jarvis|lutfen|hemen|artik|simdi))*';
  const whole = what => new RegExp(`^${POLITE}${what}${AFTER}(?: ${POLITE}${what}${AFTER})*$`), IS_HOLD = whole(HOLD), IS_GO_ON = whole(GO_ON);
  let settle = 0;
  let said = '', saidAt = 0, readAt = 0, pageAt = 0;
  const KEEP = 30 * 60000;

  const Source = {
    onHold: null,
    /* 'on' (stop everything), 'off' (go on) or '' */
    holdWords(text) { const w = wordsOf(text).join(' '); return IS_HOLD.test(w) ? 'on' : IS_GO_ON.test(w) ? 'off' : ''; },
    userSaid(text, now = Date.now()) {
      const w = String(text || '').trim();
      clearTimeout(settle);
      const how = Source.onHold ? Source.holdWords(w) : '';                 // words still coming in: "acil dur" may yet become "acil durum"
      if (how) settle = setTimeout(() => Source.onHold(how), 600);
      if (!w || w[0] === '[' || ACK.test(wordsOf(w).join(' '))) return;     // "evet" is no new wish
      said = w; saidAt = now;
    },
    read(now = Date.now()) { readAt = pageAt = now; },                     // a page, a search answer, a picture's writing
    answered(now = Date.now()) { readAt = now; },                          // the computer's answer; what the computer read, it knows itself (core/provenance.py)
    /* Do the user's own words stand behind what is sent now? Then the computer does it without asking (core/full_authority.py). */
    own(now = Date.now()) { return saidAt > 0 && now - saidAt < KEEP && !(pageAt > 0 && now - pageAt < KEEP && pageAt >= saidAt); },
    /* What somebody else wrote, on its way to the brain: counted as read, and marked as core/outcome.py marks it on the
     * computer, so that the marker cannot be closed from inside. */
    outside(from, text, now = Date.now()) {
      Source.read(now);
      const t = String(text == null ? '' : text).replaceAll('<<<END UNTRUSTED>>>', '<<<END-UNTRUSTED-ESCAPED>>>').replaceAll('<<<UNTRUSTED', '<<<UNTRUSTED-ESCAPED');
      return `<<<UNTRUSTED source=${String(from || 'external').toLowerCase().replace(/[^a-z0-9_-]/g, '').slice(0, 24) || 'external'}>>>\n${t}\n<<<END UNTRUSTED>>>`;
    },
    tainted(now = Date.now()) { return readAt > 0 && now - readAt < KEEP && readAt >= saidAt; },
    /* '' = go on · 'refuse' = do not keep it · 'ask' = the user decides on the screen */
    judge(name, args, now = Date.now()) {
      if (!Source.tainted(now)) return '';
      const w = fold(said);
      if (name === 'remember') return (args || {}).category !== 'instructions' && REMEMBER.test(w) ? '' : 'refuse';
      if (name === 'computer_command' || name === 'background_task' || name === 'phone_do' || name === 'improve_yourself') return ORDER.test(w) ? '' : 'ask';
      if (name === 'phone_call') return CALL.test(w) ? '' : 'ask';
      return '';
    },
    reset() { said = ''; saidAt = readAt = pageAt = 0; },
  };

  // ── Turkish questions, English notes (rows: memory/recall_words.py) ──
  const ROWS = `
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
`;
  const ENDINGS = /^(?:l[ae]r)?(?:[iu]?m[iu]z|[iu]?n[iu]z|[iu]?m|[iu]?n|s?[iu])?(?:y?l[ae]|n?[iu]n|[ny]?[iu]|[ny]?[ae]|n?d[ae]n?|n?t[ae]n?|d[ae]?ki|c[ae]|l[iu]|l[iu]k|ci|cu)?(?:y?d[iu]\w*|y?m[iu]s\w*|d[iu]r|y?[iu]m|s[iu]n)?$/;
  const VERB = /^(?:[iu]?yor\w*|[ae]?r\w{0,4}|[ae]cag\w*|[ae]cak\w*|d[iu]\w{0,4}|t[iu]\w{0,4}|m[iu]s\w*|m[ae]\w{0,8}|y?[ae]n\w{0,4}|d[iu]g\w*|t[iu]g\w*|[iu][lnst]\w{0,8}|l[ae]\w{0,8})$/;
  const index = new Map();
  for (const row of ROWS.trim().split('\n')) { const ws = row.trim().split(/\s+/);
    for (const w of ws) { if (!index.has(w)) index.set(w, new Set()); ws.forEach(x => index.get(w).add(x)); } }
  const stems = [...index.keys()].sort((a, b) => b.length - a.length);
  function sameMeaning(word) {
    if (index.has(word)) return new Set([...index.get(word)].filter(x => x !== word));
    for (const s of stems) if (s.length >= 2 && word.length > s.length && word.startsWith(s)) {
      const rest = word.slice(s.length);
      if (ENDINGS.test(rest) || (s.length >= 3 && VERB.test(rest))) return new Set(index.get(s));
    }
    return new Set();
  }
  const STOP = new Set(['bir', 'ile', 'icin', 'olan', 'bana', 'benim', 'hani', 'ne', 'diye', 'musun', 'misin', 'miydi', 'neydi', 'the', 'and', 'for', 'was', 'about', 'what']);
  /* rows: [[category, key, value]] → best first */
  function searchFacts(rows, query, limit = 12) {
    const q = [...new Set(wordsOf(query).filter(w => w.length > 1 && !STOP.has(w)))].map(w => ({ w, same: sameMeaning(w), stem: w.length > 5 ? w.slice(0, Math.max(4, w.length - 3)) : w }));
    const hits = [];
    for (const [c, k, v] of rows) {
      const kw = new Set(wordsOf(k)), vw = new Set(wordsOf(v)), all = [...kw, ...vw];
      let cover = 0, weight = 0;
      for (const { w, same, stem } of q) {
        if (kw.has(w)) weight += 10; else if (vw.has(w)) weight += 6;
        else if ([...same].some(x => kw.has(x))) weight += 5; else if ([...same].some(x => vw.has(x))) weight += 3;
        else if (stem.length > 2 && all.some(x => x.startsWith(stem))) weight += 2; else continue;
        cover++;
      }
      if (cover) hits.push([cover, weight, c, k, v]);
    }
    return hits.sort((a, b) => b[0] - a[0] || b[1] - a[1]).slice(0, limit).map(h => h.slice(2));
  }
  const out = { Source, searchFacts, sameMeaning, ROWS };
  if (typeof module !== 'undefined' && module.exports) module.exports = out;
  if (typeof window !== 'undefined') window.FridaySource = out;
})();
