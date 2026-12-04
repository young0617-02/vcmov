# -*- coding: utf-8 -*-
"""高分辨率局部图：波形 + 低/全频起音包络 + 拍点，便于逐拍核对。"""
import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
d = np.load(r"work\_beatfeat.npz")
bt = d["beat_times"]
onset = d["onset"]
onset_lo = d["onset_lo"]
t_on = librosa.frames_to_time(np.arange(len(onset)), sr=SR, hop_length=HOP)

onsets = librosa.onset.onset_detect(onset_envelope=onset, sr=SR, hop_length=HOP, backtrack=False)
ot = librosa.frames_to_time(onsets, sr=SR, hop_length=HOP)


def plot(a, b, path, title):
    fig, axes = plt.subplots(3, 1, figsize=(26, 11), sharex=True,
                             gridspec_kw={"height_ratios": [1.6, 1, 1]})
    ax = axes[0]
    i0, i1 = int(a * SR), int(b * SR)
    ax.plot(np.arange(i0, i1) / SR, y[i0:i1], lw=0.2, color="#333")
    ax.set_ylim(-1, 1)
    ax.set_title(title)
    for t in bt:
        if a <= t <= b:
            ax.axvline(t, color="green", lw=1.0)
    for t in ot:
        if a <= t <= b:
            ax.axvline(t, color="red", lw=0.7, ls="--", alpha=0.7)
    ax.grid(axis="x", which="both", alpha=0.3)

    m = (t_on >= a) & (t_on <= b)
    axes[1].plot(t_on[m], onset[m], color="#1f77b4")
    axes[1].set_title("onset strength (full band)  green=beat  red=detected onset")
    for t in bt:
        if a <= t <= b:
            axes[1].axvline(t, color="green", lw=1.0)
    axes[2].plot(t_on[m], onset_lo[m], color="#d62728")
    axes[2].set_title("onset strength (20-150Hz, kick/bass)")
    for t in bt:
        if a <= t <= b:
            axes[2].axvline(t, color="green", lw=1.0)
    axes[2].set_xticks(np.arange(np.floor(a * 2) / 2, b, 0.5))
    axes[2].tick_params(axis="x", labelrotation=90)
    fig.tight_layout()
    fig.savefig(path, dpi=115)
    plt.close(fig)


for name, a, b in [("seg16_24", 16, 24), ("seg58_66", 58, 66), ("seg0_8", 0, 8),
                   ("seg48_58", 48, 58), ("seg98_106", 98, 106)]:
    plot(a, b, rf"work\_hi_{name}.png", f"{a}-{b}s")
print("done")
