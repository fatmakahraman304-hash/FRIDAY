"""Native Holo Desk: camera stays local, gestures affect this workspace only."""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

import numpy as np
import psutil
from PyQt6.QtCore import QBuffer, Qt, QPointF, QRectF, QTimer, QSaveFile, QIODevice, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF, QBrush
from PyQt6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
    QHBoxLayout, QComboBox, QPlainTextEdit, QFileDialog, QListWidget, QInputDialog, QLineEdit, QMenu)

from core.holo_desk import Hands, SHAPES, mesh, parse_obj, obj_text, project
from gui.theme import C
from gui.style import px_font, btn_css


class FloatingPanel(QFrame):
    def __init__(self, title, parent):
        super().__init__(parent)
        self.setObjectName("holoFloating")
        self.setStyleSheet(f"QFrame#holoFloating {{background:{C.PANEL};border:1px solid {C.PRI_DIM};border-radius:9px;}}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10,7,10,10)
        row = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setFont(px_font(12))
        self.title.setStyleSheet(f"color:{C.PRI};")
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(self.title)
        close = QPushButton("×")
        close.setFixedSize(25,25)
        close.clicked.connect(self.hide)
        row.addWidget(close)
        layout.addLayout(row)
        self.body = layout
        self.resize(265,240)
        self._drag = None

    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton and event.position().y()<37:
            self._drag=event.globalPosition().toPoint()-self.pos()
            self.raise_()

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.place(event.globalPosition().toPoint()-self._drag)

    def mouseReleaseEvent(self,event):
        self._drag=None

    def place(self, point):
        parent=self.parentWidget()
        self.move(max(0,min(parent.width()-self.width(),int(point.x()))),
                  max(0,min(parent.height()-self.height(),int(point.y()))))


class SpatialCanvas(QWidget):
    action = pyqtSignal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(360,280)
        self.setMouseTracking(True)
        self.frame=QImage()
        self.hands=[]
        self.panels=[]
        self.yaw=.45;self.pitch=-.3;self.scale=1.0
        self.offset=np.zeros(2)
        self.mode="Döndür"
        self.vertices,self.faces=mesh()
        self._mouse=None;self._grip=None;self._panel_grip=None
        self.auto_rotate=False

    def reset_view(self):
        self.yaw=.45;self.pitch=-.3;self.scale=1.0
        self.offset=np.zeros(2);self._grip=None;self._panel_grip=None
        self.update()

    def image_rect(self):
        if self.frame.isNull():
            return QRectF(self.rect())
        ratio=min(self.width()/self.frame.width(),self.height()/self.frame.height())
        w,h=self.frame.width()*ratio,self.frame.height()*ratio
        return QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)

    def screen(self, xy):
        r=self.image_rect()
        return QPointF(r.x()+xy[0]*r.width(),r.y()+xy[1]*r.height())

    def ring_items(self, hand):
        centre=self.screen(hand["palm"])
        radius=max(48,min(78,hand["width"]*self.image_rect().width()*1.05))
        margin=radius+23
        visible=self.image_rect()
        centre=QPointF(max(visible.left()+margin,min(visible.right()-margin,centre.x())),
                       max(visible.top()+margin,min(visible.bottom()-margin,centre.y())))
        keys=("Dosyalar","Nesneler","Notlar","Widget","Taşı/Döndür","Sıfırla")
        return [(key,QPointF(centre.x()+math.cos(-math.pi/2+i*math.tau/6)*radius,
                            centre.y()+math.sin(-math.pi/2+i*math.tau/6)*radius)) for i,key in enumerate(keys)]

    def consume_hands(self, hands):
        self.hands=hands
        held=[h for h in hands if h["pinch"]]
        if not held:
            self._grip=None;self._panel_grip=None
            return
        # A pinch selects a ring button or panel header once, never an OS action.
        for hand in held if len(held)==1 else []:
            if not hand["down"]:
                continue
            pointer=self.screen(hand["pointer"])
            # Native widgets take priority over rings painted behind them.
            # A pinch inside a note/file panel must not rotate the model or
            # select an invisible control underneath that panel.
            target=self.childAt(pointer.toPoint())
            while target is not None and target is not self and not isinstance(target,FloatingPanel):
                target=target.parentWidget()
            if isinstance(target,FloatingPanel):
                if pointer.y()<target.y()+37:
                    self._panel_grip=(hand["id"],target,pointer-QPointF(target.pos()))
                    target.raise_()
                else:self._grip=("menu",hand["id"])
                return
            for anchor in hands:
                for key,point in self.ring_items(anchor):
                    if (point-pointer).manhattanLength()<24:
                        self.action.emit(key)
                        self._grip=("menu",hand["id"])
                        return
        if self._panel_grip:
            ident,panel,offset=self._panel_grip
            for hand in held:
                if hand["id"]==ident:
                    panel.place((self.screen(hand["pointer"])-offset).toPoint())
                    return
            self._panel_grip=None
        if self._grip and self._grip[0]=="menu":
            if len(held)==1 and any(h["id"]==self._grip[1] for h in held):
                return
            self._grip=None
        if len(held)==2:
            distance=float(np.linalg.norm(held[0]["pointer"]-held[1]["pointer"]))
            ids=tuple(sorted(h["id"] for h in held))
            if distance<.045:
                self._grip=None;return
            if not self._grip or self._grip[0:2]!=("scale",ids):
                self._grip=("scale",ids,distance,self.scale)
            self.scale=max(.25,min(2.5,self._grip[3]*distance/self._grip[2]))
        else:
            hand=held[0]
            pointer=np.array(hand["pointer"])
            if not self._grip or self._grip[0:2]!=("single",hand["id"]):
                self._grip=("single",hand["id"],pointer,self.yaw,self.pitch,self.offset.copy())
            delta=pointer-self._grip[2]
            if self.mode=="Taşı":
                self.offset=np.clip(self._grip[5]+delta,-.35,.35)
            else:
                self.yaw=self._grip[3]+delta[0]*5
                self.pitch=max(-1.4,min(1.4,self._grip[4]+delta[1]*4))
        self.update()

    def mousePressEvent(self,event):
        if event.button() in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):
            self._mouse=(event.position(),self.yaw,self.pitch,self.offset.copy(),event.button())

    def mouseMoveEvent(self,event):
        if self._mouse:
            start,yaw,pitch,offset,button=self._mouse
            delta=event.position()-start
            if button==Qt.MouseButton.RightButton or self.mode=="Taşı":
                self.offset=np.clip(offset+[delta.x()/self.width(),delta.y()/self.height()],-.35,.35)
            else:
                self.yaw=yaw+delta.x()*.009
                self.pitch=max(-1.4,min(1.4,pitch+delta.y()*.009))
            self.update()

    def mouseReleaseEvent(self,event):
        self._mouse=None

    def wheelEvent(self,event):
        self.scale=max(.25,min(2.5,self.scale*math.exp(event.angleDelta().y()*.001)))
        self.update();event.accept()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor(C.BG))
        if not self.frame.isNull():
            p.drawImage(self.image_rect(),self.frame)
            p.fillRect(self.rect(),QColor(0,8,18,44))
        else:
            grid=QColor(C.BORDER);grid.setAlpha(75)
            p.setPen(QPen(grid,1))
            for x in range(0,self.width(),36):p.drawLine(x,0,x,self.height())
            for y in range(0,self.height(),36):p.drawLine(0,y,self.width(),y)
            p.setFont(px_font(12));p.setPen(QColor(C.TEXT_DIM))
            p.drawText(QRectF(15,15,self.width()-30,30),"Kamera kapalı · Fareyle de kullanabilirsin")
        posed,xy=project(self.vertices,self.yaw,self.pitch,self.scale)
        size=min(self.width(),self.height())*.19
        centre=np.array([self.width()*(.5+self.offset[0]),self.height()*(.50+self.offset[1])])
        pixels=xy*np.array([size,-size])+centre
        tri=posed[self.faces]
        normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        lengths=np.linalg.norm(normals,axis=1)
        normals/=np.maximum(lengths[:,None],1e-8)
        light=np.clip(np.abs(normals@np.array([-.4,.5,.77])),0,1)
        accent=QColor(C.PRI)
        points=[QPointF(*v) for v in pixels]
        shades=[QBrush(QColor.fromRgbF(accent.redF()*(.28+.72*i/31),
            accent.greenF()*(.28+.72*i/31),accent.blueF()*(.28+.72*i/31),.48)) for i in range(32)]
        p.setPen(QPen(QColor(C.PRI_DIM),.65))
        for i in np.argsort(tri[:,:,2].mean(axis=1)):
            if lengths[i]<1e-10:continue
            p.setBrush(shades[int(light[i]*31)])
            p.drawPolygon(QPolygonF([points[j] for j in self.faces[i]]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(C.PRI_DIM),1))
        p.drawEllipse(QRectF(centre[0]-size*1.7,centre[1]+size*1.3,size*3.4,size*.30))
        connections=[(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20)]
        for hand in self.hands:
            p.setPen(QPen(QColor(C.PRI),1.2))
            for a,b in connections:p.drawLine(self.screen(hand["points"][a,:2]),self.screen(hand["points"][b,:2]))
            for key,point in self.ring_items(hand):
                p.setBrush(QColor(C.PANEL));p.setPen(QPen(QColor(C.PRI),1.5))
                p.drawEllipse(point,21,21)
                p.setFont(px_font(8));p.setPen(QColor(C.WHITE))
                short={"Dosyalar":"DOSYA","Nesneler":"3D","Notlar":"NOT","Widget":"CPU","Taşı/Döndür":"TAŞI","Sıfırla":"SIFIR"}[key]
                p.drawText(QRectF(point.x()-23,point.y()-12,46,24),Qt.AlignmentFlag.AlignCenter,short)
            point=self.screen(hand["pointer"])
            p.setBrush(QColor(C.GREEN if hand["pinch"] else C.PRI))
            p.drawEllipse(point,6,6)
        p.end()


