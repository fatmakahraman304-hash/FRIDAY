
import json
from core import trials
for names in (("phone_line",), ("phone_panels","phone_jobs","phone_measure","phone_line"), ()):
    open(r"C:\\tani.log","w").close()
    got=trials.run(names); print("==",names, got.get("phone_line"), got.get("*"),flush=True)
    rows=open(r"C:\\tani.log",encoding="utf-8").read().splitlines()
    n=0
    for r in rows:
        if "eye" in r:
            n+=1
            if n%8!=1: continue
        if "hello" in r: continue
        print(r[:250],flush=True)
