import os, subprocess, sys, time
import ctypes
from ctypes import wintypes as w
class LUID(ctypes.Structure): _fields_=[("low",w.DWORD),("high",ctypes.c_long)]
class DESC1(ctypes.Structure): _fields_=[("name",ctypes.c_wchar*128),("vendor",w.UINT),("device",w.UINT),("sub",w.UINT),("rev",w.UINT),("a",ctypes.c_size_t),("b",ctypes.c_size_t),("c",ctypes.c_size_t),("luid",LUID),("flags",w.UINT)]
def adapters():
    iid=(ctypes.c_ubyte*16)(*bytes.fromhex("78ae0a770ff22b4dba6f"[:0]) ) if 0 else None
    import uuid
    iid=(ctypes.c_ubyte*16).from_buffer_copy(uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le)
    f=ctypes.c_void_p(); hr=ctypes.windll.dxgi.CreateDXGIFactory1(ctypes.byref(iid),ctypes.byref(f)); out=[]
    call=lambda o,i,*t: ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,*t)(ctypes.cast(ctypes.cast(o,ctypes.POINTER(ctypes.c_void_p))[0],ctypes.POINTER(ctypes.c_void_p))[i])
    i=0
    while True:
        a=ctypes.c_void_p()
        if call(f,12,w.UINT,ctypes.POINTER(ctypes.c_void_p))(f,i,ctypes.byref(a)): return out
        d=DESC1(); call(a,10,ctypes.POINTER(DESC1))(a,ctypes.byref(d)); out.append((i,d.name,hex(d.vendor),hex(d.device),d.luid.high,d.luid.low,d.flags)); i+=1
KEEP=[]
def hook(dll,name,proto,make):
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.GetProcAddress.restype=ctypes.c_void_p; k.GetProcAddress.argtypes=[ctypes.c_void_p,ctypes.c_char_p]
    k.VirtualAlloc.restype=ctypes.c_void_p; k.VirtualAlloc.argtypes=[ctypes.c_void_p,ctypes.c_size_t,w.DWORD,w.DWORD]
    k.VirtualProtect.argtypes=[ctypes.c_void_p,ctypes.c_size_t,w.DWORD,ctypes.POINTER(w.DWORD)]
    lib=ctypes.WinDLL(dll); base=lib._handle; real=proto(k.GetProcAddress(base,name.encode()))
    rd=lambda a,t=ctypes.c_uint32: t.from_address(a).value
    pe=base+rd(base+0x3c); ex=base+rd(pe+24+112); n=rd(ex+24); fn,nm,od=(base+rd(ex+o) for o in (28,32,36))
    for i in range(n):
        if ctypes.string_at(base+rd(nm+4*i))==name.encode(): slot=fn+4*rd(od+2*i,ctypes.c_uint16); break
    cb=proto(make(real)); KEEP.append((cb,real,lib))
    at=base+0x1000000
    while not (t:=k.VirtualAlloc(at,4096,0x3000,0x40)): at+=0x10000
    code=b"\x48\xb8"+ctypes.cast(cb,ctypes.c_void_p).value.to_bytes(8,"little")+b"\xff\xe0"; ctypes.memmove(t,code,len(code))
    o=w.DWORD(); k.VirtualProtect(slot,4,4,ctypes.byref(o)); ctypes.c_uint32.from_address(slot).value=t-base; k.VirtualProtect(slot,4,o.value,ctypes.byref(o))
def who(a):
    if not a: return "varsayilan"
    d=DESC1(); a=ctypes.c_void_p(a)
    ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(DESC1))(ctypes.cast(ctypes.cast(a,ctypes.POINTER(ctypes.c_void_p))[0],ctypes.POINTER(ctypes.c_void_p))[8])(a,ctypes.byref(d))
    return "luid %d"%d.luid.low
