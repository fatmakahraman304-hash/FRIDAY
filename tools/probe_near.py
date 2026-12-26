import json,urllib.request,urllib.parse,ssl,time
UA={"User-Agent":"FridayPersonalMap/1.0 (https://github.com/fatmakahraman304-hash/FRIDAY)","Origin":"https://fatmakahraman304-hash.github.io"}
def go(name,url,data=None):
    t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request(url,data=data,headers=UA),timeout=25); b=r.read()
        j=json.loads(b); n=len(j.get('elements',[])) if isinstance(j,dict) else len(j)
        print('PROBE',name,'ok',round(time.time()-t,1),n,r.headers.get('Access-Control-Allow-Origin'),str(j if not isinstance(j,dict) else j.get('elements'))[:260],flush=True)
    except Exception as e: print('PROBE',name,type(e).__name__,str(e)[:120],round(time.time()-t,1),flush=True)
q='[out:json][timeout:20];(nwr[amenity="pharmacy"](around:3000,35.12,33.94););out center tags 50;'
for s in ("https://overpass-api.de","https://lz4.overpass-api.de","https://z.overpass-api.de","https://overpass.kumi.systems","https://overpass.private.coffee","https://maps.mail.ru/osm/tools/overpass","https://overpass.osm.jp"):
    go(s,s+"/api/interpreter",urllib.parse.urlencode({"data":q}).encode())
N="https://nominatim.openstreetmap.org/search?format=jsonv2&extratags=1&namedetails=0&limit=20&bounded=1&viewbox=33.90,35.16,33.98,35.08&"
for x in ("q=[amenity=pharmacy]","amenity=pharmacy","q=pharmacy","q=[shop=hardware]","q=hardware","layer=poi&amenity=pharmacy"):
    go("nominatim "+x,N+x); time.sleep(1.2)
go("photon","https://photon.komoot.io/api/?q=pharmacy&lat=35.12&lon=33.94&limit=10&osm_tag=amenity:pharmacy")
go("photon rev","https://photon.komoot.io/reverse?lat=35.12&lon=33.94&radius=3&limit=10&osm_tag=amenity:pharmacy")
go("photon hw","https://photon.komoot.io/reverse?lat=35.18&lon=33.36&radius=5&limit=10&osm_tag=shop:hardware")
