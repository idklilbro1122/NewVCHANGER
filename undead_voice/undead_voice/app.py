import sys, numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from engine import *
from dsp import PRESETS, DEFAULT

QSS = """
* { font-family:'Segoe UI'; color:#e8dede; }
QMainWindow,QWidget#bg { background:#0b0809; }
QListWidget { background:#120c0d; border:none; font-size:15px; }
QListWidget::item { padding:14px; } QListWidget::item:selected { background:#3a0a10; border-left:3px solid #c0111f; }
QPushButton { background:#240a0e; border:1px solid #6b0f18; padding:9px 18px; border-radius:6px; }
QPushButton:hover { background:#5a0c15; } QPushButton#go { background:#9b0d1a; font-weight:bold; font-size:15px; }
QComboBox,QLineEdit { background:#150d0e; border:1px solid #4a1015; padding:6px; border-radius:4px; }
QSlider::groove:horizontal { height:5px; background:#2a1215; border-radius:2px; }
QSlider::sub-page:horizontal { background:#b0101f; border-radius:2px; }
QSlider::handle:horizontal { background:#ff3040; width:14px; margin:-6px 0; border-radius:7px; }
QProgressBar { background:#150d0e; border:none; height:10px; border-radius:5px; } QProgressBar::chunk { background:#c0111f; border-radius:5px; }
"""
RANGES = {"pitch": (-14, 6, 1), "formant": (0.6, 1.3, 100), "rasp": (0, 1, 100), "growl": (0, 1, 100), "distortion": (0, 1, 100),
          "body": (-6, 12, 1), "resonance": (-6, 10, 1), "clarity": (-6, 10, 1), "reverb": (0, 1, 100), "echo": (0, 1, 100),
          "breath": (0, 1, 100), "compression": (0, 1, 100), "noise_gate": (0, 0.05, 1000), "gain": (0.2, 2.5, 100)}

