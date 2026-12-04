# -*- coding: utf-8 -*-
"""开场 0-4s 精细图 + 尾段每小节的能量概览。"""
import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SR = 22050
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t = np.load(r"work\_env64.npz")["t"]
T, PH = 0.531472, 0.5622
beats = [PH + k * T for k in range(-2, 8)]

fig, axes = plt.subplots(2, 1, figsize=(24, 8), sharex=True)
a, b = 0, 4
i0, i1 = int(a * SR), int(b * SR)
axes[0].plot(np.arange(i0, i1) / SR, y[i0:i1], lw=0.25, color="#222")
axes[0].set_xlim(a, b)
axes[0].set_ylim(-0.8, 0.8)
for bt in beats:
    idx = int(round((bt - PH) / T))
    color = "red" if idx % 4 == 3 or ((-idx) % 4 == 3) else "green"
    axes[0].axvline(bt, color=color, lw=1.4)
    axes[0].text(bt, 0.62, f"k{idx}", fontsize=7, ha="center")
axes[0].set_title("0-4s waveform, red=downbeat(k%4==3), green=beat")

m = (t >= a) & (t <= b)
axes[1].plot(t[m], env[m], color="#1f77b4")
axes[1].set_xlim(a, b)
for bt in beats:
    axes[1].axvline(bt, color="green", lw=1.2)
axes[1].set_title("onset strength, hop=64 (2.9ms)")
axes[1].set_xticks(np.arange(a, b, 0.25))
axes[1].tick_params(axis="x", labelrotation=90)
fig.tight_layout()
fig.savefig(r"work\_start_zoom.png", dpi=120)
print("saved")

# 首段前 0.4s 包络
print("\n首 0.4s 泄漏: 第一个 |y|>1e-3 的样本", int(np.argmax(np.abs(y) > 1e-3)) / SR)
for ms in range(0, 400, 10):
    seg = y[int(ms * SR / 1000):int((ms + 10) * SR / 1000)]
    print(f"{ms:3d}ms rms={np.sqrt(np.mean(seg**2)):.4f}")
