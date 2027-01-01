"""Genera todos los sonidos del juego por síntesis (nada grabado ni copiado) y los
prerrenderiza en estéreo binaural con un modelo de cabeza esférica.
Salida: data/sounds.bin (oggs concatenados) + data/sounds.json (índice)."""
import numpy as np, subprocess, json, os, sys
from concurrent.futures import ThreadPoolExecutor
SR = 44100
rng = np.random.default_rng(47)
def n(sec): return int(sec * SR)
def noise(sec): return rng.standard_normal(n(sec))
def tt(sec): return np.arange(n(sec)) / SR
def env(sec, a, d): 
    t = tt(sec); return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)
def bp(x, lo, hi, order=2):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-6
    g = 1 / np.sqrt(1 + (lo / f) ** (2 * order)) / np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(X * g, len(x))
def modes(sec, fs, ds, amps):
    t = tt(sec); return sum(a * np.sin(2 * np.pi * f * t + i) * np.exp(-t / d) for i, (f, d, a) in enumerate(zip(fs, ds, amps)))
def norm(x, p=0.9): return x / (np.abs(x).max() + 1e-9) * p
def place(total, parts):
    out = np.zeros(n(total))
    for at, x in parts:
        i = n(at); m = min(len(x), len(out) - i); out[i:i + m] += x[:m]
    return out
def verb(x, sec, decay, lo=150, hi=4000, wet=.4):
    ir = bp(noise(sec) * np.exp(-tt(sec) / decay), lo, hi); ir /= np.sqrt((ir ** 2).sum())
    L = len(x) + len(ir); y = np.fft.irfft(np.fft.rfft(x, L) * np.fft.rfft(ir, L), L)
    out = np.zeros(L); out[:len(x)] = x; return out + wet * y

def step(kind, v):
    p = 1 + .07 * (v - 1)
    if kind == 'concrete': x = bp(noise(.22) * env(.22, .002, .022), 120, 1900 * p) * 1.4 + modes(.22, [95 * p], [.03], [.5]); y = bp(noise(.12) * env(.12, .02, .03), 1800, 6000) * .25; return place(.28, [(0, x), (.06, y)])
    if kind == 'wood': return place(.34, [(0, modes(.3, [110 * p, 205 * p, 340 * p], [.07, .05, .03], [1, .7, .4]) + bp(noise(.3) * env(.3, .001, .015), 300, 2500)), (.09, bp(noise(.2) * env(.2, .05, .05), 500, 1100) * .3)])
    if kind == 'metal': return place(.5, [(0, modes(.5, [310 * p, 742 * p, 1290 * p, 2210 * p], [.16, .12, .09, .05], [.7, .6, .4, .3]) + bp(noise(.5) * env(.5, .001, .012), 200, 4000))])
    if kind == 'tile': return place(.22, [(0, bp(noise(.2) * env(.2, .0008, .009), 700, 6500 * p) + modes(.2, [180 * p], [.02], [.3])), (.07, bp(noise(.1) * env(.1, .01, .02), 2500, 8000) * .2)])
    if kind == 'glass':
        parts = [(0, bp(noise(.2) * env(.2, .002, .02), 200, 3000) * .5)]
        for _ in range(16):
            f = rng.uniform(2800, 7800); parts.append((rng.uniform(0, .16), modes(.12, [f, f * 1.51], [.018, .012], [.5, .3]) * rng.uniform(.3, 1)))
        return place(.36, parts)
    if kind == 'grass': return place(.3, [(0, bp(noise(.26) * env(.26, .03, .06), 1500, 7000 * p) * .5), (0, bp(noise(.15) * env(.15, .004, .03), 90, 500)), (.09, bp(noise(.18) * env(.18, .04, .04), 2500, 8000) * .3)])
    if kind == 'leaves':
        parts = [(0, bp(noise(.3) * env(.3, .01, .07), 700, 6500 * p) * .6)]
        for _ in range(26): parts.append((rng.uniform(0, .26), bp(noise(.03) * env(.03, .0005, .004), 1200, 9000) * rng.uniform(.4, 2.2)))
        if v == 1: parts.append((.06, click(1500, .006, 2.2)))   # una ramita
        return place(.4, parts)
    if kind == 'dirt': return place(.3, [(0, bp(noise(.28) * env(.28, .012, .05), 250, 3200 * p)), (.05, bp(noise(.2) * (rng.random(n(.2)) > .985), 800, 6000) * 3)])
def chain(v):
    parts = []
    for k in range(15):
        f = rng.uniform(1500, 3900); parts.append((rng.uniform(0, .42), modes(.14, [f, f * 1.37, f * 2.1], [.03, .02, .012], [.6, .4, .3]) * rng.uniform(.3, 1)))
    parts.append((0, bp(noise(.5) * env(.5, .15, .2), 900, 3500) * .35)); return place(.6, parts)
