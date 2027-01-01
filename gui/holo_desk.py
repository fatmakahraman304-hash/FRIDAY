"""Holo Masa: the page around the 3D table (gui/holo_stage.py). The camera stays local; gestures touch this table only."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QBuffer, Qt, QTimer, QSaveFile, QIODevice, pyqtSignal
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QFileDialog, QInputDialog, QLineEdit, QMenu

from core.holo_desk import Hands, SHAPES, parse_obj, obj_text
from gui.theme import C
from gui.style import px_font

NO_ENGINE="Holo Masa için PyQt6-WebEngine gerekiyor. Kurmak için: python -m pip install PyQt6-WebEngine"


class HoloDesk(QWidget):
    back_requested=pyqtSignal()
    _status=pyqtSignal(str)
    _setup_done=pyqtSignal(str)
    _brought=pyqtSignal(object,str)
    _looked=pyqtSignal(object)
    _named=pyqtSignal(object)

    def __init__(self,parent=None,*,notes_path=None):
        super().__init__(parent)
        self.stage=None;self._bringing=None;self._report=None;self._other=0;self._line=[];self._first=None;self._guide=None;self._guide_key="";self._marked=None
        self.setFont(px_font(12))
        self.setStyleSheet(f"""
            QWidget {{background:{C.BG};color:{C.TEXT};}}
            QLabel {{background:transparent;color:{C.TEXT};}}
            QPushButton {{background:{C.PANEL2};color:{C.PRI};border:1px solid {C.BORDER};border-radius: 3px;padding:7px 10px;}}
            QPushButton:hover, QPushButton:checked {{border-color:{C.PRI};background:{C.PANEL};}}
        """)
        self._stop=threading.Event();self._thread=None
        self._lock=threading.Lock();self._packet=None;self._generation=0
        self._hands=Hands();self.hands=[];self._setup_thread=None
        self._control_paused=False
        self._await_release=False
        self._last_rgb=None;self._last_packet=0
        root=QVBoxLayout(self);self._root=root
        row=QHBoxLayout()
        title=QLabel("FRIDAY / HOLO MASA");title.setFont(px_font(15));row.addWidget(title)
        row.addStretch()
        self.camera=QPushButton("Kamerayı aç");self.camera.setCheckable(True)
        self.camera.setToolTip("Kamera yalnızca bu düğmeyle açılır. Görüntü yalnız 'Kameradakini 3D yap' basılınca Hugging Face'e gönderilir.")
        self.camera.toggled.connect(self._camera_changed);row.addWidget(self.camera)
        self.setup=QPushButton("El takibini kur");self.setup.clicked.connect(self._install);row.addWidget(self.setup)
        self.pause=QPushButton("El kontrolünü duraklat");self.pause.setCheckable(True)
        self.pause.toggled.connect(self._pause_hand_control);row.addWidget(self.pause)
        self.scan3d=QPushButton("Kameradakini 3D yap");self.scan3d.setToolTip("Kameradaki nesneyi gerçekçi 3D modele çevirir (Hugging Face)")
        self.scan3d.clicked.connect(self.model_from_camera);row.addWidget(self.scan3d)
        self.photo3d=QPushButton("Fotoğraftan 3D");self.photo3d.clicked.connect(self.model_from_photo);row.addWidget(self.photo3d)
        self.keys=QPushButton("Anahtarlar");row.addWidget(self.keys)
        menu=QMenu(self.keys)
        menu.addAction("Hugging Face anahtarı (gerçekçi model üretir)",self.ask_hf_token)
        menu.addAction("Sketchfab anahtarı (daha çok hazır model)",self.ask_sketchfab_token)
        self.tencent=menu.addAction("Hunyuan3D'yi de kullan (Tencent koşulları)");self.tencent.setCheckable(True)
        from core import holo_model
        self.tencent.setChecked(holo_model.tencent_allowed());self.tencent.triggered.connect(self.ask_tencent)
        menu.addAction("3D görüntüyü yeniden başlat",self.start_again)
        self.keys.setMenu(menu)
        back=QPushButton("CORE’a dön");back.clicked.connect(self.back_requested);row.addWidget(back)
        root.addLayout(row)
        # in the table's place only when it cannot be drawn at all
        self.empty=QWidget();box=QVBoxLayout(self.empty);box.addStretch()
        self.status=QLabel();self.status.setWordWrap(True);self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter);self.status.setFont(px_font(14));box.addWidget(self.status)
        self.again=QPushButton("3D’yi yeniden dene");self.again.clicked.connect(self.start_again)
        box.addWidget(self.again,0,Qt.AlignmentFlag.AlignCenter);box.addStretch()
        root.addWidget(self.empty,1);self.empty.hide()
        self._status.connect(self._tell)
        self._brought.connect(self._put)
        self._looked.connect(self._second)
        self._named.connect(lambda go:go())
        self._setup_done.connect(self._installed)
        self._open_notes(notes_path)
        self.timer=QTimer(self);self.timer.setInterval(33);self.timer.timeout.connect(self._tick)
        self.setAcceptDrops(True)
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().aboutToQuit.connect(self.stop_camera)
        self._raise_stage()

    # ── the 3D table (web/holo) ────────────────────────────────────────────
    def _raise_stage(self,first=False):
        from gui import globe_view,holo_stage
        if not globe_view.available():
            self._no_table(NO_ENGINE);return
        self.empty.hide()
        self.stage=holo_stage.HoloStage(self,first)
        self.stage.said.connect(self._stage_said)
        self._root.addWidget(self.stage,1)
        from core import holo_engine
        self.stage.put({**holo_engine.ready("cekirdek"),"intro":True})

    def _no_table(self,why):
        self.status.setText(why);self.empty.show()

    def start_again(self):
        """The owner asks for the 3D picture again: from the first way of drawing on."""
        self._drop_stage("3D görüntü yeniden başlatılıyor.");self._raise_stage(True)

    def _tell(self,text):
        if self.stage is None:self.status.setText(text)
        elif self._bringing:self.stage.work(text)
        else:self.stage.say(text)

    def bring(self,params,report=None):
        """Starts bringing a thing to the table. Returns "" or why it did not start; report(result) comes on the Qt thread
        when the thing stands there, or could not be brought."""
        if self.stage is None:return self.status.text()
        if params.get("mode")=="save":return self._save(params,report)
        if params.get("mode")=="test":return self._test(params,report)
        if params.get("mode")=="produce":return self._produce(report)
        if params.get("mode")=="name_parts":return self._name_now(report)
        if params.get("mode") in ("find_parts","dress") and not params.get("path"):return self._with_file(params,report)
        if params.get("mode") in ("howto","replan","detail"):return self._guide_bring(params,report)
        if params.get("mode")=="again" and not params.get("key"):params={**params,"key":str(self.stage.state.get("key") or "")}
        if self._bringing and params.get("mode") in ("change","undo","adjust","to_mark"):      # said one after another: done one after another
            if len(self._line)>=12:return "Sırada çok değişiklik var; bunlar bitince yenisini söyle."
            self._line.append((dict(params),report));return ""
        if self._bringing:return f"Şu an “{self._bringing}” hazırlanıyor; bitince yenisini getiririm."
        mode=params.get("mode","show");said=str(params.get("query") or "").strip();now=self._other
        self._bringing=said or {"next":"başka model","blender":"Blender projesi","undo":"önceki hali","to_mark":"Mark","adjust":"ayar","make":"resimdeki nesne","find_parts":"gerçek parçaları","photos":"fotoğraftaki nesne","again":"başka motorla aynısı","inside":"parçanın içi","outside":"bütün hali"}.get(mode,"dosya")
        self._report=report;self.stage.work(f"{self._bringing} hazırlanıyor…")
        size=params.get("size_m") or 0
        ref,picked=str(self.stage.state.get("ref") or ""),str(params.get("part") or self.stage.state.get("picked") or "")
        seen=str(params.get("path") or (self.stage.state.get("picture") if not said or params.get("picture") else "") or "")
        state=dict(self.stage.state)
        made={"engine":str(params.get("engine") or ""),"quality":str(params.get("quality") or "")}
        def work():
            from core import holo_engine as engine
            try:
                if mode=="next":thing=engine.another(params.get("n"),now,self._status.emit)
                elif mode=="file":thing=engine.open_file(params.get("path") or said,self._status.emit)
                elif mode=="blender":thing=engine.blender(self._status.emit)
                elif mode=="make":thing=engine.draw(said,self._status.emit,seen)
                elif mode=="change":thing=engine.change(ref,said,picked,self._status.emit)
                elif mode=="undo":thing=engine.undo(ref)
                elif mode=="to_mark":
                    from core import holo_shop
                    thing=holo_shop.back(ref,int(params.get("n") or 0))
                elif mode=="adjust":thing=engine.adjust(ref,picked,**{k:params[k] for k in ("scale","shift","mat","color") if params.get(k)})
                elif mode=="find_parts":thing=engine.find_parts(params["path"],params["title"],params.get("key",""),self._status.emit)
                elif mode=="show" and params.get("how")=="pieces" and seen:thing=engine.craft(said,"",self._status.emit,seen,params.get("count") or 8)
                elif mode=="photos":thing=engine.photos(params["paths"],said,self._status.emit,**made)
                elif mode=="again":thing=engine.again(params["key"],log=self._status.emit,**made)
                elif mode=="dress":thing=engine.dress(params["path"],params["title"],said,params["photo"],params.get("key",""),self._status.emit,made["quality"])
                elif mode=="inside":thing=engine.inside(ref or str(state.get("key") or ""),str(state.get("current") or ""),picked,str(state.get("picked_info") or "") if picked==state.get("picked") else "",self._status.emit)
                elif mode=="outside":thing=engine.outside(state.get("of") or {})
                elif mode=="ready":thing=engine.ready(said)
                elif mode=="own":thing=engine.from_shelf(said)
                else:thing=engine.bring(said,str(params.get("english") or ""),params.get("how") or "auto",self._status.emit,**made)
                if size and not thing.get("size_m"):thing["size_m"]=float(size)
                if params.get("replaces"):thing["replaces"]=params["replaces"]
                elif mode in ("find_parts","dress"):thing["replace"]=True
                if mode=="next":thing["replace"]=True
                error=""
            except Exception as exc:
                thing,error=None,str(exc) or type(exc).__name__
            try:self._brought.emit(thing,error)
            except RuntimeError as exc:                     # the window was closed for good meanwhile
                from core.swallowed import note
                note(exc)
        threading.Thread(target=work,daemon=True,name="friday-holo-getir").start()
        return ""

    def _put(self,thing,error):
        def finish(result):
            asked,self._bringing=self._bringing,None
            report,self._report=self._report,None
            if self.stage is not None:
                self.stage.work("")
                if result.get("error"):self.stage.say(result["error"])
                elif thing and thing.get("open"):self.stage.command({"do":"explode"},lambda _r:None)      # opened to be seen in pieces
            if report:report({"asked":asked,**result})
            if self._line and self.stage is not None:
                params,following=self._line.pop(0)
                QTimer.singleShot(0,lambda:self._follow(params,following))
        if thing is None or self.stage is None:
            finish({"error":error or "Masa kapalı."});return
        if "others" in thing:self._other=thing.get("n",next((i for i,o in enumerate(thing["others"]) if o.get("on")),0))
        def stands(said):
            result={"credit":thing.get("credit",""),"did":thing.get("did",""),"drawn":thing["kind"]=="plan",**said}
            if thing.get("did") and not said.get("error"):self.stage.say(thing["did"])
            if thing.get("show") and not said.get("error"):self.order({"do":"look","look":thing["show"]},lambda _r:None)
            if thing.get("look_again") and not said.get("error"):
                self._first=(thing,lambda:finish(result),1);self.stage.work("Çizdiğime bir de kendim bakıyorum…")
                QTimer.singleShot(2300,self._look_again)
            elif thing.get("name_parts") and not said.get("error"):
                self.order({"do":"explode"},lambda _r:None)
                QTimer.singleShot(1900,lambda:self._name(thing.get("key",""),thing["title"],lambda found,_why="":finish({**result,"named":len(found)})))
            else:finish(result)
        self.stage.put(thing,stands)

    def _with_file(self,params,report):
        """The model on the table goes to a parts finder or gets a new surface: its own file, or a GLB of it when it came as another kind."""
        dress=params["mode"]=="dress"
        if self._bringing:return f"Şu an “{self._bringing}” hazırlanıyor; bitince yenisini söyle."
        state=dict(self.stage.state)
        if not state.get("items"):return "Masada bir şey yok; önce ne getireceğimi söyle."
        if dress and state.get("ref"):return self.bring({"mode":"change","query":params.get("query","")},report)      # a drawing is repainted part by part, at once and without the internet
        if dress and not str(params.get("query") or "").strip():return "Yukarıya nasıl görünmesini istediğini yaz (örneğin: ceviz ağacı), sonra bu düğmeye bas."
        if state.get("ref"):return "Bu zaten parça parça çizilmiş; ‘parçala’ demen yeter."
        if state.get("picture"):return "Bu bir resim. İstersen resimdekini parçalı 3D model olarak üretirim."
        from core import holo_engine as engine
        key=str(state.get("key") or "")
        go={**params,"title":state["current"],"key":key,"replaces":key}
        if dress and not params.get("photo"):
            self._bringing="yeni yüzey"
            def seen(got):
                import base64
                self._bringing=None
                body=str(got.get("data","")).partition(",")[2]
                error=self._with_file({**params,"photo":base64.b64decode(body)},report) if body else got.get("error") or "Modelin resmini çekemedim."
                if error:
                    self._tell(error)
                    if report:report({"asked":state["current"],"error":error})
            self.stage.command({"do":"views"},seen);return ""
        row=next((r for r in engine._rows() if r["key"]==key and r["file"].endswith(".glb")),None)
        if row:return self.bring({**go,"path":str(engine.folder()/row["file"])},report)
        self._bringing="yeni yüzey" if dress else "gerçek parçaları"
        def packed(data,error):
            self._bringing=None
            if data is not None:
                path=engine.folder()/"bolunecek.glb"
                try:self._atomic(path,data);error=self.bring({**go,"path":str(path)},report)
                except OSError as exc:error=str(exc)
            if error:
                self.stage.say(error)
                if report:report({"asked":state["current"],"error":error})
        self.stage.pack("glb",packed);return ""

    def _name_now(self,report=None):
        if self._bringing:return f"Şu an “{self._bringing}” hazırlanıyor; bitince parçaları adlandırırım."
        state=dict(self.stage.state)
        if not state.get("items"):return "Masada bir şey yok; önce ne getireceğimi söyle."
        self._bringing="parça adları"
        def done(found,why=""):
            self._bringing=None;self.stage.work("") if self.stage is not None else None
            result={"did":f"{len(found)} parçanın adı bulundu."} if found else {"error":why or "Parçaları tanıyamadım; adlarını uydurmadım."}
            self._tell(result.get("did") or result["error"])
            if report:report({"asked":state["current"],**result})
        self._name(str(state.get("key") or ""),state["current"],done);return ""

    def _name(self,key,title,done):
        """Looks at the numbered parts and writes on each what it is. done(list): empty when nothing was recognised."""
        if self.stage is None:done([]);return
        self.stage.work("Parçaların ne olduğuna bakıyorum…")
        def seen(got):
            head,_,body=str(got.get("data","")).partition(",")
            if not body or self.stage is None:
                done([],got.get("error",""));return
            count=int(got.get("count") or 0)
            def work():
                import base64
                from core import holo_engine as engine
                from core.swallowed import note
                try:found=engine.name_parts(key,title,base64.b64decode(body),count,bool(got.get("bare")))
                except Exception as exc:                    # the parts are there; only their names are missing
                    note(exc);found=[]
                try:self._named.emit(lambda:written(found))
                except RuntimeError as exc:note(exc)
            def written(found):
                if found and self.stage is not None:self.stage.command({"do":"names","key":key,"count":count,"list":found},lambda _r:done(found))
                else:done(found)
            threading.Thread(target=work,daemon=True,name="friday-holo-ad").start()
        self.stage.command({"do":"numbers"},seen)

    def _follow(self,params,report):
        why=self.bring(params,report)
        if why and report:report({"asked":params.get("query",""),"error":why})

    def _look_again(self):
        """The new drawing is looked at once by the one who drew it, before it is called finished."""
        if self._first is None:return
        if self.stage is None:self._second(None);return
        thing=self._first[0]
        def seen(photo):
            head,_,body=str(photo.get("data","")).partition(",")
            if not body or self.stage is None or self.stage.state.get("ref")!=thing["ref"]:self._second(None);return
            def work():
                import base64
                from core import holo_engine as engine
                from core.swallowed import note
                try:better=engine.look_again(thing["ref"],thing["look_again"],base64.b64decode(body),photo.get("loose") or ())
                except Exception as exc:                    # the drawing stands already; a failed look takes nothing from it
                    note(exc);better=None
                try:self._looked.emit(better)
                except RuntimeError as exc:note(exc)
            threading.Thread(target=work,daemon=True,name="friday-holo-bak").start()
        self.stage.command({"do":"views"},seen)

    def _second(self,better):
        first,self._first=self._first,None
        if first is None:return
        if better is None or self.stage is None:first[1]();return
        def stands(said):
            if first[2]<2 and not said.get("error"):        # what was mended is looked at once more
                self._first=({**better,"look_again":first[0]["look_again"]},first[1],2);QTimer.singleShot(900,self._look_again)
            else:first[1]()
        self.stage.put(better,stands)

    def _save(self,params,report=None):
        """The thing on the table as a file: GLB (Blender, SketchUp, web), STL (3D printer), or straight into Blender."""
        kind="stl" if params.get("format")=="stl" else "glb"
        title=str(self.stage.state.get("current") or "")
        if not title:return "Masada kaydedilecek bir şey yok."
        def told(result):
            self._tell(result.get("error") or result["did"])
            if report:report({"asked":title,**result})
        def packed(data,error):
            if data is None:told({"error":error});return
            from core import holo_engine as engine
            try:
                path=engine.save(data,title,kind,str(params.get("path") or ""))
                if params.get("format")=="blender":engine.to_blender(path)
            except (OSError,ValueError) as exc:told({"error":f"Kaydedemedim: {exc}"});return
            told({"did":("Blender'da açılıyor; dosya burada da duruyor: " if params.get("format")=="blender" else "Kaydedildi: ")+str(path),"path":str(path)})
        self.stage.pack(kind,packed)
        return ""

    # ── the workshop (core/holo_shop.py, web/holo/forge.js) ─────────────────
    def _test(self,params,report=None):
        """A load, a fall or a tilt, worked out on the page; the answer is in words."""
        if not self.stage.state.get("items"):return "Masada bir şey yok; önce ne getireceğimi söyle."
        asked=str(self.stage.state.get("current") or "")
        def told(got):
            if got.get("error"):self._tell(got["error"])
            if report:report({"asked":asked,"error":got["error"]} if got.get("error") else {"asked":asked,"tested":got.get("text","")})
        self.stage.test({k:params[k] for k in ("kind","kg","height","part") if params.get(k) is not None},told)
        return ""

    def _produce(self,report=None):
        """A folder with every part as its own file and the list of how it is made."""
        asked=str(self.stage.state.get("current") or "")
        if not asked:return "Masada bir şey yok; önce ne getireceğimi söyle."
        def told(result):
            self._tell(result.get("error") or result["did"])
            if report:report({"asked":asked,**result})
        def packed(data,error):
            if data is None:told({"error":error});return
            from core import holo_shop,open_page
            try:got=holo_shop.produce(data)
            except (OSError,ValueError) as exc:told({"error":f"Üretim dosyalarını yazamadım: {exc}"});return
            open_page.path(got["path"])
            told({"did":f"{got['parts']} parçanın üretim dosyası ve üretim listesi hazır: {got['path']}","path":got["path"]})
        self.stage.pack("parts",packed)
        return ""

    def _mark(self,params):
        from core import holo_shop
        from core.holo_engine import Nothing
        state=self.stage.state
        if not state.get("items"):return {"ok":False,"error":"Masada bir şey yok; önce ne getireceğimi söyle."}
        try:got=holo_shop.mark(str(state.get("ref") or ""),str(params.get("query") or ""),str(state.get("tested") or ""),float(state.get("weight") or 0))
        except (Nothing,OSError,ValueError) as exc:return {"ok":False,"error":str(exc)}
        self._marked=None;self._marks_follow();self.stage.say(f"Mark {got['n']} saklandı.")
        return {"ok":True,"n":got["n"],"marks":len(holo_shop.rows(str(state["ref"])))}

    def _marks_follow(self):
        """The Marks of what stands in front now."""
        from core import holo_engine,holo_shop
        ref=str(self.stage.state.get("ref") or "");now=(ref,id(holo_engine._drawings.get(ref,{}).get("plan")))
        if now!=self._marked:self._marked=now;self.stage.marks(holo_shop.rows(ref))

    def _ask_save(self):
        title="".join(c for c in str(self.stage.state.get("current") or "") if c.isalnum() or c in " -_").strip()
        if not title:self.stage.say("Masada kaydedilecek bir şey yok.");return
        path,which=QFileDialog.getSaveFileName(self,"Masadakini kaydet",str(Path.home()/f"{title}.glb"),"3D model (*.glb);;3D yazıcı (*.stl)")
        if path:
            stl=path.lower().endswith(".stl") or "stl" in which and not path.lower().endswith(".glb")
            self._start({"mode":"save","format":"stl" if stl else "glb","path":path if path.lower().endswith((".glb",".stl")) else path+(".stl" if stl else ".glb")})

    def order(self,params,done):
        """A command for what stands on the table; done(result) comes with the page's own answer."""
        if self.stage is None:
            done({"ok":False,"error":self.status.text()});return
        if params.get("do")=="engines":self._engines()
        if params.get("do")=="mark":done(self._mark(params));return
        if params.get("do") in ("plan","step","print"):done(self._guide_order(params));return
        self.stage.command(params,done)

    # ── how it is made (core/holo_guide.py) ─────────────────────────────────
    def _guide_show(self,guide,show=False):
        from core import holo_guide
        self._guide,self._guide_key=guide,guide["key"] if guide else self._guide_key
        self.stage.guide(guide,holo_guide.all_(),show)

    def _guide_follow(self):
        """Another thing came to the front: its own guide, or none, is what the panel shows."""
        from core import holo_guide
        key=str(self.stage.state.get("ref") or self.stage.state.get("key") or "")
        if key==self._guide_key:return
        self._guide_key=key;self._guide_show(holo_guide.find(key) if key else None)

    def _guide_bring(self,params,report=None):
        """“Bunu nasıl yaparız?”: a guide for what stands on the table. What is not drawn in parts, or not there yet, is drawn first."""
        if self._bringing:return f"Şu an “{self._bringing}” hazırlanıyor; bitince yol haritasına başlarım."
        from core import holo_guide
        from core.turkish import fold
        mode,state,said=params["mode"],dict(self.stage.state),str(params.get("query") or "").strip()
        key,title=str(state.get("ref") or state.get("key") or ""),str(state.get("current") or "")
        if mode!="howto":
            if not holo_guide.find(key):return "Masadakinin yol haritası yok; önce ‘bunu nasıl yaparız’ de."
            if mode=="replan" and not said:return "Yol haritasında neyi değiştireyim? Örneğin: 3D yazıcım yok, daha ucuz olsun."
            job="change" if mode=="replan" else "fill" if params.get("fill") else "detail"
            return self._guide_work(title,lambda log:holo_guide.work(key,job,said,int(params.get("n") or 0),log),report,(lambda g:holo_guide.tell(g,int(params.get("n") or 0))) if job=="detail" else holo_guide.short)
        wish=str(params.get("wish") or "").strip()
        a,b=set(fold(said).split()),set(fold(title).split())
        here=bool(title) and (a<=b or b<=a)
        if not here and not said:return "Neyin nasıl yapılacağını söyle ya da önce masaya bir şey getir."
        def drawn(result):
            if result.get("error"):
                if report:report(result)
                return
            now=dict(self.stage.state) if self.stage is not None else {}
            why=self._guide_write(now,wish,report)
            if why:
                self._tell(why)
                if report:report({"asked":said or title,"error":why})
        if not here:return self.bring({"mode":"make","query":said},drawn)
        named=[p for p in state.get("parts",[]) if not p.startswith(("Parça ","Bölüm "))]
        if state.get("ref") or key and len(named)>=3:
            old=holo_guide.find(key)
            if old and not wish:
                self._guide_show(old,True)
                if report:report({"asked":title,"guide":holo_guide.short(old)})
                return ""
            if old:return self._guide_work(title,lambda log:holo_guide.work(key,"change",wish,0,log),report,holo_guide.short)
            return self._guide_write(state,wish,report)
        if state.get("picture"):return self.bring({"mode":"make","query":title,"path":state["picture"]},drawn)
        self._bringing=title                                # a model of skins: its picture shows what to draw, its inside is added
        def seen(got):
            import base64
            from core import holo_engine as engine
            self._bringing=None
            body,why=str(got.get("data","")).partition(",")[2],got.get("error") or "Modelin resmini çekemedim."
            if body:
                path=engine.folder()/"yapilacak.jpg"
                try:self._atomic(path,base64.b64decode(body));why=self.bring({"mode":"make","query":f"{title}, içindeki gerçek parçalarıyla (resimde aynı nesne dört yandan görünüyor)","path":str(path)},drawn)
                except OSError as exc:why=str(exc)
            if why:drawn({"asked":title,"error":why});self._tell(why)
        self.stage.command({"do":"views"},seen);return ""

    def _guide_write(self,state,wish,report):
        from core import holo_guide
        key,title=str(state.get("ref") or state.get("key") or ""),str(state.get("current") or "")
        if not key:return "Masada yol haritası çıkarılacak bir model yok."
        return self._guide_work(title,lambda log:holo_guide.keep(holo_guide.write(title,state.get("parts",[]),wish,str(state.get("info") or ""),float(state.get("size_m") or 0),key,log)),report,holo_guide.short)

    def _guide_work(self,title,job,report,words):
        self._bringing=f"{title} yol haritası";self.stage.work("Yol haritası hazırlanıyor…")
        def work():
            from core.swallowed import note
            try:guide,error=job(self._status.emit),""
            except Exception as exc:guide,error=None,str(exc) or type(exc).__name__
            try:self._named.emit(lambda:ready(guide,error))
            except RuntimeError as exc:note(exc)            # the window was closed for good meanwhile
        def ready(guide,error):
            self._bringing=None
            if self.stage is not None:
                self.stage.work("")
                if guide and guide["key"] in (self.stage.state.get("ref"),self.stage.state.get("key")):self._guide_show(guide,True)
                self.stage.say(error or f"{title}: yol haritası hazır.")
            if report:report({"asked":title,"error":error} if error else {"asked":title,"guide":words(guide)})
        threading.Thread(target=work,daemon=True,name="friday-holo-rehber").start();return ""

    def _guide_order(self,params):
        """plan: the list of what is needed; step: where the user stands; print: the whole guide as a page."""
        from core import holo_guide
        guide=self._guide
        if guide is None or guide["key"] not in (self.stage.state.get("ref"),self.stage.state.get("key")):return {"ok":False,"error":"Masadakinin yol haritası yok; ‘bunu nasıl yaparız’ dersen çıkarırım."}
        try:
            if params["do"]=="print":
                from core import holo_engine as engine
                from PyQt6.QtCore import QUrl
                from PyQt6.QtGui import QDesktopServices
                path=engine.save(holo_guide.page(guide).encode("utf-8"),f"{guide['title']} yol haritası","html")
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)));self.stage.say(f"Yol haritası kaydedildi: {path}");return {"ok":True,"path":str(path)}
            if params["do"]=="step":
                holo_guide.keep(holo_guide.go(guide,int(params.get("n") or 0),str(params.get("to") or "")));self._guide_show(guide,True)
                return {"ok":True,"text":holo_guide.tell(guide),"left":len(holo_guide.steps(guide))-len(guide["done"])}
        except (OSError,ValueError) as exc:return {"ok":False,"error":str(exc)}
        self._guide_show(guide,True)
        return {"ok":True,"text":holo_guide.short(guide),"needs":[f"{m['name']} ({m['qty']})" if m["qty"] else m["name"] for m in guide["materials"] if m["name"] not in guide["have"]],"tools":[t["name"] for t in guide["tools"] if t["name"] not in guide["have"]]}

    def _guide_said(self,said):
        """A button of the guide on the page."""
        from core import holo_guide
        do,n=str(said.get("do","")),int(said.get("n") or 0)
        if do=="howto":self._start({"mode":"howto","wish":str(said.get("q",""))[:400]})
        elif do=="make":self._start({"mode":"howto","query":str(said.get("q",""))[:400]})
        elif do=="change":self._start({"mode":"replan","query":str(said.get("q",""))[:400]})
        elif do in ("detail","fill"):self._start({"mode":"detail","n":n,"fill":do=="fill"})
        elif do=="open":self._start({"mode":"own","query":str(said.get("key",""))})
        elif do=="print":
            got=self._guide_order({"do":"print"})
            if got.get("error"):self.stage.say(got["error"])
        elif self._guide is None:return
        elif do in ("search","watch"):
            from PyQt6.QtCore import QUrl,QUrlQuery
            from PyQt6.QtGui import QDesktopServices
            try:words=holo_guide.step(self._guide,n)["watch"] if do=="watch" else next((m["search"] for m in self._guide["materials"] if m["name"]==said.get("item")),"")
            except ValueError:return
            if not words:return
            url,query=QUrl("https://www.youtube.com/results" if do=="watch" else "https://www.google.com/search"),QUrlQuery()
            query.addQueryItem("search_query" if do=="watch" else "q",words.replace("+","%2B"));url.setQuery(query);QDesktopServices.openUrl(url)
        else:
            try:
                if do in ("go","done"):holo_guide.go(self._guide,n,"done" if do=="done" else "")
                elif do=="undo":holo_guide.mark(self._guide,n,on=False)
                elif do=="have":holo_guide.mark(self._guide,item=str(said.get("item","")),on=bool(said.get("on")))
                holo_guide.keep(self._guide);self._guide_show(self._guide)
            except (OSError,ValueError) as exc:self.stage.say(str(exc))

    def _engines(self):
        """The list of makers on the page: at once from here, and once more when Hugging Face has said which are open."""
        from core import holo_engines
        self.stage.engines(holo_engines.sheet())
        def ask():
            from core.swallowed import note
            now=holo_engines.states()
            try:self._named.emit(lambda:self.stage.engines(holo_engines.sheet(now)) if self.stage is not None else None)
            except RuntimeError as exc:note(exc)
        threading.Thread(target=ask,daemon=True,name="friday-holo-motor").start()

    def _engine_said(self,name,said):
        from core import holo_engines
        if name=="page":
            from PyQt6.QtCore import QUrl
            from PyQt6.QtGui import QDesktopServices
            where=holo_engines.page(str(said.get("id","")))
            if where:QDesktopServices.openUrl(QUrl(where))
            return
        holo_engines.choose(engine=str(said["id"]) if "id" in said else None,quality=str(said["quality"]) if "quality" in said else None)

    def _stage_said(self,name,said):
        from core import holo_engine as engine
        if name=="ask":self._start({"mode":"show","query":str(said.get("q",""))[:300]})
        elif name=="change":self._start({"mode":"change","query":str(said.get("q",""))[:600]})
        elif name=="undo":self._start({"mode":"undo"})
        elif name=="save":self._ask_save()
        elif name=="produce":self._start({"mode":"produce"})
        elif name=="to_mark":self._start({"mode":"to_mark","n":int(said.get("n") or 0)})
        elif name=="mark":
            got=self._mark({})
            if got.get("error"):self.stage.say(got["error"])
        elif name in ("find_parts","name_parts","again"):self._start({"mode":name})
        elif name=="dress":self._start({"mode":"dress","query":str(said.get("q",""))[:400]})
        elif name=="engines":self._engines()
        elif name in ("engine","page"):self._engine_said(name,said)
        elif name=="state":self._guide_follow();self._marks_follow()
        elif name=="guide":self._guide_said(said)
        elif name in ("inside","outside"):self._start({"mode":name,"part":str(said.get("part",""))[:80]})
        elif name=="adjust" and said.get("ref")==self.stage.state.get("ref"):self._start({"mode":"adjust","part":str(said.get("part","")),**{k:said[k] for k in ("scale","shift","mat","color") if k in said}})
        elif name in ("ready","own") and "key" in said:self._start({"mode":name,"query":str(said["key"])})
        elif name=="other":self._start({"mode":"next","n":int(said.get("n",0))})
        elif name=="file":
            path,_=QFileDialog.getOpenFileName(self,"Masaya koyulacak dosya","","Modeller, çizimler, resimler ("+" ".join("*"+k for k in sorted(engine.OPENS))+")")
            if path:self._start({"mode":"file","path":path})
        elif name=="shelf":
            from core import holo_ready
            self.stage.shelf([{"key":k,"title":v[0]} for k,v in holo_ready.READY.items()],engine.shelf())
        elif name=="note":self.write_notes(str(said.get("text","")))
        elif name=="ready":
            self.stage.note(self.notes,self.notes_locked);self._guide_key="";self._marked=None
            if said.get("none"):self.stage.say("3D görüntü ekran kartı olmadan çiziliyor; hareket ederken biraz bulanık olur. Kartla denemek için: Anahtarlar → 3D görüntüyü yeniden başlat.")
        elif name=="dropped":self._dropped(said["path"])
        elif name in ("thumb","shot"):self._picture(name,said)
        elif name=="error":self.stage.say(str(said.get("text","")))
        elif name=="broken":self._no_stage(str(said.get("text","")))

    def _start(self,params):
        why=self.bring(params)
        if why:self._tell(why)

    def _picture(self,name,said):
        import base64
        from core import holo_engine as engine
        head,_,body=str(said.get("data","")).partition(",")
        try:raw=base64.b64decode(body,validate=True)
        except ValueError:return
        if name=="thumb":
            engine.save_thumb(str(said.get("key","")),raw);return
        try:
            from core import image_studio
            path=image_studio.out_dir()/f"holo-masa-{time.strftime('%Y%m%d-%H%M%S')}.png"
            self._atomic(path,raw);self.stage.say(f"Resim kaydedildi: {path}")
        except OSError as exc:self.stage.say(f"Resim kaydedilemedi: {exc}")

    def _drop_stage(self,why):
        """The table goes; whoever waits for something of it hears why."""
        stage,self.stage=self.stage,None
        if stage is None:return
        for done in [*stage._done.values(),*(c["done"] for c in stage._coming.values() if c["done"])]:done({"error":why})
        asked,self._bringing=self._bringing or "",None
        report,self._report=self._report,None
        self._first=None
        if report:report({"asked":asked,"error":why})
        line,self._line=self._line,[]
        for params,told in line:
            if told:told({"asked":params.get("query",""),"error":why})
        self._root.removeWidget(stage);stage.stop();stage.hide();stage.deleteLater()

    def _no_stage(self,why):
        """No way of drawing holds on this computer."""
        text="3D görüntü bu bilgisayarda hiçbir yolla açılamadı"+(f" ({why[:160]})" if why else "")+". Nedenini “son hataları göster” söyler."
        self._drop_stage(text);self._no_table(text)

    def dragEnterEvent(self,event):
        from core.holo_engine import OPENS
        urls=event.mimeData().urls()
        if self.stage is not None and urls and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).suffix.lower() in OPENS:event.acceptProposedAction()

    def dropEvent(self,event):
        self._dropped(event.mimeData().urls()[0].toLocalFile());event.acceptProposedAction()

    def _dropped(self,path):
        from core.holo_engine import OPENS
        if Path(path).suffix.lower() in OPENS:self._start({"mode":"file","path":path})
        elif self.stage is not None:self.stage.say("Bu tür dosyayı masaya koyamıyorum.")

    def ask_tencent(self,on):
        """Tencent's licence is the user's to accept, not FRIDAY's."""
        from core import holo_model
        if on:
            from PyQt6.QtWidgets import QMessageBox
            yes=QMessageBox.question(self,"Hunyuan3D koşulları","Hunyuan3D Tencent'indir. Lisansı Avrupa Birliği, Birleşik Krallık ve Güney Kore'de kullanım izni vermez.\n\n"
                "Model Hugging Face üzerindeki Tencent sayfasına gönderilir. Bu ülkelerde değilsen ve koşulları kabul ediyorsan Evet de. Hayır dersen SegviGen ve öteki motorlar kullanılmaya devam eder.")
            on=yes==QMessageBox.StandardButton.Yes
        holo_model.allow_tencent(on);self.tencent.setChecked(on)

    def ask_sketchfab_token(self):
        from core import holo_engine
        text,ok=QInputDialog.getText(self,"Sketchfab anahtarı","sketchfab.com → Settings → Password & API → API token:",QLineEdit.EchoMode.Password,"")
        if ok and text.strip():
            if not (text.strip().isalnum() and len(text.strip())>=20):
                self._tell("Bu bir Sketchfab anahtarına benzemiyor.");return
            holo_engine.save_sketchfab(text);self._tell("Sketchfab anahtarı kaydedildi; artık çok daha fazla model açılabilir.")

    # ── the notes beside the table ─────────────────────────────────────────
    def _open_notes(self,path):
        from memory.continuity import data_dir
        self.note_path=Path(path) if path else data_dir()/"holo-desk"/"notes.json"
        self.notes,self.notes_locked="",False
        try:
            if self.note_path.exists():
                if self.note_path.stat().st_size>=200000:raise ValueError("Not dosyası boyut sınırını aşıyor.")
                data=json.loads(self.note_path.read_text(encoding="utf-8"))
                if not isinstance(data,dict) or not isinstance(data.get("notes"),str):raise ValueError("Not dosyası biçimi geçersiz.")
                self.notes=data["notes"]
        except (OSError,ValueError):self.notes_locked=True          # what cannot be read is not written over
        self.note_timer=QTimer(self);self.note_timer.setSingleShot(True);self.note_timer.setInterval(600)
        self.note_timer.timeout.connect(self._save_notes)

    def write_notes(self,text):
        if self.notes_locked:return
        self.notes=text;self.note_timer.start()

    def _save_notes(self):
        self.note_timer.stop()
        if self.notes_locked:return
        data=json.dumps({"notes":self.notes},ensure_ascii=False).encode("utf-8")
        if len(data)>200000:
            self._tell("Notlar 200 KB sınırını aştı; son kaydedilen içerik korunuyor.");return
        try:self._atomic(self.note_path,data)
        except OSError as exc:self._tell(str(exc))

    def _pause_hand_control(self,paused):
        self._control_paused=bool(paused)
        self._await_release=not paused
        self._hands=Hands()
        self._show_hands([])
        self.pause.setText("El kontrolünü sürdür" if paused else "El kontrolünü duraklat")
        self._tell("El kontrolü duraklatıldı. Kamera durumu değişmedi; fareyle kullanabilirsin." if paused
            else "El kontrolü açık. Önce parmaklarını ayır, ardından çimdikle tut.")

    def _show_hands(self,hands):
        self.hands=hands
        if self.stage is not None:self.stage.hands(hands)

    def set_shape(self,name):
        if name!="Çekirdek" and name not in SHAPES:raise ValueError("Bilinmeyen nesne")
        if self.stage is None:raise ValueError(self.status.text())
        from core import holo_engine
        self.stage.put(holo_engine.ready("cekirdek") if name=="Çekirdek" else holo_engine._drawn({"title":name,"parts":[{"name":name,"shapes":[{**SHAPES[name],"mat":"titanium"}]}]}))

    def show_obj_text(self,text):
        """An OBJ written elsewhere, on the table."""
        vertices,faces=parse_obj(text)
        if self.stage is None:raise ValueError(self.status.text())
        from core import holo_engine
        path=holo_engine.folder()/"son-obj.obj"
        self._atomic(path,obj_text(vertices,faces).encode("utf-8"));self.stage.put({"kind":"obj","file":str(path),"title":"3D nesne"})

    def reset_view(self):
        if self.stage is not None:self.stage.command({"do":"reset"},lambda _r:None)

    @staticmethod
    def _atomic(path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        output=QSaveFile(str(path))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data)!=len(data) or not output.commit():
            raise OSError("Dosya güvenli biçimde yazılamadı; önceki içerik korundu.")

    def _install(self):
        if self._setup_thread and self._setup_thread.is_alive():return
        self.setup.setEnabled(False);self._tell("El takibi hazırlanıyor; kamera açılmayacak…")
        def work():
            try:
                from core.holo_desk import install_tracking
                install_tracking(self._status.emit)
                self._setup_done.emit("El modeli doğrulandı. Kamerayı açarak kullanabilirsin.")
            except Exception as exc:self._setup_done.emit(f"El takibi hazırlanamadı: {exc}")
        self._setup_thread=threading.Thread(target=work,daemon=True,name="friday-holo-setup");self._setup_thread.start()

    def _installed(self,message):
        if self.camera.isChecked():self.stop_camera()
        self.setup.setEnabled(True);self._tell(message)

    def _camera_changed(self,on):
        if not on:self.stop_camera();return
        if self._thread and self._thread.is_alive():
            self.camera.blockSignals(True);self.camera.setChecked(False);self.camera.blockSignals(False)
            self._tell("Önceki kamera oturumu kapanıyor; bir an sonra tekrar dene.");return
        self._generation+=1;generation=self._generation
        self._stop=threading.Event()
        self._tell("Kamera ve varsa yerel el modeli hazırlanıyor…")
        self._thread=threading.Thread(target=self._camera_loop,args=(self._stop,generation),daemon=True,name="friday-holo-camera")
        self._thread.start();self.camera.setText("Kamerayı kapat")

    def stop_camera(self):
        self._stop.set();self._generation+=1
        self.camera.blockSignals(True);self.camera.setChecked(False);self.camera.setText("Kamerayı aç");self.camera.blockSignals(False)
        with self._lock:self._packet=None
        self._hands=Hands();self._show_hands([])
        if self.stage is not None:self.stage.frame(None)

    def _camera_loop(self,stop,generation):
        camera=None;tracker=None
        try:
            import cv2
            from actions.screen_processor import open_camera
            try:
                from core.holo_desk import HandTracker
                tracker=HandTracker()
            except Exception as exc:self._status.emit(f"Kamera yerel önizleme · El takibi hazır değil: {exc}")
            if stop.is_set() or generation!=self._generation:return
            camera=open_camera()
            camera.set(cv2.CAP_PROP_FRAME_WIDTH,640);camera.set(cv2.CAP_PROP_FRAME_HEIGHT,360)
            if not camera.isOpened():raise RuntimeError("Kamera açılamadı; başka uygulamanın kullanmadığından emin ol.")
            if tracker:self._status.emit("Kamera açık · El görüntüleri yerelde işleniyor. Çimdik: tut · İki el: ölçekle")
            while not stop.is_set():
                started=time.monotonic()
                ok,frame=camera.read()
                if not ok:raise RuntimeError("Kameradan kare alınamadı.")
                rgb=cv2.cvtColor(cv2.flip(cv2.resize(frame,(640,360)),1),cv2.COLOR_BGR2RGB)
                hands=tracker.detect(rgb,int(time.monotonic()*1000)) if tracker and not self._control_paused else []
                with self._lock:
                    if generation==self._generation and not stop.is_set():self._packet=(rgb,hands)
                stop.wait(max(0,1/24-(time.monotonic()-started)))
        except Exception as exc:self._status.emit(str(exc))
        finally:
            if camera is not None:camera.release()
            if tracker is not None:tracker.close()
            if generation==self._generation:
                with self._lock:self._packet=(None,[])

    def _tick(self):
        with self._lock:packet,self._packet=self._packet,None
        if packet is not None:
            rgb,values=packet
            if rgb is None:self.stop_camera()
            else:
                self._last_packet=time.monotonic()
                h,w,_=rgb.shape
                if self.stage is not None and not self.stage._frame_busy:
                    out=QBuffer();out.open(QIODevice.OpenModeFlag.WriteOnly);QImage(rgb.data,w,h,w*3,QImage.Format.Format_RGB888).save(out,"JPG",72)
                    self.stage.frame(bytes(out.data()))
                self._last_rgb=rgb
                filtered=[] if self._control_paused else self._hands.update(values,aspect=w/h)
                if self._await_release:
                    if any(h["pinch"] for h in filtered):
                        filtered=[]
                    elif filtered:
                        self._await_release=False
                self._show_hands(filtered)
        if self.hands and time.monotonic()-self._last_packet>.45:self._show_hands([])

    # ── realistic 3D models (core.holo_model) ──────────────────────────────
    def ask_hf_token(self):
        from core import holo_model
        text,ok=QInputDialog.getText(self,"Hugging Face anahtarı","huggingface.co → Settings → Access Tokens'tan aldığın anahtar (hf_…):",
                                     QLineEdit.EchoMode.Password,"")
        if not (ok and text.strip()):return
        key=holo_model.clean(text)
        if not key:
            self._tell("Bu bir Hugging Face anahtarına benzemiyor: hf_ ile başlar ve uzundur. Tamamını kopyaladığından emin ol.");return
        self._tell("Anahtarı Hugging Face'e soruyorum…")
        def work():
            good,said=holo_model.ask_owner(key)
            if good is False:
                self._status.emit(f"Anahtar kaydedilmedi. {said}. huggingface.co/settings/tokens'tan yenisini al (türü: Read).");return
            try:holo_model.save_settings(hf_token=key)
            except Exception as exc:self._status.emit(f"Anahtar kaydedilemedi: {exc}");return
            self._status.emit(f"Anahtar çalışıyor ve kaydedildi (hesap: {said})." if good else f"Anahtar kaydedildi ama denenemedi: {said}.")
        threading.Thread(target=work,daemon=True,name="friday-hf-anahtar").start()

    def model_from_camera(self):
        frame=self._last_rgb
        if frame is None or not self.camera.isChecked():
            self._tell("Önce kamerayı aç ve nesneyi kameraya göster, sonra 'Kameradakini 3D yap'a bas.");return
        try:
            import cv2
            path=Path(__import__("tempfile").gettempdir())/f"friday-holo-{int(time.time())}.png"
            cv2.imwrite(str(path),cv2.cvtColor(cv2.flip(frame,1),cv2.COLOR_RGB2BGR))
        except Exception as exc:
            self._tell(f"Kare kaydedilemedi: {exc}");return
        self._photos([path],"Kameradan model")

    def model_from_photo(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Fotoğraf seç (aynı nesnenin 2-6 fotoğrafı da olur)","","Görüntü (*.png *.jpg *.jpeg *.webp)")
        if paths:self._photos(paths)

    def _photos(self,paths,title=""):
        from core import holo_model
        if not holo_model.token():
            self.ask_hf_token()
            if not holo_model.token():return
        self._start({"mode":"photos","paths":[str(p) for p in paths],"query":title})

    def showEvent(self,event):
        super().showEvent(event);self.timer.start()
        if self.stage is not None:self.stage.recolour();self.stage.active(True)

    def hideEvent(self,event):
        self.stop_camera();self.timer.stop()
        if self.stage is not None:self.stage.active(False)
        if self.note_timer.isActive():self._save_notes()
        super().hideEvent(event)

    def closeEvent(self,event):
        self.stop_camera();self.timer.stop()
        if self.note_timer.isActive():self._save_notes()
        super().closeEvent(event)
