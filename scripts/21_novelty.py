# -*- coding: utf-8 -*-
"""基于小节级特征的自相似度（Foote novelty）结构边界检测。"""
import json
import numpy as np
import librosa

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
mel = librosa.feature.melspectrogram(y=y, sr=SR, n_fft=2048, hop_length=HOP, n_mels=64)
mfcc = librosa.feature.mfcc(S=librosa.power_to_db(mel), n_mfcc=20)
chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)
rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]

T_A, PH_A = 0.531472, 0.5622
T_B, PH_B = 0.563367, 58.4006
beat_times = []
k = 0
while PH_A + k * T_A <= 54.45:
    beat_times.append(PH_A + k * T_A)
    k += 1
k = 0
while PH_B + k * T_B <= 106.11:
    beat_times.append(PH_B + k * T_B)
    k += 1
frames = librosa.time_to_frames(np.array(beat_times), sr=SR, hop_length=HOP)
frames = np.clip(frames, 0, mfcc.shape[1] - 1)

feat = np.vstack([librosa.util.normalize(mfcc[:, frames], axis=0),
                  librosa.util.normalize(chroma[:, frames], axis=0),
                  librosa.util.normalize(np.log1p(rms[frames])[None, :], axis=1)])
X = feat.T  # (n_beats, dim)
# 小节级（4 拍）
nbar = len(X) // 4
XB = X[:nbar * 4].reshape(nbar, 4, X.shape[1]).mean(axis=1)
XB = (XB - XB.mean(0)) / (XB.std(0) + 1e-9)
# 自相似 + 棋盘核
sim = np.clip(XB @ XB.T / XB.shape[1], -1, 1)
# 平滑相似度
from scipy.ndimage import uniform_filter
sim = uniform_filter(sim, size=(3, 3))
size = 4  # 前后各 4 小节
nov = np.zeros(nbar)
for i in range(size, nbar - size):
    G = np.zeros((2 * size, 2 * size))
    G[:size, :size] = 1
    G[size:, size:] = 1
    G[:size, size:] = -1
    G[size:, :size] = -1
    nov[i] = np.sum(G * sim[i - size:i + size, i - size:i + size])
print("bar  t_start  novelty   (只显示局部极大)")
peaks = []
for i in range(2, nbar - 2):
    if nov[i] > 0.15 and nov[i] >= nov[i - 1] and nov[i] >= nov[i + 1]:
        peaks.append((beat_times[i * 4], nov[i]))
        print(f"{i:3d}  {beat_times[i*4]:7.2f}  {nov[i]:.3f}")
print("\n全部 novelty:")
for i in range(nbar):
    print(f"{i:3d} {beat_times[i*4]:7.2f} {nov[i]:+.3f} {'*' * int(max(0, nov[i]) * 30)}")