def bell(): return modes(2.2, [143, 287, 402, 611, 868, 1190], [.9, .7, .5, .35, .2, .12], [1, .8, .6, .5, .35, .3]) + place(2.2, [(0, bp(noise(.05) * env(.05, .001, .01), 500, 5000))])
def growl(sec, f0, f1, rough):
    t = tt(sec); f = f0 + (f1 - f0) * t / sec; ph = 2 * np.pi * np.cumsum(f * (1 + rough * bp(noise(sec), 5, 40) * 3)) / SR
    x = np.sign(np.sin(ph)) * .5 + np.sin(ph); e = np.sin(np.pi * np.clip(t / sec, 0, 1)) ** .6
    return (bp(x, 180, 900) + bp(x, 1000, 1500) * .5 + bp(noise(sec), 500, 3000) * .15) * e
def shot(): 
    crack = bp(noise(.03) * env(.03, .0002, .004), 900, 14000) * 2.2; body = bp(noise(.35) * env(.35, .0005, .045), 90, 2600) * 1.5
    thump = modes(.35, [68, 112], [.07, .05], [1.3, .8]); mech = modes(.1, [2300, 3650], [.012, .009], [.3, .2])
    return np.tanh(place(.5, [(0, crack), (0, body), (0, thump), (.055, mech)]) * 1.4)
def click(f, d=.012, a=1): return (modes(.09, [f, f * 1.63, f * 2.4], [d, d * .7, d * .5], [.7, .5, .3]) + bp(noise(.09) * env(.09, .0005, .006), 800, 8000)) * a
S = {}
for k in ['concrete', 'wood', 'metal', 'tile', 'glass', 'dirt', 'grass', 'leaves']:
    for v in range(3): S[f'step_{k}_{v}'] = step(k, v)
for v in range(3): S[f'chain_{v}'] = chain(v)
for v in range(2): S[f'heavy_{v}'] = place(.4, [(0, modes(.4, [58 + 6 * v, 97], [.1, .07], [1, .6])), (0, bp(noise(.3) * env(.3, .01, .05), 80, 700))])
S['bell'] = bell(); S['alert'] = growl(1.1, 70, 150, .25); S['attack'] = place(.7, [(0, growl(.5, 160, 80, .3)), (.12, bp(noise(.2) * env(.2, .02, .05), 600, 4000) * .6)]); S['death'] = growl(1.4, 120, 45, .3)
S['shot'] = shot()
S['reload'] = place(2.5, [(.15, click(1250)), (.32, bp(noise(.25) * env(.25, .08, .08), 700, 3000) * .35), (1.15, click(900, .02, 1.1)), (1.32, click(1600)), (1.95, click(2000, .02)), (2.0, bp(noise(.1) * env(.1, .02, .04), 1000, 5000) * .5), (2.17, click(1350, .022, 1.2))])
S['magcheck'] = place(1.0, [(.05, click(1250)), (.3, click(3100, .006, .4)), (.72, click(1000, .02))])
S['dry'] = click(2600, .008); S['selector'] = place(.2, [(0, click(1900, .01)), (.06, click(2700, .006, .6))])
S['door_open'] = place(1.0, [(0, click(700, .03)), (.08, bp(growl(.8, 230, 390, .12), 300, 2500) * .8)]); S['door_close'] = place(.6, [(0, modes(.5, [82, 164, 260], [.09, .06, .04], [1, .7, .5]) + bp(noise(.5) * env(.5, .001, .03), 100, 2500)), (.03, click(800, .03, .6))])
S['pickup'] = place(.45, [(0, bp(noise(.25) * env(.25, .04, .06), 700, 4500) * .6), (.16, click(1500, .015)), (.24, click(2300, .01, .6))])
S['bandage'] = place(3.0, [(at, bp(noise(.34) * env(.34, .09, .07), 1000, 6500) * g) for at, g in ((.1, .7), (.6, .5), (1.0, .6), (1.4, .5), (1.8, .6), (2.2, .5))] + [(.45, bp(noise(.16) * env(.16, .002, .06), 2500, 9500) * 1.3), (2.6, bp(noise(.14) * env(.14, .002, .05), 2500, 9500))])
S['hurt'] = growl(.35, 190, 120, .15); S['impact_0'] = bp(noise(.15) * env(.15, .0005, .015), 400, 7000); S['impact_1'] = place(.25, [(0, click(2900, .03)), (.03, bp(noise(.15) * env(.15, .001, .03), 800, 5000) * .4)])
S['flesh'] = bp(noise(.18) * env(.18, .001, .025), 90, 900)

