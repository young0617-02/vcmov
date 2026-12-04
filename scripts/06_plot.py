# -*- coding: utf-8 -*-
"""生成可视化复核图：波形 + 频谱 + 节拍网格。"""
import librosa
import librosa.display
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
d = np.load(r"work\_beatfeat.npz")
bt = d["beat_times"]
onset = d["onset"]
t_on = librosa.frames_to_time(np.arange(len(onset)), sr=SR, hop_length=HOP)

S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)), ref=np.max)


def draw(ax_spec, ax_wave, t0, t1, title):
    ax_spec.clear()
    ax_wave.clear()
    librosa.display.specshow(S, sr=SR, hop_length=HOP, x_axis="time", y_axis="log",
                             ax=ax_spec, cmap="magma", vmin=-70, vmax=0)
    ax_spec.set_xlim(t0, t1)
    ax_spec.set_ylim(30, 12000)
    ax_spec.set_title(title)
    for i, t in enumerate(bt):
        if t0 <= t <= t1:
            ax_spec.axvline(t, color="#39ff14", lw=0.5, alpha=0.45)
            ax_spec.text(t, 11000, str(i % 4), color="white", fontsize=5, ha="center")
    # 波形
    a, b = int(t0 * SR), int(t1 * SR)
    tt = np.arange(a, b) / SR
    ax_wave.plot(tt, y[a:b], lw=0.15, color="#222")
    ax_wave.set_xlim(t0, t1)
    ax_wave.set_ylim(-1, 1)
    for i, t in enumerate(bt):
        if t0 <= t <= t1:
            ax_wave.axvline(t, color="green", lw=0.5, alpha=0.5)
    ax_wave.set_title("waveform + beats (green)")


fig, axes = plt.subplots(2, 2, figsize=(26, 12))
views = [(0, 55, "0-55s"), (52, 106, "52-106s"), (0, 16, "0-16s"), (48, 66, "48-66s")]
for k, (a, b, name) in enumerate(views):
    row, col = k // 2, k % 2
    ax_spec = axes[row][col * 2][0] if False else None
# 采用 4 行布局
plt.close(fig)

fig, axes = plt.subplots(4, 2, figsize=(26, 22), gridspec_kw={"height_ratios": [2, 0.8, 2, 0.8]})
views = [(0, 55, "overview 0-55s"), (0, 16, "zoom 0-16s"), (52, 106, "overview 52-106s"), (48, 66, "zoom 48-66s")]
for k, (a, b, name) in enumerate(views):
    row = (k // 2) * 2
    col = k % 2
    draw(axes[row][col], axes[row + 1][col], a, b, name)
fig.tight_layout()
fig.savefig(r"work\_check_overview.png", dpi=110)
print("saved overview")

# 更细的 zoom：8 段，每段约 14 秒，看节拍与底鼓对齐
for k in range(8):
    a = k * 13.5
    b = min(a + 14.5, 106.12)
    fig, axes = plt.subplots(2, 1, figsize=(22, 9), gridspec_kw={"height_ratios": [2.2, 1]})
    draw(axes[0], axes[1], a, b, f"{a:.0f}-{b:.0f}s")
    fig.tight_layout()
    fig.savefig(rf"work\_zoom_{k}.png", dpi=105)
    plt.close(fig)
print("saved zooms")
