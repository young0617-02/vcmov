# -*- coding: utf-8 -*-
"""边界精查：前奏网格、调音偏差、段落切换点、静音/骤停/削波检测。"""
import numpy as np
import librosa

SR, HOP = 22050, 64
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
FPS = SR / HOP
dur = len(y) / SR
print("duration", dur)

print("\ntuning estimate:", librosa.estimate_tuning(y=y, sr=SR))

# 0.1s RMS 时间线
hop_t = int(0.1 * SR)
rms = librosa.feature.rms(y=y, frame_length=4096, hop_length=hop_t)[0]
tr = np.arange(len(rms)) * 0.1
print("\n--- 0-2s RMS ---")
for t, r in zip(tr[tr < 2], rms[tr < 2]):
    print(f"{t:5.1f} {r:.4f}")
print("\n--- 8-18s RMS (0.1s) ---")
for t, r in zip(tr[(tr >= 8) & (tr < 18)], rms[(tr >= 8) & (tr < 18)]):
    print(f"{t:5.1f} {r:.4f}")
print("\n--- 52-60s RMS (0.1s) ---")
for t, r in zip(tr[(tr >= 52) & (tr < 60)], rms[(tr >= 52) & (tr < 60)]):
    print(f"{t:5.1f} {r:.4f}")
print("\n--- 99-106.2s RMS (0.1s) ---")
for t, r in zip(tr[tr >= 99], rms[tr >= 99]):
    print(f"{t:5.1f} {r:.4f}")

# 全曲低能量区间（静音/极弱）
thr = 0.01
quiet = rms < thr
print("\n持续 <0.01 RMS 的区间:")
i = 0
while i < len(quiet):
    if quiet[i]:
        j = i
        while j < len(quiet) and quiet[j]:
            j += 1
        print(f"  {tr[i]:.1f}-{tr[min(j, len(tr)-1)]:.1f}s")
        i = j
    else:
        i += 1

# 前 16.5s 单独网格拟合
def grid_score(t0, t1, T, q, tol=0.03):
    pts = np.arange(q, t1, T)
    pts = pts[(pts >= t0) & (pts <= t1)]
    vals = []
    for p in pts:
        a, b = max(int((p - tol) * FPS), 0), min(int((p + tol) * FPS) + 1, len(env))
        vals.append(env[a:b].max())
    return float(np.mean(vals)) if vals else -1, len(pts)


print("\n前奏 0.1-16.4s 网格拟合:")
best = (-1, None, None)
for T in np.arange(0.515, 0.550, 0.0002):
    for q in np.arange(0.0, T, 0.002):
        s, n = grid_score(0.05, 16.4, T, q)
        if s > best[0]:
            best = (s, T, q)
print(f"  T={best[1]:.5f} BPM={60/best[1]:.3f} phase={best[2]:.4f} score={best[0]:.3f}")

print("\n主段 17.0-54.4s 网格拟合（重拟合验证）:")
best = (-1, None, None)
for T in np.arange(0.525, 0.540, 0.0001):
    for q in np.arange(16.9, 16.9 + T, 0.002):
        s, n = grid_score(17.0, 54.4, T, q)
        if s > best[0]:
            best = (s, T, q)
print(f"  T={best[1]:.5f} BPM={60/best[1]:.3f} phase={best[2]:.4f} score={best[0]:.3f}")

print("\n主段 58.4-102.3s 网格重拟合:")
best = (-1, None, None)
for T in np.arange(0.558, 0.570, 0.0001):
    for q in np.arange(58.3, 58.3 + T, 0.002):
        s, n = grid_score(58.4, 102.3, T, q)
        if s > best[0]:
            best = (s, T, q)
print(f"  T={best[1]:.5f} BPM={60/best[1]:.3f} phase={best[2]:.4f} score={best[0]:.3f}")
