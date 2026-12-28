import os, subprocess, sys, time
U="--enable-unsafe-swiftshader"
CASES={
 "simdiki":(f"--disable-gpu {U} --use-gl=angle --use-angle=swiftshader",{}),
 "yalniz-unsafe":(f"--disable-gpu {U}",{}),
 "angle-ss-webgl":(f"--disable-gpu {U} --use-gl=angle --use-angle=swiftshader-webgl",{}),
 "disable-gpu-yok":(f"{U} --use-gl=angle --use-angle=swiftshader",{}),
 "d3d11-kapali":(f"--disable-gpu {U} --use-gl=angle --use-angle=swiftshader --disable-d3d11",{}),
 "vulkan-ss":(f"{U} --use-gl=angle --use-angle=vulkan --use-vulkan=swiftshader",{}),
 "warp":(f"--ignore-gpu-blocklist --use-gl=angle --use-angle=d3d11-warp",{}),
 "disable-dcomp-dxva":(f"--disable-gpu {U} --use-gl=angle --use-angle=swiftshader --disable-direct-composition --disable-accelerated-video-decode --disable-accelerated-2d-canvas --disable-gpu-rasterization --disable-gpu-compositing",{}),
 "software-rasterizer":(f"--disable-gpu {U} --use-gl=angle --use-angle=swiftshader --override-use-software-gl-for-tests",{}),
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
