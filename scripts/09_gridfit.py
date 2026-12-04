# -*- coding: utf-8 -*-
"""高分辨率起音列表 + 恒定速度网格拟合（分两段）。"""
import json

import librosa
import numpy as np

SR = 22050
HOP = 64
y = np.load(r"work\_y22.npy")

env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
t_env = librosa.frames_to_time(np.arange(len(env)), sr=SR, hop_length=HOP)
np.savez(r"work\_env64.npz", env=env, t=t_env)
print("env frames", len(env), "dur", t_env[-1])

frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP, backtrack=False,
                                    delta=0.02, wait=6)
ot = t_env[frames]
print(f"detected onsets: {len(ot)}")
print("\n0-9s onsets (t, strength, nearest beat-ish):")
for f, t in zip(frames, ot):
    if t < 9:
        print(f"  {t:7.3f} {env[f]:6.2f}")

print("\n10-18s onsets:")
for f, t in zip(frames, ot):
    if 10 <= t < 18:
        print(f"  {t:7.3f} {env[f]:6.2f}")


def grid_score(t0, t1, T, q, tol=0.03):
    """网格点处包络均值（±tol 内取最大）。"""
    pts = np.arange(q, t1, T)
    pts = pts[(pts >= t0) & (pts <= t1)]
    if len(pts) < 8:
        return -1, pts
    vals = []
    for p in pts:
        a, b = int((p - tol) / (HOP / SR)), int((p + tol) / (HOP / SR)) + 1
        a, b = max(a, 0), min(b, len(env))
        vals.append(env[a:b].max())
    return float(np.mean(vals)), pts


for name, (t0, t1, lo, hi) in {"A": (0.10, 54.4, 0.515, 0.550),
                               "B": (58.30, 106.0, 0.552, 0.580)}.items():
    best = (-1, None, None)
    for T in np.arange(lo, hi, 0.0002):
        for q in np.arange(t0, t0 + T, 0.002):
            s, _ = grid_score(t0, t1, T, q)
            if s > best[0]:
                best = (s, T, q)
    print(f"\nsection {name}: best T={best[1]:.5f}s -> BPM {60/best[1]:.3f}, "
          f"phase={best[2]:.5f}, score={best[0]:.3f}")
