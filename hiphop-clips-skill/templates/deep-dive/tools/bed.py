"""Original synthesized music bed (no third-party material).

usage: bed.py <post-dir> [seconds]   (writes <post-dir>/source/bed.wav; build_deep.py copies it into assets/)
"""
import numpy as np, wave, sys
from pathlib import Path
if len(sys.argv) < 2:
    raise SystemExit(__doc__)
OUT = Path(sys.argv[1]).expanduser().resolve() / "source/bed.wav"
sr = 44100; dur = float(sys.argv[2]) if len(sys.argv) > 2 else 240
t = np.arange(int(sr * dur)) / sr
rng = np.random.default_rng(5)
def lp(x, a):
    y = np.empty_like(x); acc = 0.0
    for i in range(0, len(x), 1):
        acc += a * (x[i] - acc); y[i] = acc
    return y
chords = [(73.42, 110.0, 87.31), (65.41, 98.0, 77.78), (58.27, 87.31, 69.30), (69.30, 103.83, 82.41)]
bar = 60 / 68 * 4
drone = np.zeros_like(t)
for i, (a, b, c) in enumerate(chords * int(dur // (bar * 4) + 2)):
    s, e = i * bar * 2, (i + 1) * bar * 2
    m = (t >= s - 1) & (t < e + 1)
    env = np.clip(np.minimum(t[m] - (s - 1), (e + 1) - t[m]) / 1.0, 0, 1)
    tt = t[m]
    for f, g in ((a, .5), (b, .25), (c, .22), (a * 2, .12)):
        drone[m] += g * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 1.003 * tt + 1))
lfo = 0.75 + 0.25 * np.sin(2 * np.pi * t / 9)
drone *= lfo
beat = 60 / 68
pulse = np.zeros_like(t)
k = np.arange(int(0.35 * sr)) / sr
kick = np.sin(2 * np.pi * (48 + 60 * np.exp(-k * 30)) * k) * np.exp(-k * 9)
tick = rng.standard_normal(int(0.04 * sr)) * np.exp(-np.arange(int(0.04 * sr)) / sr * 120) * 0.15
for n in range(int(dur / beat)):
    i = int(n * beat * sr)
    if n % 2 == 0 and i + len(kick) < len(t): pulse[i:i + len(kick)] += kick * 0.55
    j = int((n + 0.5) * beat * sr)
    if j + len(tick) < len(t): pulse[j:j + len(tick)] += tick
noise = rng.standard_normal(len(t)).astype(np.float64)
air = np.convolve(noise, np.ones(400) / 400, mode="same") * (0.5 + 0.5 * np.sin(2 * np.pi * t / 13)) * 6
mix = drone * 0.5 + pulse * 0.6 + air * 0.15
fade = np.minimum(1, np.minimum(t / 3, (dur - t) / 4))
mix *= fade
mix = mix / np.abs(mix).max() * 0.8
st = np.stack([mix, np.roll(mix, 220)], 1)
with wave.open(str(OUT), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((st * 32767).astype(np.int16).tobytes())
print("bed ok", dur)
