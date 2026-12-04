# -*- coding: utf-8 -*-
"""局部速度随时间变化检测：滑动窗口自相关 + 傅里叶 tempogram。"""
import librosa
import numpy as np

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
fps = SR / HOP
print("fps", fps, "frames", len(onset), "dur", len(onset) / fps)

win_s, step_s = 8.0, 2.0
win, step = int(win_s * fps), int(step_s * fps)
print("\nt_start  bpm_ac  bpm_tempogram  ac_peak_strength")
for s in range(0, len(onset) - win, step):
    seg = onset[s:s + win]
    seg = seg - seg.mean()
    ac = librosa.autocorrelate(seg, max_size=win)
    # 候选延迟对应 70-160 BPM
    lo_lag = int(fps * 60 / 170)
    hi_lag = int(fps * 60 / 70)
    lag = lo_lag + int(np.argmax(ac[lo_lag:hi_lag]))
    bpm_ac = 60 * fps / lag
    tg = librosa.feature.tempogram(onset_envelope=seg, sr=SR, hop_length=HOP, win_length=int(3 * fps))
    tgm = tg.mean(axis=1)
    freqs_bpm = 60 * fps / np.arange(1, len(tgm) + 1)
    mask = (freqs_bpm >= 70) & (freqs_bpm <= 170)
    bpm_tg = freqs_bpm[mask][np.argmax(tgm[mask])]
    print(f"{(s + win/2)/fps:7.1f} {bpm_ac:7.2f} {bpm_tg:14.2f} {ac[lag]/ac[0]:8.3f}")
