import json, os, threading, time, logging, numpy as np, sounddevice as sd
from dsp import ZombieChain, PRESETS, DEFAULT, SR

APPDIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "UndeadVoiceEngine")
os.makedirs(APPDIR, exist_ok=True)
logging.basicConfig(filename=os.path.join(APPDIR, "app.log"), level=logging.INFO)
CFG, PRE = os.path.join(APPDIR, "settings.json"), os.path.join(APPDIR, "presets.json")

def load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default

def save(path, data):
    json.dump(data, open(path, "w"), indent=2)

def list_devices():
    ins, outs = [], []
    for i, d in enumerate(sd.query_devices()):
        api = sd.query_hostapis(d["hostapi"])["name"]
        if "MME" in api or "WDM" in api:  # skip legacy duplicates
            continue
        if d["max_input_channels"] > 0: ins.append((i, f'{d["name"]} [{api}]'))
        if d["max_output_channels"] > 0: outs.append((i, f'{d["name"]} [{api}]'))
    return ins, outs

class Engine:
    """mic -> (AI stage, optional) -> ZombieChain -> virtual mic (+ optional monitor)."""
    def __init__(self):
        self.chain = ZombieChain()
        self.in_dev = self.out_dev = self.mon_dev = None
        self.mic_gain, self.block = 1.0, 480
        self.in_lvl = self.out_lvl = 0.0
        self.wave = np.zeros(2048, dtype=np.float32)
        self.running, self.status, self.proc_ms = False, "Stopped", 0.0
        self.bypass = False
        self._t = None

    def start(self):
        if self.running: return
        if self.in_dev is None or self.out_dev is None:
            self.status = "Select input and output (virtual mic) device"; return
        if self.in_dev == self.out_dev:
            self.status = "Feedback risk: input and output are the same device"; return
        self.running = True
        self._t = threading.Thread(target=self._run, daemon=True); self._t.start()

    def stop(self):
        self.running = False
        if self._t: self._t.join(2)
        self.status = "Stopped"

    def _run(self):
        while self.running:  # auto-recover from device loss
            try:
                with sd.InputStream(device=self.in_dev, samplerate=SR, channels=1, blocksize=self.block, dtype="float32", latency="low") as i, \
                     sd.OutputStream(device=self.out_dev, samplerate=SR, channels=2, blocksize=self.block, dtype="float32", latency="low") as o:
                    mon = sd.OutputStream(device=self.mon_dev, samplerate=SR, channels=2, blocksize=self.block, dtype="float32") if self.mon_dev is not None else None
                    if mon: mon.start()
                    self.status = "Running"
                    while self.running:
                        x, _ = i.read(self.block)
                        x = x[:, 0] * self.mic_gain
                        t0 = time.perf_counter()
                        y = x if self.bypass else self.chain.process(x)
                        self.proc_ms = 0.9 * self.proc_ms + 0.1 * (time.perf_counter() - t0) * 1000
                        self.in_lvl, self.out_lvl = float(np.abs(x).max()), float(np.abs(y).max())
                        self.wave = np.roll(self.wave, -len(y)); self.wave[-len(y):] = y
                        st = np.repeat(y[:, None], 2, 1)
                        o.write(st)
                        if mon: mon.write(st)
            except Exception as e:
                logging.exception("audio error"); self.status = f"Device error, retrying: {e}"[:90]; time.sleep(1.5)

    def latency_ms(self):
        return 2 * self.block / SR * 1000 + self.proc_ms + 2 * 10  # capture + playback buffers + device est.
