# -*- coding: utf-8 -*-
"""节拍追踪 + 重拍相位检测 + 可视化叠加图。"""
import json

import librosa
import numpy as np

SR = 22050
HOP = 256

y = np.load(r"work\_y22.npy")

onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
onset_lo = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=20, fmax=150, n_mels=32)
onset_hi = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=2000, fmax=8000, n_mels=64)

tempo, beat_frames = librosa.beat.beat_track(
    onset_envelope=onset, sr=SR, hop_length=HOP, bpm=110, tightness=100, trim=False
)
tempo = float(np.atleast_1d(tempo)[0])
beat_times = librosa.frames_to_time(beat_frames, sr=SR, hop_length=HOP)
np.save(r"work\_beats_raw.npy", beat_times)

ioi = np.diff(beat_times)
print(f"tempo={tempo:.3f} bpm  n_beats={len(beat_times)}")
print(f"IOI median={np.median(ioi)*1000:.1f}ms mean={ioi.mean()*1000:.1f} std={ioi.std()*1000:.1f} "
      f"min={ioi.min()*1000:.1f} max={ioi.max()*1000:.1f}")
print(f"=> median BPM {60/np.median(ioi):.3f}, beats span {beat_times[0]:.3f}..{beat_times[-1]:.3f}")
# 线性回归检查速度漂移
idx = np.arange(len(beat_times))
slope, intercept = np.polyfit(idx, beat_times, 1)
print(f"linear fit: {slope*1000:.2f} ms/beat -> {60/slope:.3f} bpm, intercept {intercept:.3f}s")
resid = beat_times - (slope * idx + intercept)
print(f"residual max {np.abs(resid).max()*1000:.1f}ms, std {resid.std()*1000:.1f}ms")


def at(env, times, win=0.04):
    """取 beat 附近窗口内的最大值。"""
    out = np.zeros(len(times))
    for i, t0 in enumerate(times):
        a = int(round((t0 - win) * SR / HOP))
        b = int(round((t0 + win) * SR / HOP))
        a = max(a, 0)
        b = min(b + 1, len(env))
        out[i] = env[a:b].max()
    return out


full_at = at(onset, beat_times)
lo_at = at(onset_lo, beat_times)
hi_at = at(onset_hi, beat_times)

chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)
chroma_sync = librosa.util.sync(chroma, beat_frames, aggregate=np.median)
chroma_change = np.zeros(chroma_sync.shape[1])
for i in range(1, chroma_sync.shape[1]):
    a, b = chroma_sync[:, i - 1], chroma_sync[:, i]
    na, nb = np.linalg.norm(a) + 1e-9, np.linalg.norm(b) + 1e-9
    chroma_change[i] = 1 - float(np.dot(a, b) / (na * nb))
# 对齐到 beat 数量
n = min(len(beat_times), len(chroma_change))
full_at, lo_at, hi_at, chroma_change = full_at[:n], lo_at[:n], hi_at[:n], chroma_change[:n]
beat_times = beat_times[:n]


def z(x):
    return (x - x.mean()) / (x.std() + 1e-9)


score = 1.0 * z(lo_at) + 0.8 * z(full_at) + 1.0 * z(chroma_change) - 0.5 * z(hi_at)
print("\nbeat 前 40 拍的特征（t, low, full, hi, chromachg, score）：")
for i in range(min(40, n)):
    print(f"{i:3d} {beat_times[i]:7.3f} {lo_at[i]:6.3f} {full_at[i]:6.3f} {hi_at[i]:6.3f} "
          f"{chroma_change[i]:6.3f} {score[i]:6.3f}")

print("\n各相位平均得分（0=假定第1拍）:")
for p in range(4):
    sel = np.arange(p, n, 4)
    print(f"phase {p}: score={score[sel].mean():+.3f} low={z(lo_at)[sel].mean():+.3f} "
          f"full={z(full_at)[sel].mean():+.3f} chroma={z(chroma_change)[sel].mean():+.3f} "
          f"hi={z(hi_at)[sel].mean():+.3f} n={len(sel)}")

best_p = int(np.argmax([score[p::4].mean() for p in range(4)]))
print("best phase:", best_p)

# 分窗相位稳定性检查（每 64 拍一个窗口，步长 16）
print("\n窗口相位稳定性（64 拍窗，步长 16）:")
for s in range(0, n - 64, 16):
    seg = score[s:s + 64]
    ps = [seg[p::4].mean() for p in range(4)]
    print(f"beats {s:3d}-{s+64:<3d} t={beat_times[s]:6.2f}-{beat_times[s+63]:6.2f} "
          f"best={int(np.argmax(ps))} scores={[round(v,2) for v in ps]}")

np.savez(r"work\_beatfeat.npz", beat_times=beat_times, score=score,
         lo_at=lo_at, full_at=full_at, hi_at=hi_at, chroma_change=chroma_change,
         onset=onset, onset_lo=onset_lo, onset_hi=onset_hi, tempo=tempo)