class HoloDesk(QWidget):
    back_requested=pyqtSignal()
    _status=pyqtSignal(str)
    _setup_done=pyqtSignal(str)
    _model_done=pyqtSignal(str,str)
    _brought=pyqtSignal(object,str)
    _looked=pyqtSignal(object)
    _named=pyqtSignal(object)

    def __init__(self,parent=None,*,notes_path=None,web=False):
        """web: the full 3D table (gui/holo_stage.py) stands where the light drawing is; without PyQt6-WebEngine the light one stays."""
        super().__init__(parent)
        self.stage=None;self._bringing=None;self._report=None;self._other=0;self._line=[];self._first=None;self._guide=None;self._guide_key=""
        self.setFont(px_font(12))
        self.setStyleSheet(f"""
            QWidget {{background:{C.BG};color:{C.TEXT};}}
            QLabel {{background:transparent;color:{C.TEXT};}}
            QPushButton {{background:{C.PANEL2};color:{C.PRI};border:1px solid {C.BORDER};border-radius: 3px;padding:7px 10px;}}
            QPushButton:hover, QPushButton:checked {{border-color:{C.PRI};background:{C.PANEL};}}
            QComboBox, QPlainTextEdit, QListWidget {{background:{C.PANEL2};color:{C.WHITE};border:1px solid {C.BORDER};padding:6px;}}
        """)
        self._stop=threading.Event();self._thread=None
        self._lock=threading.Lock();self._packet=None;self._generation=0
        self._hands=Hands();self._setup_thread=None
        self._control_paused=False
        self._await_release=False
        self._notes_path=notes_path
        root=QVBoxLayout(self)
        row=QHBoxLayout()
        title=QLabel("FRIDAY / HOLO MASA");title.setFont(px_font(15));row.addWidget(title)
        row.addStretch()
        self.camera=QPushButton("Kamerayı aç");self.camera.setCheckable(True)
        self.camera.toggled.connect(self._camera_changed);row.addWidget(self.camera)
        self.setup=QPushButton("El takibini kur");self.setup.clicked.connect(self._install);row.addWidget(self.setup)
        # realistic models: the current camera frame or a photo → Hugging Face → textured GLB
        self.scan3d=QPushButton("Kameradakini 3D yap");self.scan3d.setToolTip("Kameradaki nesneyi gerçekçi 3D modele çevirir (Hugging Face)")
        self.scan3d.clicked.connect(self.model_from_camera);row.addWidget(self.scan3d)
        self.photo3d=QPushButton("Fotoğraftan 3D");self.photo3d.clicked.connect(self.model_from_photo);row.addWidget(self.photo3d)
        self.hfkey=QPushButton("Hugging Face anahtarı");self.hfkey.clicked.connect(self.ask_hf_token);row.addWidget(self.hfkey)
        self.keys=QPushButton("Anahtarlar");self.keys.hide();row.addWidget(self.keys)
        back=QPushButton("CORE’a dön");back.clicked.connect(self.back_requested);row.addWidget(back)
        root.addLayout(row)
        self.canvas=SpatialCanvas();root.addWidget(self.canvas,1)
        self.status=QLabel("Kamera yalnızca bu düğmeyle açılır. Görüntü yalnız 'Kameradakini 3D yap' basılınca Hugging Face'e gönderilir.")
        self.status.setWordWrap(True);self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setFont(px_font(11));root.addWidget(self.status)
        self._status.connect(self._tell)
        self._brought.connect(self._put)
        self._looked.connect(self._second)
        self._named.connect(lambda go:go())
        self._setup_done.connect(self._installed)
        self._model_done.connect(self._model_ready)
        self._model_thread=None;self._last_rgb=None;self.last_model=None
        dock=QHBoxLayout()
        for name in ("Dosyalar","Nesneler","Notlar","Widget","Sıfırla"):
            b=QPushButton(name);b.setStyleSheet(btn_css("dim", align="center"));b.setMinimumHeight(32);b.clicked.connect(lambda checked=False,name=name:self.action(name));dock.addWidget(b)
        self.mode=QComboBox();self.mode.addItems(["Döndür","Taşı"])
        self.mode.currentTextChanged.connect(self._mode);dock.addWidget(self.mode)
        self.pause=QPushButton("El kontrolünü duraklat")
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self._pause_hand_control)
        dock.addWidget(self.pause)
        root.addLayout(dock)
        self._dock=dock
        self.canvas.action.connect(self.action)
        self._panels={}
        self._build_panels()
        self.timer=QTimer(self);self.timer.setInterval(33);self.timer.timeout.connect(self._tick)
        self.note_timer=QTimer(self);self.note_timer.setSingleShot(True);self.note_timer.setInterval(600)
        self.note_timer.timeout.connect(self._save_notes)
        self.notes.textChanged.connect(lambda:self.note_timer.start())
        self._last_stats=0
        self._last_packet=0
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().aboutToQuit.connect(self.stop_camera)
        if web:self._raise_stage(root,row)

    # ── the full 3D table (web/holo) ───────────────────────────────────────
    def _raise_stage(self,root,row):
        from gui import holo_stage
        if not holo_stage.available():
            self.status.setText("Gerçekçi 3D masa için PyQt6-WebEngine gerekiyor; şimdilik sade görünüm açık. Güncelleme sırasında kurulur.")
            return
        self.stage=holo_stage.HoloStage(self)
        self.stage.said.connect(self._stage_said)
        self.canvas.hide();self.status.hide();self.hfkey.hide()
        for i in range(self._dock.count()):
            w=self._dock.itemAt(i).widget()
            if w is not None and w is not self.pause:w.hide()
        self._dock.removeWidget(self.pause);row.insertWidget(row.indexOf(self.setup)+1,self.pause)
        menu=QMenu(self.keys)
        menu.addAction("Hugging Face anahtarı (gerçekçi model üretir)",self.ask_hf_token)
        menu.addAction("Sketchfab anahtarı (daha çok hazır model)",self.ask_sketchfab_token)
        self.tencent=menu.addAction("Hunyuan3D'yi de kullan (Tencent koşulları)");self.tencent.setCheckable(True)
        from core import holo_model
        self.tencent.setChecked(holo_model.tencent_allowed());self.tencent.triggered.connect(self.ask_tencent)
        self.keys.setMenu(menu);self.keys.show()
        root.insertWidget(root.indexOf(self.canvas),self.stage,1)
        self.setAcceptDrops(True);self.stage.view.setAcceptDrops(False)
        self.stage.note(self.notes.toPlainText(),self.notes.isReadOnly())
        from core import holo_engine
        self.stage.put({**holo_engine.ready("cekirdek"),"intro":True})

    def _tell(self,text):
        self.status.setText(text)
        if self.stage is not None:
            if self._bringing:self.stage.work(text)
            else:self.stage.say(text)

    def bring(self,params,report=None):
        """Starts bringing a thing to the table. Returns "" or why it did not start; report(result) comes on the Qt thread
        when the thing stands there, or could not be brought."""
        if self.stage is None:return "Bunun için PyQt6-WebEngine gerekiyor (pip install PyQt6-WebEngine)."
        if params.get("mode")=="save":return self._save(params,report)
        if params.get("mode")=="name_parts":return self._name_now(report)
        if params.get("mode") in ("find_parts","dress") and not params.get("path"):return self._with_file(params,report)
        if params.get("mode") in ("howto","replan","detail"):return self._guide_bring(params,report)
        if params.get("mode")=="again" and not params.get("key"):params={**params,"key":str(self.stage.state.get("key") or "")}
        if self._bringing and params.get("mode") in ("change","undo","adjust"):      # said one after another: done one after another
            if len(self._line)>=12:return "Sırada çok değişiklik var; bunlar bitince yenisini söyle."
            self._line.append((dict(params),report));return ""
        if self._bringing:return f"Şu an “{self._bringing}” hazırlanıyor; bitince yenisini getiririm."
        mode=params.get("mode","show");said=str(params.get("query") or "").strip();now=self._other
        self._bringing=said or {"next":"başka model","blender":"Blender projesi","undo":"önceki hali","adjust":"ayar","make":"resimdeki nesne","find_parts":"gerçek parçaları","photos":"fotoğraftaki nesne","again":"başka motorla aynısı","inside":"parçanın içi","outside":"bütün hali"}.get(mode,"dosya")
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
            done({"ok":False,"error":"Bunun için PyQt6-WebEngine gerekiyor (pip install PyQt6-WebEngine)."});return
        if params.get("do")=="engines":self._engines()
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
        elif name in ("find_parts","name_parts","again"):self._start({"mode":name})
        elif name=="dress":self._start({"mode":"dress","query":str(said.get("q",""))[:400]})
        elif name=="engines":self._engines()
        elif name in ("engine","page"):self._engine_said(name,said)
        elif name=="state":self._guide_follow()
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
        elif name=="note" and not self.notes.isReadOnly():self.notes.setPlainText(str(said.get("text","")))
        elif name in ("thumb","shot"):self._picture(name,said)
        elif name=="error":self.stage.say(str(said.get("text","")))
        elif name=="broken":self._no_stage(str(said.get("text","")))

    def _start(self,params):
        why=self.bring(params)
        if why:self.stage.say(why)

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

    def _no_stage(self,why):
        """This computer cannot draw the full table: the light one takes its place, and says so."""
        if self.stage is None:return
        stage,self.stage=self.stage,None
        for done in list(stage._done.values()):done({"error":"3D masa bu bilgisayarda açılamadı."})
        stage.hide();stage.deleteLater();self._bringing=None;self._first=None
        line,self._line=self._line,[]
        for params,report in line:
            if report:report({"asked":params.get("query",""),"error":"3D masa bu bilgisayarda açılamadı."})
        self.canvas.show();self.status.show()
        for i in range(self._dock.count()):
            if self._dock.itemAt(i).widget() is not None:self._dock.itemAt(i).widget().show()
        self.status.setText(f"Gerçekçi 3D masa bu bilgisayarda açılamadı ({why[:120]}); sade görünüm açık.")

    def dragEnterEvent(self,event):
        from core.holo_engine import OPENS
        urls=event.mimeData().urls()
        if self.stage is not None and urls and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).suffix.lower() in OPENS:event.acceptProposedAction()

    def dropEvent(self,event):
        self._start({"mode":"file","path":event.mimeData().urls()[0].toLocalFile()});event.acceptProposedAction()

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

    def _build_panels(self):
        def panel(name,x,y):
            item=FloatingPanel(name,self.canvas);item.move(x,y);item.hide()
            self._panels[name]=item;self.canvas.panels.append(item);return item.body
        body=panel("Nesneler",12,55)
        shapes=QComboBox();shapes.addItems(["Çekirdek","Küp","Küre","Piramit"])
        shapes.currentTextChanged.connect(self.set_shape);body.addWidget(shapes)
        for title,callback in [("OBJ aç",self.open_obj),("OBJ kaydet",self.save_obj)]:
            button=QPushButton(title);button.clicked.connect(callback);body.addWidget(button)
        self.auto=QPushButton("Otomatik döndür");self.auto.setCheckable(True)
        self.auto.toggled.connect(lambda on:setattr(self.canvas,"auto_rotate",on));body.addWidget(self.auto)
        body.addWidget(QLabel("Tek çimdik: döndür/taşı\nİki çimdik: ölçekle\nPanel başlığını tut: sürükle"))
        body=panel("Notlar",300,65)
        self.notes=QPlainTextEdit();self.notes.setPlaceholderText("Yerel notların…");body.addWidget(self.notes)
        from memory.continuity import data_dir
        self.note_path=Path(self._notes_path) if self._notes_path else data_dir()/"holo-desk"/"notes.json"
        try:
            if self.note_path.exists():
                if self.note_path.stat().st_size>=200000:raise ValueError("Not dosyası boyut sınırını aşıyor.")
                data=json.loads(self.note_path.read_text(encoding="utf-8"))
                if not isinstance(data,dict) or not isinstance(data.get("notes"),str):raise ValueError("Not dosyası biçimi geçersiz.")
                self.notes.setPlainText(data["notes"])
        except (OSError,ValueError,AttributeError):
            self.notes.setReadOnly(True)
            self.status.setText("Not dosyası okunamadı; üzerine yazılmayacak. Dosyayı yedekleyip kontrol et.")
        body=panel("Widget",300,310)
        self.telemetry=QLabel();self.telemetry.setFont(px_font(15));body.addWidget(self.telemetry)
        body.addWidget(QLabel("Canlı sistem değerleri\nHolo Masa içindeki işlemler yereldir."))
        body=panel("Dosyalar",12,310)
        folder=QPushButton("Klasör seç");folder.clicked.connect(self.open_folder);body.addWidget(folder)
        self.files=QListWidget();self.files.itemDoubleClicked.connect(self.preview_file);body.addWidget(self.files)
        self.file_note=QLabel("OBJ dosyasına çift tıkla. Dosya çalıştırılmaz.");self.file_note.setWordWrap(True);body.addWidget(self.file_note)
        self._folder=None

    def _mode(self,name):
        self.canvas.mode=name;self.canvas._grip=None

    def _pause_hand_control(self,paused):
        self._control_paused=bool(paused)
        self._await_release=not paused
        self._hands=Hands()
        self.canvas.consume_hands([]);self.canvas.update()
        if self.stage is not None:self.stage.hands([])
        self.pause.setText("El kontrolünü sürdür" if paused else "El kontrolünü duraklat")
        self._tell("El kontrolü duraklatıldı. Kamera durumu değişmedi; fareyle kullanabilirsin." if paused
            else "El kontrolü açık. Önce parmaklarını ayır, ardından çimdikle tut.")

    def action(self,name):
        if name=="Sıfırla":self.canvas.reset_view()
        elif name=="Taşı/Döndür":self.mode.setCurrentIndex(1-self.mode.currentIndex())
        elif name in self._panels:
            item=self._panels[name];item.setVisible(not item.isVisible());item.place(item.pos());item.raise_()

    def set_shape(self,name):
        if name not in ("Çekirdek","Küp","Küre","Piramit"):
            raise ValueError("Bilinmeyen nesne")
        self.canvas.vertices,self.canvas.faces=mesh(name)
        self.canvas.reset_view()
        if self.stage is not None:
            from core import holo_engine
            self.stage.put(holo_engine.ready("cekirdek") if name=="Çekirdek" else holo_engine._drawn({"title":name,"parts":[{"name":name,"shapes":[{**SHAPES[name],"mat":"titanium"}]}]}))

    def show_obj_text(self,text):
        """An OBJ written elsewhere, on whichever table is open."""
        vertices,faces=parse_obj(text)
        self.canvas.vertices,self.canvas.faces=vertices,faces;self.canvas.reset_view()
        if self.stage is not None:
            from core import holo_engine
            path=holo_engine.folder()/"son-obj.obj"
            self._atomic(path,obj_text(vertices,faces).encode("utf-8"));self.stage.put({"kind":"obj","file":str(path),"title":"3D nesne"})

    def reset_view(self):
        self.canvas.reset_view()
        if self.stage is not None:self.stage.command({"do":"reset"},lambda _r:None)

    def open_obj(self):
        path,_=QFileDialog.getOpenFileName(self,"3D nesne aç","","Wavefront OBJ (*.obj)")
        if path:self._load_obj(Path(path))

    def _load_obj(self,path):
        try:
            if path.stat().st_size>2000000:raise ValueError("OBJ en fazla 2 MB olabilir.")
            vertices,faces=parse_obj(path.read_text(encoding="utf-8"))
            self.canvas.vertices,self.canvas.faces=vertices,faces
            self.canvas.reset_view();self.status.setText(f"OBJ açıldı: {path.name} · {len(faces)} üçgen")
        except (OSError,ValueError,UnicodeError) as exc:self.status.setText(f"OBJ açılamadı: {exc}")

    def save_obj(self):
        path,_=QFileDialog.getSaveFileName(self,"3D nesneyi kaydet","friday-nesne.obj","Wavefront OBJ (*.obj)")
        if not path:return
        try:
            self._atomic(Path(path),obj_text(self.canvas.vertices,self.canvas.faces).encode("utf-8"))
            self.status.setText("OBJ kaydedildi. Yazıcı işlemi yapılmadı.")
        except OSError as exc:self.status.setText(f"OBJ kaydedilemedi: {exc}")

    @staticmethod
    def _atomic(path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        output=QSaveFile(str(path))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data)!=len(data) or not output.commit():
            raise OSError("Dosya güvenli biçimde yazılamadı; önceki içerik korundu.")

    def _save_notes(self):
        if self.notes.isReadOnly():return
        data=json.dumps({"notes":self.notes.toPlainText()},ensure_ascii=False).encode("utf-8")
        if len(data)>200000:
            self.status.setText("Notlar 200 KB sınırını aştı; son kaydedilen içerik korunuyor.");return
        try:self._atomic(self.note_path,data)
        except OSError as exc:self.status.setText(str(exc))

    def open_folder(self):
        path=QFileDialog.getExistingDirectory(self,"Holo Masa klasörü")
        if not path:return
        self._folder=Path(path);self.files.clear()
        try:
            entries=sorted(self._folder.iterdir(),key=lambda p:p.name.casefold())[:200]
            self.files.addItems([p.name for p in entries if p.is_file()])
        except OSError as exc:self.file_note.setText(str(exc))

    def preview_file(self,item):
        if self._folder is None:return
        path=self._folder/item.text()
        if path.suffix.lower()==".obj":self._load_obj(path)
        else:
            try:self.file_note.setText(f"{path.name} · {path.stat().st_size:,} bayt. Dosya çalıştırılmadı.")
            except OSError as exc:self.file_note.setText(str(exc))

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
        self.canvas.frame=QImage();self.canvas.consume_hands([]);self._hands=Hands();self.canvas.update()
        if self.stage is not None:self.stage.hands([]);self.stage.frame(None)

    def _camera_loop(self,stop,generation):
        camera=None;tracker=None
        try:
            import cv2
            from actions.screen_processor import _cv2_backend,_get_camera_index
            try:
                from core.holo_desk import HandTracker
                tracker=HandTracker()
            except Exception as exc:self._status.emit(f"Kamera yerel önizleme · El takibi hazır değil: {exc}")
            if stop.is_set() or generation!=self._generation:return
            camera=cv2.VideoCapture(_get_camera_index(),_cv2_backend())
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
                picture=QImage(rgb.data,w,h,w*3,QImage.Format.Format_RGB888)
                if self.stage is None:self.canvas.frame=picture.copy()
                elif not self.stage._frame_busy:
                    out=QBuffer();out.open(QIODevice.OpenModeFlag.WriteOnly);picture.save(out,"JPG",72)
                    self.stage.frame(bytes(out.data()))
                self._last_rgb=rgb
                filtered=[] if self._control_paused else self._hands.update(values,aspect=w/h)
                if self._await_release:
                    if any(h["pinch"] for h in filtered):
                        filtered=[]
                    elif filtered:
                        self._await_release=False
                if self.stage is not None:
                    self.canvas.hands=filtered;self.stage.hands(filtered)
                else:self.canvas.consume_hands(filtered);self.canvas.update()
        if self.canvas.auto_rotate:
            self.canvas.yaw+=.012;self.canvas.update()
        now=time.monotonic()
        if self.canvas.hands and now-self._last_packet>.45:
            self.canvas.consume_hands([]);self.canvas.update()
            if self.stage is not None:self.stage.hands([])
        if now-self._last_stats>1:
            self._last_stats=now
            self.telemetry.setText(time.strftime("%H:%M:%S")+f"\nCPU %{psutil.cpu_percent():.0f}\nRAM %{psutil.virtual_memory().percent:.0f}")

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
        self._start_model(path)

    def model_from_photo(self):
        if self.stage is not None:
            paths,_=QFileDialog.getOpenFileNames(self,"Fotoğraf seç (aynı nesnenin 2-6 fotoğrafı da olur)","","Görüntü (*.png *.jpg *.jpeg *.webp)")
            if paths:self._photos(paths)
            return
        path,_=QFileDialog.getOpenFileName(self,"Fotoğraf seç","","Görüntü (*.png *.jpg *.jpeg *.webp)")
        if path:self._start_model(Path(path))

    def _photos(self,paths,title=""):
        from core import holo_model
        if not holo_model.token():
            self.ask_hf_token()
            if not holo_model.token():return
        self._start({"mode":"photos","paths":[str(p) for p in paths],"query":title})

    def _start_model(self,image):
        from core import holo_model
        if self.stage is not None:self._photos([image],"Kameradan model");return
        if self._model_thread and self._model_thread.is_alive():
            self._tell("Bir model zaten üretiliyor; bitince yenisini başlat.");return
        if not holo_model.token():
            self.ask_hf_token()
            if not holo_model.token():return
        self.scan3d.setEnabled(False);self.photo3d.setEnabled(False)
        self._tell("Bu kare Hugging Face'e gönderiliyor; gerçekçi 3D model hazırlanıyor…")
        def work():
            try:
                out=holo_model.generate(image,log=self._status.emit)
                self._model_done.emit(str(out),"")
            except Exception as exc:
                self._model_done.emit("",str(exc))
        self._model_thread=threading.Thread(target=work,daemon=True,name="friday-holo-model");self._model_thread.start()

    def _model_ready(self,path,error):
        from core import holo_model
        self.scan3d.setEnabled(True);self.photo3d.setEnabled(True)
        if error:
            self._tell(f"3D model üretilemedi: {error}");return
        try:
            v,f=holo_model.simplify(*holo_model.load_any(path))
            self.canvas.vertices,self.canvas.faces=v,f;self.canvas.reset_view()
            self.last_model=Path(path)
            self.status.setText(f"Gerçekçi model hazır: {Path(path).name} (Blender için {Path(path).parent}). "
                                f"Holo Masa'da {len(f)} üçgenlik önizleme — ellerinle döndür, taşı, büyüt.")
        except Exception as exc:
            self.status.setText(f"Model kaydedildi ({path}) ama önizlenemedi: {exc}")

    def showEvent(self,event):
        super().showEvent(event);self.timer.start()
        if self.stage is not None:self.stage.recolour();self.stage.active(True)

    def hideEvent(self,event):
        self.stop_camera();self.timer.stop()
        if self.stage is not None:self.stage.active(False)
        if self.note_timer.isActive():self.note_timer.stop();self._save_notes()
        super().hideEvent(event)

    def closeEvent(self,event):
        self.stop_camera();self.timer.stop()
        if self.note_timer.isActive():self.note_timer.stop();self._save_notes()
        super().closeEvent(event)
