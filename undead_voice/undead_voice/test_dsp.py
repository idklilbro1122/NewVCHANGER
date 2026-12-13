import time, numpy as np
from dsp import *
sr=SR; B=480  # 10 ms blocks
t=np.arange(sr*3)/sr
# synthetic "voice": 140 Hz harmonic stack with syllable envelope
x=sum(np.sin(2*np.pi*140*k*t)/k for k in range(1,15))*0.2*(0.5+0.5*np.sin(2*np.pi*3*t))
def f0(sig):
    seg=sig[sr:2*sr]; ac=np.correlate(seg,seg,'full')[len(seg)-1:]
    lo,hi=int(sr/400),int(sr/50); return sr/(lo+np.argmax(ac[lo:hi]))
for name,pr in PRESETS.items():
    c=ZombieChain(); c.set_params(**pr)
    t0=time.perf_counter(); out=np.concatenate([c.process(x[i:i+B]) for i in range(0,len(x)-B,B)]); dt=time.perf_counter()-t0
    assert np.isfinite(out).all()
    print(f"{name:17s} f0 {f0(x):5.1f}->{f0(out):5.1f} Hz  peak {np.abs(out).max():.2f}  cpu {dt/3*100:4.1f}% of realtime")
