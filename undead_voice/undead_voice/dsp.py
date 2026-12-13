"""Undead Voice Engine - streaming DSP chain (numpy/scipy, float32 mono blocks)."""
import numpy as np
from scipy import signal

SR = 48000


class Biquad:
    def __init__(self, sos):
        self.sos = sos
        self.zi = np.zeros((sos.shape[0], 2))

    def set(self, sos):
        self.sos = sos
        if self.zi.shape[0] != sos.shape[0]:
            self.zi = np.zeros((sos.shape[0], 2))

    def __call__(self, x):
        y, self.zi = signal.sosfilt(self.sos, x, zi=self.zi)
        return y


def _peq(f0, gain_db, q, sr=SR):
    A = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / sr
    al = np.sin(w) / (2 * q)
    b = [1 + al * A, -2 * np.cos(w), 1 - al * A]
    a = [1 + al / A, -2 * np.cos(w), 1 - al / A]
    return signal.tf2sos(b, a)


def _shelf(f0, gain_db, high, sr=SR):
    A = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / sr
    al = np.sin(w) / 2 * np.sqrt(2)
    c, s = np.cos(w), 2 * np.sqrt(A) * al
    if high:
        b = [A * ((A + 1) + (A - 1) * c + s), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - s)]
        a = [(A + 1) - (A - 1) * c + s, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - s]
    else:
        b = [A * ((A + 1) - (A - 1) * c + s), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - s)]
        a = [(A + 1) + (A - 1) * c + s, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - s]
    return signal.tf2sos(b, a)


class PitchShifter:
    """Low-latency dual-tap crossfading delay-line pitch shifter."""

    def __init__(self, win=2400):
        self.win = win
        self.buf = np.zeros(win * 4 + 16384, dtype=np.float64)
        self.n = 0  # absolute sample counter

    def process(self, x, semis):
        ratio = 2 ** (semis / 12)
        N = len(x)
        L = len(self.buf)
        idx = self.n + np.arange(N)
        self.buf[idx % L] = x
        if abs(semis) < 0.01:
            self.n += N
            return x
        W = self.win
        phase = ((idx * (1 - ratio) / W) % 1.0)
        out = np.zeros(N)
        for off in (0.0, 0.5):
            p = (phase + off) % 1.0
            delay = p * W + 2
            pos = idx - delay
            i0 = np.floor(pos).astype(np.int64)
            fr = pos - i0
            s = self.buf[i0 % L] * (1 - fr) + self.buf[(i0 + 1) % L] * fr
            out += s * np.sin(np.pi * p) ** 2
        self.n += N
        return out


