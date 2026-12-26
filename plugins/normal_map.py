"""The globe by voice: places, routes, earthquakes, aircraft."""
import json
import math
import os
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PLUGIN = {
    'name': 'normal_map',
    'description': (
        "FRIDAY's own globe (Dünya): show places, the way between two places with its length and time, earthquakes, aircraft and fires on it. "
        "route: 'Mağusa'dan Lefkoşa ne kadar', 'kaç saat sürer', 'yol tarifi' → origin and destination (ask for the missing one; never guess the start from the IP), "
        "way=car|foot|bike; it answers with kilometres and hours. 'Lefkoşa'ya uğrayıp Girne'ye' → stops; 'saat 10'da orada olayım, kaçta çıkayım' → arrive; 'yakıt ne tutar' → litres_100 and fuel_price as the user says them. "
        "near: 'Mağusa'da eczane', 'şantiyenin yakınında nalbur, benzinci, ATM' → what, place. ground: 'arsanın rakımı', 'arazi ne tarafa eğimli' → place. quakes: 'son depremler', 'Kıbrıs'ta deprem oldu mu' (place optional). "
        "planes: 'üstümüzden hangi uçaklar geçiyor', 'uçakları göster' (place optional). events: fires, storms, volcanoes. "
        "place: show a city, address or landmark, or a place saved on the phone (araba, şantiye). open / close the globe; clear: take the layers and the route off."),
    'parameters': {'type': 'OBJECT', 'properties': {
        'action': {'type': 'STRING', 'enum': ['open', 'close', 'place', 'route', 'quakes', 'planes', 'events', 'near', 'ground', 'clear']},
        'origin': {'type': 'STRING', 'description': 'route: start place, with the country when known'},
        'destination': {'type': 'STRING', 'description': 'route: where to'},
        'way': {'type': 'STRING', 'description': 'route: car (default) | foot | bike'},
        'stops': {'type': 'STRING', 'description': 'route: places on the way, in order, separated by ;'},
        'arrive': {'type': 'STRING', 'description': 'route: HH:MM to be there'},
        'litres_100': {'type': 'NUMBER', 'description': 'route: litres per 100 km (default 7)'},
        'fuel_price': {'type': 'NUMBER', 'description': 'route: price of a litre, only when the user says it'},
        'what': {'type': 'STRING', 'description': 'near: eczane, benzin, market, nalbur, ATM, hastane, otopark, kafe …'},
        'place': {'type': 'STRING', 'description': 'Place or full address, with city or country if known.'},
    }}}
_lock = threading.Lock()
_cache = {}
_CACHE_LIMIT = 128
_CACHE_SECONDS = 900
_last_request = 0.0


def map_command_for_text(text):
    text = " ".join(text.replace("İ", "i").casefold().split()).rstrip(".!?")
    text = re.sub(r"^(?:friday)[, ]+", "", text)
    match = re.fullmatch(r"(?:dünya haritası(?:nı)?|haritayı|harita|dünyayı|dünya görünümü(?:nü)?) (aç|göster|kapat)", text)
    return match[1] != "kapat" if match else None


def search(place):
    global _last_request
    with _lock:
        key = " ".join(place.strip().casefold().split())
        cached = _cache.get(key)
        if cached and time.monotonic() - cached[0] < _CACHE_SECONDS:
            return [dict(item) for item in cached[1]]
        _cache.pop(key, None)
        time.sleep(max(0, 1.1 - (time.monotonic() - _last_request)))
        _last_request = time.monotonic()
        endpoint = (os.environ.get('FRIDAY_GEOCODER_URL') or 'https://nominatim.openstreetmap.org/search')
        request = Request(endpoint + '?' + urlencode({'q':place, 'format':'jsonv2', 'limit':5, 'accept-language':'tr'}),
            headers={'User-Agent':'FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)'})
        with urlopen(request, timeout=12) as response:
            values = json.loads(response.read(200000))
        if not isinstance(values, list):
            raise ValueError('Yer arama servisi geçersiz yanıt döndürdü.')
        results = []
        for item in values[:5]:
            if not isinstance(item, dict) or not isinstance(item.get('display_name'), str):
                continue
            try:
                lat, lon = float(item['lat']), float(item['lon'])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            kind = item.get('addresstype', '')
            zoom = 5 if kind == 'country' else 10 if kind in {'state','province'} else 12 if kind in {'city','town','village'} else 16
            results.append({'name':str(item['display_name']), 'lat':lat, 'lon':lon, 'zoom':zoom})
        if results:
            if len(_cache) >= _CACHE_LIMIT:
                _cache.pop(next(iter(_cache)))
            _cache[key] = (time.monotonic(), results)
        return [dict(item) for item in results]


def saved_place(name):
    """A place the user saved by name on the phone ("arabayı buraya park ettim" → notes "konum: araba"), as a search result."""
    from memory.memory_manager import load_memory
    fold = lambda t: ' '.join(str(t).translate(str.maketrans('Iİ', 'ıi')).casefold().replace('benim ', '').split())  # noqa: E731
    asked = fold(name)
    for key, entry in ((load_memory() or {}).get('notes') or {}).items():
        if not str(key).startswith('konum: '):
            continue
        known = fold(str(key)[7:])
        extra = len(asked) - len(known)                  # "arabam", "şantiyeye": the name with an ending
        if not known or not (asked == known or (asked.startswith(known) and ' ' not in asked[len(known):] and extra <= (3 if len(known) > 3 else 2))):
            continue
        match = re.match(r'\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)', str(entry.get('value', '') if isinstance(entry, dict) else entry))
        if match and abs(float(match[1])) <= 90 and abs(float(match[2])) <= 180:
            return [{'name': str(key)[7:], 'lat': float(match[1]), 'lon': float(match[2]), 'zoom': 17}]
    return []


