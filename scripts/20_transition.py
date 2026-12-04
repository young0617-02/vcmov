# -*- coding: utf-8 -*-
"""54-59.5s 过渡段可视化 + 局部速度滑动估计。"""
import librosa
import librosa.display
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)), ref=np.max)
env = np.load(r"work\_env64.npz")["env"]
t64 = np.load(r"work\_env64.npz")["t"]
FPS64 = 22050 / 64

a, b = 53.5, 59.5
fig, axes = plt.subplots(3, 1, figsize=(24, 12), sharex=True,
                         gridspec_kw={"height_ratios": [2, 1, 1]})
librosa.display.specshow(S, sr=SR, hop_length=HOP, x_axis="time", y_axis="log",
                         ax=axes[0], cmap="magma", vmin=-70, vmax=0)
axes[0].set_xlim(a, b)
axes[0].set_ylim(30, 12000)
for t in np.arange(54.0, 59.5, 0.531472):
    axes[0].axvline(t, color="green", lw=0.8, alpha=0.7)
for m in range(5):
    t = 58.4006 + (m - 3) * 0.563367
    axes[0].axvline(t, color="cyan", lw=1.2, ls="--")
i0, i1 = int(a * SR), int(b * SR)
axes[1].plot(np.arange(i0, i1) / SR, y[i0:i1], lw=0.2, color="#222")
axes[1].set_xlim(a, b)
axes[1].set_ylim(-1, 1)
m = (t64 >= a) & (t64 <= b)
axes[2].plot(t64[m], env[m], color="#1f77b4")
axes[2].set_xlim(a, b)
axes[2].set_xticks(np.arange(a, b, 0.25))
axes[2].tick_params(axis="x", labelrotation=90)
fig.tight_layout()
fig.savefig(r"work\_transition.png", dpi=110)
print("saved")

# 3s 窗滑动速度
print("\n3s 窗滑动速度 (54-59s):")
for t0 in np.arange(53.0, 59.0, 0.5):
    a2, b2 = int(t0 * FPS64), int((t0 + 3) * FPS64)
    seg = env[a2:b2] - env[a2:b2].mean()
    ac = librosa.autocorrelate(seg, max_size=len(seg))
    lags = np.arange(int(FPS64 * 60 / 135), int(FPS64 * 60 / 85))
    li = lags[np.argmax(ac[lags])]
    y0, y1, y2 = ac[li - 1], ac[li], ac[li + 1]
    d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    lag = li + d
    print(f"  {t0:.1f}-{t0+3:.1f}: {60*FPS64/lag:6.2f} BPM  peak={ac[li]/ac[0]:.2f}")
