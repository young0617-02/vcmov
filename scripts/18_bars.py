# -*- coding: utf-8 -*-
"""按小节汇总能量与亮度，用于确认段落划分。"""
import json
import numpy as np
import librosa

SR = 22050
y = np.load(r"work\_y22.npy")
beats = json.load(open(r"work\_final_beats_check.json"))

# 用每拍时间求每小节（4 拍）的 RMS / 高频占比 / 低频
hop = 512
rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop))
freqs = librosa.fft_frequencies(sr=SR, n_fft=1024)
hi = S[(freqs > 5000)].sum(axis=0)
lo = S[(freqs < 120)].sum(axis=0)
tot = S.sum(axis=0) + 1e-9
tframe = np.arange(len(rms)) * hop / SR

print("bar_start  rms    hi%   lo%   beats")
for sec, phase in (("A", 3), ("B", 0)):
    sb = [b for b in beats if b["sec"] == sec and b["k"] % 4 == phase]
    for b in sb:
        t0 = b["t"]
        t1 = t0 + 4 * (0.531472 if sec == "A" else 0.563367)
        m = (tframe >= t0) & (tframe < t1)
        if not m.any():
            continue
        print(f"{t0:7.2f}  {rms[m].mean():.3f}  {100*hi[m].sum()/tot[m].sum():5.1f} "
              f"{100*lo[m].sum()/tot[m].sum():5.1f}  {m.sum()}")