def find(place):
    return saved_place(place) or search(place)


HOME = {'name': 'Kıbrıs', 'lat': 35.17, 'lon': 33.36, 'zoom': 8}


def _live(action, parameters, player):
    """Earthquakes, aircraft and events: switched on on the globe and told in words."""
    from core import world_live as live
    asked = str(parameters.get('place') or '').strip()
    spot = None
    if asked:
        found = find(asked)
        if not found:
            return f"'{asked}' haritada bulunamadı; ülkeyi de söyle."
        spot = found[0]
    show = getattr(player, 'show_world_layer', None)
    if action == 'quakes':
        rows = live.quakes()
        if spot:
            rows = live.near(rows, spot['lat'], spot['lon'], 500)
        said = live.quakes_told(rows, spot['name'].split(',')[0] if spot else '')
    elif action == 'planes':
        spot = spot or HOME
        said = live.planes_told(live.near(live.planes(spot['lat'], spot['lon']), spot['lat'], spot['lon'], 460), spot['name'].split(',')[0])
    else:
        rows = live.events()
        if spot:
            rows = live.near(rows, spot['lat'], spot['lon'], 1500)
        kinds = {}
        for r in rows:
            kinds[r['lines'][0]] = kinds.get(r['lines'][0], 0) + 1
        said = ('Şu an süren: ' + ', '.join(f'{n} {k.lower()}' for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])[:5]) + '.') if rows else 'Orada süren bir doğa olayı görünmüyor.'
    if callable(show):
        show(action, spot)
        said += '\nDünya ekranında da gösterildi. Kısaca söyle, listeyi okuma.'
    return said


def _around(action, parameters, player):
    from core import places
    asked = str(parameters.get('place') or '').strip()
    kind = places.kind_of(str(parameters.get('what') or '')) if action == 'near' else ''
    if action == 'near' and not kind:
        return 'Neyi arayayım? Örneğin: ' + ', '.join(v[0] for v in list(places.KINDS.values())[:14]) + '.'
    if not asked:
        from core.open_data import home_city
        asked = home_city() if action == 'near' else ''
        if not asked:
            return 'status=ask Neresinin çevresi? Bir adres, semt ya da kayıtlı yer söyle; konumu tahmin etme.'
    found = find(asked)
    if not found:
        return f"'{asked}' haritada bulunamadı; şehri de söyle."
    spot = found[0]
    name = spot['name'].split(',')[0]
    if action == 'ground':
        if callable(getattr(player, 'show_map_places', None)):
            player.show_map_places([spot])
        return places.ground_told(places.ground(spot['lat'], spot['lon']), name)
    from core import outcome
    rows = places.nearby(kind, spot['lat'], spot['lon'])
    show = getattr(player, 'show_world_layer', None)
    if rows and callable(show):
        show('found', {**spot, 'lat': rows[0]['lat'], 'lon': rows[0]['lon']})
    return outcome.untrusted('map', places.told(kind, rows, name)) if rows else places.told(kind, rows, name)


def run(parameters, player=None, session_memory=None):
    parameters = parameters or {}
    action = str(parameters.get('action') or '').strip().lower()
    if action == 'route' or (parameters.get('origin') and parameters.get('destination')):
        from plugins import _map_route
        return _map_route.start(parameters, player)
    if action in ('open', 'close', 'clear'):
        show = getattr(player, 'show_world_map', None)
        if not callable(show):
            return 'Dünya için FRIDAY arayüzü açık olmalı.'
        if action == 'clear':
            player.show_world_layer('clear', None)
            return 'Haritayı temizledim.'
        show(action == 'open')
        return 'Dünya açılıyor.' if action == 'open' else 'Dünya kapatılıyor.'
    if action in ('quakes', 'planes', 'events', 'near', 'ground'):
        try:
            return (_around if action in ('near', 'ground') else _live)(action, parameters, player)
        except Exception as exc:
            return f'status=failed Canlı veriye ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene.'
    place = str(parameters.get('place') or '').strip()
    if not place or len(place) > 500:
        return 'Haritada açılacak yerin adını söyle.'
    if not callable(getattr(player, 'show_map_places', None)):
        return 'Dünya için FRIDAY arayüzü açık olmalı.'
    try:
        results = find(place)
    except Exception as exc:
        return f'status=failed Yer arama servisine ulaşılamadı ({type(exc).__name__}). Birazdan yeniden dene.'
    if not results:
        return f"'{place}' bulunamadı; şehri ya da ülkeyi de söyle."
    player.show_map_places(results[:1])
    others = [r['name'] for r in results[1:3]]
    return f"{results[0]['name']} dünya ekranında açıldı." + (f" Aynı adla başka yerler de var: {'; '.join(others)}. Yanlışsa hangisi olduğunu sor." if others else '')
