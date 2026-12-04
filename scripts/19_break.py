# -*- coding: utf-8 -*-
"""过渡段 54.4-58.4s 与结尾 102-106.2s 的起音细节。"""
import numpy as np
import librosa

SR, HOP = 22050, 64
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t = np.load(r"work\_env64.npz")["t"]
frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                    delta=0.01, wait=4)
ot = t[frames]
ost = env[frames]
print("54.0-59.0 onsets:")
for a, s in zip(ot, ost):
    if 54.0 <= a <= 59.0:
        print(f"  {a:7.3f} {s:5.2f}")
print("\n100.0-106.2 onsets:")
for a, s in zip(ot, ost):
    if a >= 100.0:
        print(f"  {a:7.3f} {s:5.2f}")

print("\n54.4-58.4 每 0.5s 的 RMS:")
hop = int(0.25 * SR)
for i in range(int(54.4 / 0.5) * 2, int(58.5 / 0.5) * 2):
    seg = y[int(i * 0.25 * SR):int((i + 1) * 0.25 * SR)]
    print(f"  {i*0.25:5.2f} rms={np.sqrt(np.mean(seg**2)):.4f}")