# --- binaural: retardo interaural (Woodworth), sombra de cabeza (Brown-Duda) y pabellón
R, C = .0875, 343.0
def binaural(x, az):  # az: 0 = arriba de la pantalla, 90 = derecha
    x = np.concatenate([x, np.zeros(256)]); L = len(x); X = np.fft.rfft(x); f = np.fft.rfftfreq(L, 1 / SR); w = 2 * np.pi * f; a = np.radians(az); out = []
    back = (1 - np.cos(a)) / 2
    for ear in (-1, 1):
        inc = np.degrees(np.arccos(np.clip(np.sin(a) * ear, -1, 1)))      # ángulo fuente-oído
        al = 1.05 + .95 * np.cos(np.radians(inc) * 180 / 150)             # sombra
        w0 = C / R; H = (1 + 1j * al * w / (2 * w0)) / (1 + 1j * w / (2 * w0))
        th = np.radians(inc); d = -R / C * np.cos(th) if inc < 90 else R / C * (th - np.pi / 2)
        pin = 1 / (1 + (f / (16000 - 12200 * back)) ** 2) ** (.5 + back)  # detrás: más apagado
        notch = 1 - (.75 * (1 - back)) * np.exp(-((f - 7600) / 1300) ** 2) + .5 * (1 - back) * np.exp(-((f - 3800) / 1200) ** 2)
        hump = 1 + .7 * back * np.exp(-((f - 1100) / 380) ** 2)
        out.append(np.fft.irfft(X * H * pin * notch * hump * np.exp(-1j * w * (d + .0006)), L))
    return np.stack(out, 1)
def above(x):
    y = bp(x, 40, 520, 3) * 1.3; k = norm(modes(.28, [74, 121], [.09, .06], [1, .6]), .5); dust = bp(noise(.3) * env(.3, .1, .09), 3500, 9000) * .02
    return place(max(len(x) / SR, .45), [(0, norm(y, .8)), (.0, k * .5), (.1, dust)])
def below(x):
    y = norm(bp(x, 170, 850, 2), .8); L = len(y) + n(.25); o = np.zeros(L); o[:len(y)] = y
    for d, g in ((.013, .55), (.027, .45), (.049, .35), (.083, .25), (.131, .15)): o[n(d):n(d) + len(y)] += y * g
    return o
jobs = []
for name, x in S.items():
    x = norm(x); lv = {'s': (x, 16), 'a': (above(x), 8), 'b': (below(x), 8)}
    jobs.append((f'{name}/c', np.stack([x, x], 1) * .8))
    for l, (y, k) in lv.items():
        r = [binaural(y, i * 360 / k) for i in range(k)]; m = max(np.abs(q).max() for q in r)
        for i, q in enumerate(r): jobs.append((f'{name}/{l}{i}', q / m * .9))
def loop(x, f): i = n(f); y = x[:-i].copy(); w = np.linspace(0, 1, i); y[:i] = x[:i] * np.sqrt(w) + x[-i:] * np.sqrt(1 - w); return y
wd = lambda: loop(bp(noise(13), 60, 420) * (1 + .6 * np.interp(tt(13), np.arange(14), rng.uniform(-1, 1, 14))), 1)
jobs.append(('amb_out/c', norm(np.stack([wd(), wd()], 1), .6)))
hm = lambda: loop(bp(noise(9), 30, 130) + .03 * bp(noise(9), 900, 2000), 1)
jobs.append(('amb_in/c', norm(np.stack([hm(), hm()], 1), .5)))
def woodland():
    a = loop(bp(noise(17), 900, 5200) * np.interp(tt(17), np.arange(18), rng.uniform(.15, 1, 18)) * .5 + bp(noise(17), 120, 500) * .5, 1)
    for _ in range(3): c = growl(.9, rng.uniform(60, 80), 95, .02); i = n(rng.uniform(1, 13)); a[i:i + len(c)] += bp(c, 60, 260) * .35
    return a
wa, wb = woodland(), woodland(); jobs.append(('amb_wood/c', norm(np.stack([wa + .3 * wb, wb + .3 * wa], 1), .55)))
t = tt(1.8); jobs.append(('tinnitus/c', np.stack([np.sin(2 * np.pi * 5200 * t) * np.exp(-t / .55), np.sin(2 * np.pi * 5290 * t) * np.exp(-t / .55)], 1) * .25))
def enc(j):
    name, x = j; pcm = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'libvorbis', '-q:a', '3', '-f', 'ogg', '-'], input=pcm, capture_output=True)
    if r.returncode or not r.stdout: sys.exit(r.stderr.decode())
    return name, r.stdout
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'); idx = {}; off = 0
with ThreadPoolExecutor(4) as ex, open(f'{here}/sounds.bin', 'wb') as fo:
    for name, b in ex.map(enc, jobs): fo.write(b); idx[name] = [off, len(b)]; off += len(b)
json.dump(idx, open(f'{here}/sounds.json', 'w'), separators=(',', ':'))
# comprobación: diferencia izquierda/derecha y delante/detrás
q = binaural(S['step_tile_0'], 90); rms = np.sqrt((q ** 2).mean(0)); a, b = binaural(S['step_tile_0'], 0), binaural(S['step_tile_0'], 180)
hi = lambda z: (np.abs(np.fft.rfft(z[:, 0]))[int(4000 * len(z) / SR):] ** 2).sum()
print(len(jobs), 'clips', off // 1024, 'KiB; der/izq a 90°: %.1f dB; brillo delante/detrás: %.1f dB' % (20 * np.log10(rms[1] / rms[0]), 10 * np.log10(hi(a) / hi(b))))