V=ctypes.c_void_p
def watch():
    P=ctypes.WINFUNCTYPE(ctypes.c_long,V,ctypes.c_int,V,w.UINT,V,w.UINT,w.UINT,V,V,V)
    def make(real):
        def f(a,t,*r):
            hr=real(a,t,*r); print("    D3D11 aygiti: kart",who(a),"tur",{0:"KART",1:"HARDWARE",5:"WARP"}.get(t,t),"sonuc",hex(hr&0xffffffff),flush=True); return hr
        return f
    hook("d3d11.dll","D3D11CreateDevice",P,make)
    Q=ctypes.WINFUNCTYPE(ctypes.c_long,V,ctypes.c_int,V,V)
    def make2(real):
        def f(a,*r):
            hr=real(a,*r); print("    D3D12 aygiti: kart",who(a),hex(hr&0xffffffff),flush=True); return hr
        return f
    hook("d3d12.dll","D3D12CreateDevice",Q,make2)
if len(sys.argv)>1: watch()
G="--use-gl=angle --ignore-gpu-blocklist"
CASES={}
if len(sys.argv)<2:
    A=adapters(); print("kartlar",A,flush=True)
    import PyQt6; from pathlib import Path
    print([x.name for x in Path(PyQt6.__file__).parent.rglob("*") if any(k in x.name.lower() for k in ("swift","vulkan","egl","gles","d3dcomp"))],flush=True)
    h,l=A[-1][4],A[-1][5]
    CASES={
     "normal":(G,{}),
     "benim-kartsiz":("--disable-gpu --enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader",{}),
     "warp":(f"{G} --use-angle=d3d11-warp",{}),
     "warp+disable":("--disable-gpu --enable-unsafe-swiftshader --use-gl=angle --use-angle=d3d11-warp",{}),
     "normal-qt-d3d":(G,{"QT_QUICK_BACKEND":"","QT_QPA_PLATFORM":"windows"}),
     "warp-qt-yazilim-pencereli":("--disable-gpu --enable-unsafe-swiftshader --use-gl=angle --use-angle=d3d11-warp",{"QT_QPA_PLATFORM":"windows"}),
    }
if len(sys.argv)>1:
    import psutil
    from pathlib import Path
    from PyQt6.QtCore import *; from PyQt6.QtWidgets import *; import PyQt6.QtWebEngineWidgets as W
    def mods(tag):
        m={Path(x.path).name.lower() for x in psutil.Process().memory_maps()}
        print("   ",tag,sorted(n for n in m if n.startswith(("d3d10warp","d3dcompiler","vk_swift","vulkan","libgles"))),flush=True)
        if os.environ.get("IMPORT"): os._exit(0)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    a=QApplication(["x"]); v=W.QWebEngineView(); v.resize(800,500); v.show()
    def pump(s):
        e=time.time()+s
        while time.time()<e: a.processEvents(); time.sleep(.005)
    pump(1); mods("show")
    v.setHtml("<body>a</body>" if os.environ.get("BOS") else "<canvas id=c width=600 height=400></canvas><script>const g=document.getElementById('c').getContext('webgl2');const x=g&&g.getExtension('WEBGL_debug_renderer_info');window.r=g?g.getParameter(x?x.UNMASKED_RENDERER_WEBGL:g.RENDERER):'webgl yok';if(g){g.clearColor(1,0,0,1);g.clear(16384)}</script>")
    pump(6); g=[]; v.page().runJavaScript("window.r",g.append); pump(.5); mods("sayfa"); print("   ",g,hex(v.grab().toImage().pixel(100,100)),flush=True); os._exit(0)
for name,(flags,env) in CASES.items():
    print("==",name,flush=True)
    e={**os.environ,"QT_QPA_PLATFORM":"offscreen","QT_QUICK_BACKEND":"software","QTWEBENGINE_CHROMIUM_FLAGS":flags,**env}
    r=subprocess.run([sys.executable,__file__,"x"],env=e,capture_output=True,text=True,errors="replace",timeout=90); print(r.stdout, r.stderr[-700:], r.returncode,flush=True)