class FormantShifter:
    """STFT spectral-envelope warp (shifts resonances without moving pitch)."""

    def __init__(self, n=1024):
        self.n, self.h = n, n // 2
        self.win = np.sqrt(np.hanning(n + 1)[:-1])
        self.inbuf = np.zeros(0)
        self.outacc = np.zeros(n)
        self.pend = np.zeros(0)

    def process(self, x, shift):
        if abs(shift - 1.0) < 0.01:
            self.pend = np.zeros(0)
            self.inbuf = np.zeros(0)
            return x
        self.inbuf = np.concatenate([self.inbuf, x])
        res = []
        n, h = self.n, self.h
        k = np.arange(n // 2 + 1)
        while len(self.inbuf) >= n:
            fr = self.inbuf[:n] * self.win
            X = np.fft.rfft(fr)
            mag = np.abs(X) + 1e-9
            env = np.convolve(mag, np.ones(9) / 9, mode="same") + 1e-9
            wenv = np.interp(k / shift, k, env)
            X = X / env * wenv
            y = np.fft.irfft(X, n) * self.win
            self.outacc[:n] += y
            res.append(self.outacc[:h].copy())
            self.outacc = np.concatenate([self.outacc[h:], np.zeros(h)])
            self.inbuf = self.inbuf[h:]
        out = np.concatenate([self.pend] + res) if res else self.pend
        want = len(x)
        if len(out) < want:  # startup latency: pad
            out = np.concatenate([np.zeros(want - len(out)), out])
        self.pend = out[want:]
        return out[:want]


class Reverb:
    def __init__(self, sr=SR):
        self.combs = [int(sr * t) for t in (0.0297, 0.0371, 0.0411, 0.0437, 0.0533, 0.0617)]
        self.cb = [np.zeros(d) for d in self.combs]
        self.ci = [0] * len(self.combs)
        self.lp = [0.0] * len(self.combs)

    def process(self, x, decay, damp=0.4):
        fb = 0.55 + 0.4 * decay
        out = np.zeros_like(x)
        for j, d in enumerate(self.combs):
            buf, i = self.cb[j], self.ci[j]
            y = np.empty_like(x)
            pos = 0
            while pos < len(x):
                m = min(d - i, len(x) - pos)
                seg = buf[i:i + m].copy()
                y[pos:pos + m] = seg
                buf[i:i + m] = x[pos:pos + m] + seg * fb
                i = (i + m) % d
                pos += m
            self.ci[j] = i
            out += y
        return out / len(self.combs)


class Echo:
    def __init__(self, sr=SR):
        self.d = int(sr * 0.28)
        self.buf = np.zeros(self.d)
        self.i = 0

    def process(self, x, fb=0.35):
        y = np.empty_like(x)
        pos = 0
        while pos < len(x):
            m = min(self.d - self.i, len(x) - pos)
            seg = self.buf[self.i:self.i + m].copy()
            y[pos:pos + m] = seg
            self.buf[self.i:self.i + m] = x[pos:pos + m] + seg * fb
            self.i = (self.i + m) % self.d
            pos += m
        return y


DEFAULT = dict(
    pitch=-6.0, formant=0.85, rasp=0.5, growl=0.3, distortion=0.25, body=4.0,
    resonance=3.0, clarity=3.0, reverb=0.2, echo=0.0, breath=0.15, noise_gate=0.01,
    compression=0.5, gain=1.0,
)


class ZombieChain:
    def __init__(self, sr=SR):
        self.sr = sr
        self.p = dict(DEFAULT)
        self.pitch = PitchShifter()
        self.fmt = FormantShifter()
        self.rev, self.echo = Reverb(sr), Echo(sr)
        self.eq = [Biquad(_shelf(120, 0, False)), Biquad(_peq(600, 0, 1.0)), Biquad(_peq(3000, 0, 1.0))]
        self.hp = Biquad(signal.butter(2, 70, "hp", fs=sr, output="sos"))
        self.rasp_bp = Biquad(signal.butter(2, [1500, 5000], "bp", fs=sr, output="sos"))
        self.breath_bp = Biquad(signal.butter(2, [2500, 8000], "bp", fs=sr, output="sos"))
        self.growl_lp = Biquad(signal.butter(2, 200, "lp", fs=sr, output="sos"))
        self.env = 0.0
        self.rng = np.random.default_rng(1)
        self.t = 0
        self.gain_env = 1.0

    def set_params(self, **kw):
        self.p.update(kw)
        p = self.p
        self.eq[0].set(_shelf(120, p["body"], False))
        self.eq[1].set(_peq(600, p["resonance"], 1.0))
        self.eq[2].set(_peq(3000, p["clarity"], 1.0))

    def process(self, x):
        p = self.p
        x = np.asarray(x, dtype=np.float64)
        N = len(x)
        # noise gate (soft expander)
        lvl = np.sqrt(np.mean(x ** 2) + 1e-12)
        target = 1.0 if lvl > p["noise_gate"] else max(0.0, lvl / max(p["noise_gate"], 1e-6)) ** 2
        g = np.linspace(self.gain_env, target, N)
        self.gain_env = target
        x = x * g
        x = self.hp(x)
        env = np.abs(x)
        dry_env = np.convolve(env, np.ones(64) / 64, mode="same")
        y = self.pitch.process(x, p["pitch"])
        y = self.fmt.process(y, p["formant"])
        # rasp: noise modulated by voice envelope in the 1.5-5k band
        if p["rasp"] > 0:
            noise = self.rasp_bp(self.rng.standard_normal(N))
            y = y + noise * dry_env * p["rasp"] * 6
        # growl: low-frequency amplitude flutter + sub body
        if p["growl"] > 0:
            tt = (self.t + np.arange(N)) / self.sr
            flut = 1 + p["growl"] * 0.6 * np.sign(np.sin(2 * np.pi * 38 * tt)) * 0.5
            sub = self.growl_lp(np.abs(y)) * p["growl"] * 1.5
            y = y * flut + sub
        # distortion
        if p["distortion"] > 0:
            drive = 1 + p["distortion"] * 8
            y = np.tanh(y * drive) / np.tanh(drive) * 0.9
        for f in self.eq:
            y = f(y)
        # breath texture (original synthesized noise, no samples)
        if p["breath"] > 0:
            b = self.breath_bp(self.rng.standard_normal(N)) * p["breath"] * 0.08
            y = y + b * (0.3 + dry_env * 8)
        # compression (feed-forward, per block)
        thr = 0.15
        rms = np.sqrt(np.mean(y ** 2) + 1e-12)
        ratio = 1 + p["compression"] * 5
        if rms > thr:
            y = y * (thr + (rms - thr) / ratio) / rms
        # space
        wet = p["reverb"]
        if wet > 0:
            y = y * (1 - wet * 0.4) + self.rev.process(y, p["reverb"]) * wet * 1.6
        if p["echo"] > 0:
            y = y + self.echo.process(y) * p["echo"]
        y = y * p["gain"]
        y = np.tanh(y * 0.9) / 0.9  # soft limiter, no hard clipping
        self.t += N
        return y.astype(np.float32)


PRESETS = {
    "UNDEAD": dict(pitch=-6, formant=0.85, rasp=0.5, growl=0.3, distortion=0.25, body=4, resonance=3, reverb=0.2),
    "ANCIENT ZOMBIE": dict(pitch=-9, formant=0.78, rasp=0.45, growl=0.5, distortion=0.2, body=6, resonance=2, reverb=0.35, echo=0.15, compression=0.6),
    "DEMONIC UNDEAD": dict(pitch=-11, formant=0.8, rasp=0.6, growl=0.7, distortion=0.55, body=5, resonance=4, reverb=0.3, echo=0.1),
    "ROTTEN": dict(pitch=-4, formant=0.92, rasp=0.85, growl=0.25, distortion=0.4, body=2, resonance=-1, clarity=4, reverb=0.15, breath=0.3),
    "CINEMATIC HORROR": dict(pitch=-3, formant=0.93, rasp=0.2, growl=0.15, distortion=0.08, body=3, resonance=2, clarity=4, reverb=0.25, breath=0.1),
}
