import faulthandler, sys, threading, time, ctypes, subprocess
faulthandler.enable()
sys.path.insert(0, ".")
mode = sys.argv[1]
subprocess.Popen(["notepad.exe"]); time.sleep(4)
from core import screenview, skydive_card
u = ctypes.windll.user32
hs = [h for h in (u.FindWindowW("Notepad", None), u.FindWindowW("Shell_TrayWnd", None), u.GetDesktopWindow()) if h]
bad, good = {}, [0]
def look(n=1):
    for _ in range(n):
        for h in hs:
            try:
                r = screenview._scan_at_once(h, 1.0, time.monotonic() + 5); good[0] += bool(r)
            except Exception as e:
                k = type(e).__name__ + str(e)[:60]; bad[k] = bad.get(k, 0) + 1
def card(n=1):
    for _ in range(n):
        try: skydive_card._windows(); good[0] += 1
        except Exception as e:
            k = "card " + type(e).__name__ + str(e)[:60]; bad[k] = bad.get(k, 0) + 1
def run(*fs):
    ts = [threading.Thread(target=f) for f in fs]; [t.start() for t in ts]; [t.join(60) for t in ts]
end = time.monotonic() + 60
i = 0
while time.monotonic() < end:
    i += 1
    if mode == "scan": run(look)
    elif mode == "card": run(card)
    elif mode == "many": run(look, look, card, look)
    elif mode == "main": run(look); look()
    elif mode == "cardscan": run(card); run(look)
print(mode, "tur", i, "iyi", good[0], "hata", bad, flush=True)