class Wave(QtWidgets.QWidget):
    def __init__(s, eng): super().__init__(); s.e = eng; s.setMinimumHeight(140)
    def paintEvent(s, _):
        p = QtGui.QPainter(s); p.setRenderHint(QtGui.QPainter.Antialiasing); p.fillRect(s.rect(), QColor("#100a0b"))
        w, h = s.width(), s.height(); d = s.e.wave[::max(1, len(s.e.wave) // w)]
        pts = [QtCore.QPointF(i * w / len(d), h / 2 - v * h * 0.9) for i, v in enumerate(d)]
        p.setPen(QtGui.QPen(QColor("#e01b2c"), 1.6)); p.drawPolyline(pts)
QColor = QtGui.QColor

class Win(QtWidgets.QMainWindow):
    def __init__(s):
        super().__init__(); s.setWindowTitle("UNDEAD VOICE ENGINE"); s.resize(1050, 700)
        s.e = Engine(); s.cfg = load(CFG, {}); s.user = load(PRE, {}); s.params = dict(DEFAULT); s.sl = {}
        root = QtWidgets.QWidget(objectName="bg"); s.setCentralWidget(root); h = QtWidgets.QHBoxLayout(root)
        s.nav = QtWidgets.QListWidget(); s.nav.setFixedWidth(190)
        s.pages = QtWidgets.QStackedWidget()
        for n, f in [("DASHBOARD", s.dash), ("VOICE LAB", s.lab), ("PRESETS", s.presets), ("AUDIO SETTINGS", s.audio), ("AI ENGINE", s.ai)]:
            s.nav.addItem(n); s.pages.addWidget(f())
        s.nav.currentRowChanged.connect(s.pages.setCurrentIndex); s.nav.setCurrentRow(0)
        h.addWidget(s.nav); h.addWidget(s.pages, 1)
        s.apply_preset(s.cfg.get("preset", "UNDEAD"))
        t = QtCore.QTimer(s); t.timeout.connect(s.tick); t.start(33)
        s.tray = QtWidgets.QSystemTrayIcon(s.windowIcon(), s); s.tray.show()  # engine thread keeps running when hidden

    def closeEvent(s, ev):
        s.cfg.update(preset=s.active, in_dev=s.e.in_dev, out_dev=s.e.out_dev); save(CFG, s.cfg); s.e.stop(); ev.accept()

    def dash(s):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
        s.wv = Wave(s.e); s.mi, s.mo = QtWidgets.QProgressBar(), QtWidgets.QProgressBar()
        s.st = QtWidgets.QLabel("Stopped"); s.lat = QtWidgets.QLabel(""); s.pl = QtWidgets.QLabel("", styleSheet="font-size:20px;color:#ff3040")
        s.go = QtWidgets.QPushButton("START ENGINE", objectName="go"); s.go.clicked.connect(s.toggle)
        s.byp = QtWidgets.QCheckBox("Bypass (hear original)"); s.byp.toggled.connect(lambda v: setattr(s.e, "bypass", v))
        for x in (s.pl, s.wv, QtWidgets.QLabel("Mic level"), s.mi, QtWidgets.QLabel("Processed level"), s.mo, s.st, s.lat, s.byp, s.go): l.addWidget(x)
        return w

    def slider(s, k, lay):
        lo, hi, sc = RANGES[k]; sl = QtWidgets.QSlider(QtCore.Qt.Horizontal); sl.setRange(int(lo * sc), int(hi * sc))
        lab = QtWidgets.QLabel(); lab.setFixedWidth(60)
        def ch(v): s.params[k] = v / sc; lab.setText(f"{v / sc:.2f}"); s.e.chain.set_params(**{k: v / sc})
        sl.valueChanged.connect(ch); s.sl[k] = (sl, sc); r = QtWidgets.QHBoxLayout()
        n = QtWidgets.QLabel(k.replace("_", " ").upper()); n.setFixedWidth(120)
        for x in (n, sl, lab): r.addWidget(x)
        lay.addLayout(r)

    def lab(s):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
        for k in RANGES: s.slider(k, l)
        return w

    def presets(s):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); s.pl_list = QtWidgets.QListWidget(); s.refresh()
        s.pl_list.itemClicked.connect(lambda i: s.apply_preset(i.text()))
        s.nm = QtWidgets.QLineEdit(placeholderText="New preset name"); sv = QtWidgets.QPushButton("Save current as preset"); dl = QtWidgets.QPushButton("Delete selected")
        sv.clicked.connect(s.save_preset); dl.clicked.connect(s.del_preset)
        for x in (s.pl_list, s.nm, sv, dl): l.addWidget(x)
        return w

    def refresh(s):
        s.pl_list.clear(); s.pl_list.addItems(list(PRESETS) + list(s.user))

    def apply_preset(s, n):
        d = dict(DEFAULT); d.update(PRESETS.get(n) or s.user.get(n) or {}); s.active = n
        for k, v in d.items():
            if k in s.sl: sl, sc = s.sl[k]; sl.setValue(int(v * sc))
        s.pl.setText(f"ACTIVE: {n}")

    def save_preset(s):
        n = s.nm.text().strip()
        if n and n not in PRESETS: s.user[n] = dict(s.params); save(PRE, s.user); s.refresh()

    def del_preset(s):
        i = s.pl_list.currentItem()
        if i and i.text() in s.user: del s.user[i.text()]; save(PRE, s.user); s.refresh()

    def audio(s):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); ins, outs = list_devices()
        def combo(items, key, setter, allow_none=False):
            c = QtWidgets.QComboBox()
            if allow_none: c.addItem("(none)", None)
            for i, n in items: c.addItem(n, i)
            if s.cfg.get(key) is not None:
                ix = c.findData(s.cfg[key]); c.setCurrentIndex(max(ix, 0))
            c.currentIndexChanged.connect(lambda _: setter(c.currentData())); setter(c.currentData()); return c
        vm = [o for o in outs if "cable" in o[1].lower() or "voicemeeter" in o[1].lower()]
        l.addWidget(QtWidgets.QLabel("Input microphone")); l.addWidget(combo(ins, "in_dev", lambda v: setattr(s.e, "in_dev", v)))
        l.addWidget(QtWidgets.QLabel("Output -> virtual mic cable (pick 'CABLE Input')")); l.addWidget(combo(vm or outs, "out_dev", lambda v: setattr(s.e, "out_dev", v)))
        l.addWidget(QtWidgets.QLabel("Monitor (headphones, optional - never your speakers if using open mic)")); l.addWidget(combo(outs, "mon", lambda v: setattr(s.e, "mon_dev", v), True))
        g = QtWidgets.QSlider(QtCore.Qt.Horizontal); g.setRange(20, 300); g.setValue(100); g.valueChanged.connect(lambda v: setattr(s.e, "mic_gain", v / 100))
        l.addWidget(QtWidgets.QLabel("Mic gain")); l.addWidget(g)
        if not vm: l.addWidget(QtWidgets.QLabel("VB-CABLE not detected. Install it from vb-audio.com/Cable, then restart this app."))
        l.addStretch(); return w

    def ai(s):
        w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w); import os
        mp = os.path.join(APPDIR, "models"); os.makedirs(mp, exist_ok=True); found = [f for f in os.listdir(mp) if f.endswith((".pth", ".onnx"))]
        try:
            import torch; dev = "CUDA GPU" if torch.cuda.is_available() else "CPU (torch installed)"
        except Exception: dev = "torch not installed"
        l.addWidget(QtWidgets.QLabel(f"Compute: {dev}\nModel folder: {mp}\nModels found: {found or 'none'}\n\nAI conversion status: NOT ACTIVE. The live voice currently uses the DSP chain only.\nSee README, section 'Adding RVC'."))
        l.addStretch(); return w

    def toggle(s):
        if s.e.running: s.e.stop(); s.go.setText("START ENGINE")
        else: s.e.start(); s.go.setText("STOP ENGINE")

    def tick(s):
        s.mi.setValue(int(min(1, s.e.in_lvl) * 100)); s.mo.setValue(int(min(1, s.e.out_lvl) * 100))
        s.st.setText(f"Engine: {s.e.status}   DSP time: {s.e.proc_ms:.2f} ms/block"); s.lat.setText(f"Estimated latency: ~{s.e.latency_ms():.0f} ms (estimate, not measured)"); s.wv.update()

if __name__ == "__main__":
    a = QtWidgets.QApplication(sys.argv); a.setStyleSheet(QSS); w = Win(); w.show(); sys.exit(a.exec())
