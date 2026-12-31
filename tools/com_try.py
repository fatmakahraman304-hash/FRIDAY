import ctypes, faulthandler, sys, threading, time
f = open("dump.log", "w"); faulthandler.enable(file=f, all_threads=sys.argv[1] == "hepsi")
end = time.monotonic() + 40
def deep(n):
    if n: return deep(n - 1)
    return sum(range(5))
def busy():
    while time.monotonic() < end:
        for n in range(30): deep(n)
def born():
    while time.monotonic() < end:
        t = threading.Thread(target=deep, args=(20,)); t.start(); t.join()
k = ctypes.windll.kernel32; n = [0]
def harmless():
    while time.monotonic() < end:
        try: k.RaiseException(0x80040155, 0, 0, None)
        except OSError: n[0] += 1
ts = [threading.Thread(target=x) for x in (busy, busy, born, born, harmless)]
[t.start() for t in ts]; [t.join() for t in ts]
print(sys.argv[1], "zararsız hata:", n[0], "bitti")
