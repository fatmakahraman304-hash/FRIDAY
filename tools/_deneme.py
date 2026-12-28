import os, subprocess, sys, time
SOFT="--enable-unsafe-swiftshader --use-gl=angle --use-angle=swiftshader"
CASES={
 "simdiki":(f"--disable-gpu {SOFT}",{}),
 "webgl-yok":("--disable-gpu",{}),
 "luid+dcomp":(f"--disable-gpu {SOFT} --disable-direct-composition --disable-d3d11 --disable-accelerated-video-decode --disable-accelerated-video-encode --disable-gpu-memory-buffer-video-frames --disable-gpu-info-collection --disable-features=D3D12VideoDecoder,D3D11VideoDecoder,MediaFoundationD3D11VideoCapture,DirectCompositionVideoOverlays,WebGPU,WebGPUService,SkiaGraphite,CollectGpuInfo",{}),
 "opengl-rhi":(f"--disable-gpu {SOFT}",{"QSG_RHI_BACKEND":"opengl"}),
 "in-gpu-adapter":(f"--disable-gpu {SOFT} --gpu-no-context-lost --no-delay-for-dx12-vulkan-info-collection --disable-direct-composition",{"QT_D3D_ADAPTER_INDEX":"1"}),
 "swiftshader-webgl":("--disable-gpu --enable-unsafe-swiftshader --use-angle=swiftshader-webgl",{}),
 "bos-sayfa":(f"--disable-gpu {SOFT}",{"BOS":"1"}),
 "yalniz-import":("",{"IMPORT":"1"}),
}
if len(sys.argv)>1:
    import psutil
    from pathlib import Path
    from PyQt6.QtCore import *; from PyQt6.QtWidgets import *; import PyQt6.QtWebEngineWidgets as W
    def mods(tag):
        m={Path(x.path).name.lower() for x in psutil.Process().memory_maps()}
        print("   ",tag,sorted(n for n in m if n.startswith(("d3d","dxgi","dcomp","opengl32","nvwgf","igd","mfplat","dxcore"))),flush=True)
    mods("import")
    if os.environ.get("IMPORT"): os._exit(0)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    a=QApplication(["x"]); mods("app"); v=W.QWebEngineView(); mods("view"); v.resize(800,500); v.show()
    def pump(s):
        e=time.time()+s
        while time.time()<e: a.processEvents(); time.sleep(.005)
    pump(1); mods("show")
    v.setHtml("<body>a</body>" if os.environ.get("BOS") else "<canvas id=c width=600 height=400></canvas><script>const g=document.getElementById('c').getContext('webgl2');window.r=g?'webgl2 var':'webgl yok';if(g){g.clearColor(1,0,0,1);g.clear(16384)}</script>")
    pump(6); g=[]; v.page().runJavaScript("window.r",g.append); pump(.5); mods("sayfa"); print("   ",g,hex(v.grab().toImage().pixel(100,100)),flush=True); os._exit(0)
for name,(flags,env) in CASES.items():
    print("==",name,flush=True)
    e={**os.environ,"QT_QPA_PLATFORM":"offscreen","QT_QUICK_BACKEND":"software","QTWEBENGINE_CHROMIUM_FLAGS":flags,**env}
    r=subprocess.run([sys.executable,__file__,"x"],env=e,capture_output=True,text=True,errors="replace",timeout=90); print(r.stdout, r.stderr[-300:] if r.returncode else "", r.returncode,flush=True)
