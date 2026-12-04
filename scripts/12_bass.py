# -*- coding: utf-8 -*-
"""低音与和声走向：逐拍根音、色度变化，用于判断小节/乐句边界。"""
import numpy as np
import librosa

SR, HOP = 22050, 64
y = np.load(r"work\_y22.npy")
FPS = SR / HOP

# 低音 CQT：C1(32.7) 起 3 个八度，覆盖 32-260 Hz
cqt_bass = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=32.70, n_bins=36, bins_per_octave=12))
# 用于和声的 CQT：C2 起 5 个八度
cqt = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=65.41, n_bins=60, bins_per_octave=12))

names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

def frame(t):
    return min(max(int(round(t * FPS)), 0), cqt.shape[1] - 1)

def bass_pc(t):
    f = frame(t)
    seg = cqt_bass[:, f:f + int(0.20 * FPS)].mean(axis=1)
    pc = np.zeros(12)
    for i, v in enumerate(seg):
        pc[i % 12] += v
    return pc

SECTIONS = [("A", 0.582, 0.53120, 0.10, 54.40),
            ("B", 58.430, 0.56280, 58.20, 106.00)]

allrows = {}
for name, phase0, T, t0, t1 in SECTIONS:
    rows = []
    k = 0
    while phase0 + k * T <= t1:
        t = phase0 + k * T
        if t >= t0:
            f = frame(t)
            bass = cqt_bass[:, f:f + int(0.18 * FPS)].mean(axis=1)
            pc = np.zeros(12)
            for i, v in enumerate(bass):
                pc[i % 12] += v
            root = int(np.argmax(pc))
            full = cqt[:, f:f + int(0.25 * FPS)].mean(axis=1)
            fpc = np.zeros(12)
            for i, v in enumerate(full):
                fpc[i % 12] += v
            rows.append(dict(k=k, t=t, root=root, root_name=names[root], pc=pc / (pc.sum() + 1e-9),
                             fpc=fpc / (fpc.sum() + 1e-9)))
        k += 1
    allrows[name] = rows
    print(f"\n=== 段 {name} 逐拍低音根音 ===")
    for r in rows:
        ch = "".join(f"{names[i]}:{v:.2f} " for i, v in enumerate(r["pc"]) if v > 0.17)
        print(f"k={r['k']:3d} t={r['t']:7.3f} root={r['root_name']:>2s} | {ch}")
