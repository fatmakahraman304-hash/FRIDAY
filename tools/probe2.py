import time
from ddgs import DDGS
for q,reg in (("KKTC imar yönetmeliği merdiven genişliği","tr-tr"),("gazbeton 20 cm fiyat 2026","tr-tr"),("steel beam span table","wt-wt")):
    for b in ("duckduckgo","brave","bing","google","mojeek","yahoo","yandex","startpage","mullvad_google","mullvad_brave","wikipedia","grokipedia","auto"):
        t=time.time()
        try:
            r=DDGS(timeout=8).text(q,region=reg,max_results=8,backend=b); print("PROBE",reg,b,round(time.time()-t,1),len(r),[x["href"][:60] for x in r[:3]],flush=True)
        except Exception as e: print("PROBE",reg,b,round(time.time()-t,1),type(e).__name__,str(e)[:90],flush=True)
