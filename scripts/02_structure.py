# -*- coding: utf-8 -*-
"""分段特征概览：能量/频段/起音密度，用于判断段落结构。"""
import json

import librosa
import numpy as np

SR = 22050
HOP = 256

y = np.load(r"work\_y22.npy")

S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)


def band_energy(lo, hi):
    mask = (freqs >= lo) & (freqs < hi)
    return S[mask].sum(axis=0)


low = band_energy(30, 120)
mid = band_energy(120, 1200)
high = band_energy(1200, 8000)
total = low + mid + high + 1e-12
rms = librosa.feature.rms(S=S, frame_length=2048, hop_length=HOP)[0]
t = librosa.frames_to_time(np.arange(S.shape[1]), sr=SR, hop_length=HOP)

onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
# 高频起音密度（hi-hat 类）
onset_hi = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=2000, fmax=8000, n_mels=64)
onset_lo = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=20, fmax=150, n_mels=32)

print("time_s  rms    low%  mid%  high%  onset  lo_onset hi_onset")
step = 2.0
for start in np.arange(0, len(y) / SR, step):
    m = (t >= start) & (t < start + step)
    if not m.any():
        continue
    print(f"{start:6.1f} {rms[m].mean():.3f} {100*low[m].sum()/total[m].sum():5.1f} "
          f"{100*mid[m].sum()/total[m].sum():5.1f} {100*high[m].sum()/total[m].sum():5.1f} "
          f"{onset[m].mean():6.3f} {onset_lo[m].mean():6.3f} {onset_hi[m].mean():6.3f}")

np.savez(r"work\_bands.npz", low=low, mid=mid, high=high, rms=rms,
         onset=onset, onset_hi=onset_hi, onset_lo=onset_lo, t=t)
print("duration", len(y) / SR)
