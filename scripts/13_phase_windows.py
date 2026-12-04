# -*- coding: utf-8 -*-
"""滑动窗口内的小节相位稳定性 + 根音变化点相位统计。"""
import numpy as np
import librosa

SR, HOP = 22050, 64
FPS = SR / HOP
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
d = np.load(r"work\_beatfeat.npz")
onset_lo = d["onset_lo"]  # 该包络 hop=256，仅作低音能量参考

cqt_bass = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=32.70, n_bins=36, bins_per_octave=12))
chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)

SECTIONS = [("A", 0.582, 0.53120, 0.10, 54.40),
            ("B", 58.430, 0.56280, 58.20, 106.00)]
names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def peak(e, t, pre=0.035, post=0.06):
    a, b = max(int((t - pre) * FPS), 0), min(int((t + post) * FPS) + 1, len(e))
    return float(e[a:b].max()) if b > a else 0.0


def basspc(t):
    f = min(max(int(round(t * FPS)), 0), cqt_bass.shape[1] - 40)
    seg = cqt_bass[:, f:f + int(0.16 * FPS)].mean(axis=1)
    pc = np.zeros(12)
    for i, v in enumerate(seg):
        pc[i % 12] += v
    return pc / (pc.sum() + 1e-9)


def z(v):
    v = np.asarray(v, float)
    return (v - np.median(v)) / (np.percentile(v, 75) - np.percentile(v, 25) + 1e-9)


for name, ph, T, t0, t1 in SECTIONS:
    ks, ts, lows, fulls, bass, chromas = [], [], [], [], [], []
    k = 0
    while ph + k * T <= t1:
        t = ph + k * T
        if t >= t0:
            ks.append(k)
            ts.append(t)
            lows.append(peak(env if False else d["onset_lo"], t))
            fulls.append(peak(env, t))
            bass.append(basspc(t))
            f = min(int(round(t * FPS)), chroma.shape[1] - 1)
            chromas.append(chroma[:, f])
        k += 1
    ks, ts = np.array(ks), np.array(ts)
    lows, fulls = z(lows), z(fulls)
    bass = np.array(bass)
    basschg = np.r_[0, 1 - np.sum(bass[1:] * bass[:-1], axis=1)]
    basschg = z(basschg)
    chromas = np.array(chromas)
    chrchg = np.r_[0, 1 - np.sum(chromas[1:] * chromas[:-1], axis=1) /
                   (np.linalg.norm(chromas[1:], axis=1) * np.linalg.norm(chromas[:-1], axis=1) + 1e-9)]
    chrchg = z(chrchg)

    score = 0.8 * lows + 0.4 * fulls + 0.7 * basschg + 0.6 * chrchg
    print(f"\n=== 段 {name} 整体相位得分 (n={len(ks)}) ===")
    for p in range(4):
        sel = np.arange(p, len(ks), 4)
        print(f"p{p}: {score[sel].mean():+.2f}  low {lows[sel].mean():+.2f} basschg {basschg[sel].mean():+.2f} "
              f"chrchg {chrchg[sel].mean():+.2f}")

    print(f"\n=== 段 {name} 滑动窗口（16 拍，步长 4）===")
    for s in range(0, len(ks) - 16, 4):
        seg = score[s:s + 16]
        ps = [seg[p::4].mean() for p in range(4)]
        best = int(np.argmax(ps))
        margin = sorted(ps)[-1] - sorted(ps)[-2]
        print(f"beats {ks[s]:3d}-{ks[s+15]:3d} t={ts[s]:6.2f}-{ts[s+15]:6.2f} best={best} "
              f"margin={margin:+.2f} scores={[round(v,2) for v in ps]}")

    # 根音
    roots = [int(np.argmax(b)) for b in bass]
    print(f"\n=== 段 {name} 根音序列（每拍）===")
    line = ""
    for i, r in enumerate(roots):
        line += f"{names[r]} "
        if i % 16 == 15:
            print(f"k{ks[i-15]:3d}: " + line)
            line = ""
    if line:
        n_printed = len(line.split())
        start_k = ks[len(roots) - n_printed]
        print(f"k{start_k:3d}: " + line)
