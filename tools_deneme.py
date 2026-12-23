import subprocess,sys,time,ctypes,os
sys.path.insert(0,".")
from tests.test_demonstration import APP
from core import demonstration as d, screenview as sv
app=subprocess.Popen([sys.executable,"-c",APP],stdout=subprocess.PIPE,text=True)
r=[int(v) for v in app.stdout.readline().split()]; print(r); time.sleep(1); u=ctypes.windll.user32
x,y=(r[0]+r[2])//2,(r[1]+r[3])//2
print("setcursor",u.SetCursorPos(x,y))
with d.Eyes() as e:
    print("pointer",e.pointer(),(x,y)); print("window",e.window(), "kendi pid", os.getpid(), "app", app.pid)
    u.mouse_event(2,0,0,0,0); time.sleep(.05); print("down?",e.down(1)); 
    try: print("at",{k:v for k,v in e.at(x,y).items() if k!="again"})
    except Exception as ex: print("at HATA",repr(ex))
    u.mouse_event(4,0,0,0,0); time.sleep(.5); print("up",e.down(1),"window",e.window())
    try: print("focus",{k:v for k,v in e.focused().items() if k!="again"})
    except Exception as ex: print("focus HATA",repr(ex))
    b=((r[4]+r[6])//2,(r[5]+r[7])//2)
    try: print("btn",{k:v for k,v in e.at(*b).items() if k!="again"})
    except Exception as ex: print("btn HATA",repr(ex))
app.kill()
