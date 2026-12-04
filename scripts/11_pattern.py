# -*- coding: utf-8 -*-
"""16 分音符网格上的鼓点型态统计，用于确认 4/4 小节与重拍相位。"""
import json

import librosa
import numpy as np

SR, HOP = 22050, 64
FPS = SR / HOP
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t_env = np.load(r"work\_env64.npz")["t"]

S = np.abs(librosa.stft(y, n_fft=1024, hop_length=HOP))
freqs = librosa.fft_frequencies(sr=SR, n_fft=1024)


def band_e(lo, hi):
    m = (freqs >= lo) & (freqs < hi)
    return S[m].sum(axis=0)


e_kick = band_e(35, 100)
e_snare = band_e(150, 400)
e_mid = band_e(800, 3000)
e_hat = band_e(6000, 11000)

onsets = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                    backtrack=False, delta=0.015, wait=5)
ot = t_env[onsets]
print("onsets:", len(ot))

SECTIONS = [("A", 0.582, 0.53120, 0.10, 54.40),
            ("B", 58.430, 0.56280, 58.20, 106.00)]

for name, phase0, T, t0, t1 in SECTIONS:
    step = T / 4
    # 统计每个 16 分位置的命中
    nb = int((t1 - t0) / (4 * T))
    pos = np.zeros((16, 5))  # kick,snare,mid,hat,count
    strengths = np.zeros(16)
    onset_positions = []
    for t in ot:
        if not (t0 <= t <= t1):
            continue
        rel = (t - phase0) / step
        j = int(round(rel)) % 16
        err = (rel - round(rel)) * step
        onset_positions.append((t, j, err))
        f = min(int(t * FPS), len(e_kick) - 1)
        vals = [e_kick[f], e_snare[f], e_mid[f], e_hat[f]]
        pos[j, :4] += vals
        pos[j, 4] += 1
        strengths[j] += env[onsets[len(onset_positions) - 1]] if False else 1

    print(f"\n=== 段 {name}: T={T:.4f} 16分={step*1000:.1f}ms, 估计小节数 {nb} ===")
    print("pos beat  n  kick  snare  mid   hat   (归一化到每小节)")
    for j in range(16):
        n = pos[j, 4]
        if n == 0:
            print(f"{j:3d} {j//4}   {n:4.0f}")
            continue
        v = pos[j, :4] / max(nb, 1)
        print(f"{j:3d} {j//4}  {int(n):4d}  " + "  ".join(f"{x:6.2f}" for x in v))

    # 起音落点误差分布
    errs = np.array([e for _, _, e in onset_positions]) * 1000
    print(f"起音到 16 分网格误差: median {np.median(errs):+.1f}ms, "
          f"p90 {np.percentile(np.abs(errs), 90):.1f}ms, max {np.abs(errs).max():.1f}ms")
