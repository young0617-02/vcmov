# -*- coding: utf-8 -*-
"""基础参数与初步节奏探测。"""
import json
import sys

import librosa
import numpy as np
import soundfile as sf

AUDIO = r"assets\bgm.mp3"

info = sf.info(AUDIO)
print("=== soundfile info ===")
print("samplerate:", info.samplerate)
print("channels:", info.channels)
print("frames:", info.frames)
print("duration:", info.duration)
print("format:", info.format, "subtype:", info.subtype)

y, sr = librosa.load(AUDIO, sr=None, mono=False)
print("loaded shape:", y.shape, "sr:", sr)
y_mono = librosa.to_mono(y)
print("mono duration:", len(y_mono) / sr)

# 统一 22050 单声道做节奏分析
y22 = librosa.resample(y_mono, orig_sr=sr, target_sr=22050) if sr != 22050 else y_mono
np.save(r"work\_y22.npy", y22.astype(np.float32))

onset = librosa.onset.onset_strength(y=y22, sr=22050, hop_length=256)
print("onset frames:", len(onset))

for start_bpm in (None, 60, 80, 100, 120, 140, 160, 180):
    kw = {} if start_bpm is None else {"start_bpm": start_bpm}
    tempo, beats = librosa.beat.beat_track(onset_envelope=onset, sr=22050, hop_length=256, **kw)
    bt = librosa.frames_to_time(beats, sr=22050, hop_length=256)
    print(f"start_bpm={start_bpm}: tempo={float(np.atleast_1d(tempo)[0]):.3f}, n_beats={len(beats)}, first={bt[:3] if len(bt) else None}")

# 全局 tempo 估计
tempo_glob = librosa.feature.tempo(onset_envelope=onset, sr=22050, hop_length=256, aggregate=None)
print("tempo agg none shape:", np.shape(tempo_glob), "median:", float(np.median(tempo_glob)))

# 自相关近似（用 onset envelope 的 AC）
ac = librosa.autocorrelate(onset, max_size=len(onset))
hop_t = 256 / 22050
lag = np.argmax(ac[len(ac) // 8:]) + len(ac) // 8
print("ac peak lag frames:", lag, "-> bpm:", 60.0 / (lag * hop_t))

# RMS 能量序列，用于后续段落/静音分析
rms = librosa.feature.rms(y=y22, frame_length=2048, hop_length=512)[0]
t_rms = librosa.frames_to_time(np.arange(len(rms)), sr=22050, hop_length=512)
np.savez(r"work\_feat.npz", onset=onset, rms=rms, t_rms=t_rms)
print("rms min/max/mean:", float(rms.min()), float(rms.max()), float(rms.mean()))
print("peak abs:", float(np.abs(y_mono).max()))
