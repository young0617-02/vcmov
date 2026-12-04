# -*- coding: utf-8 -*-
"""基于拟合网格的逐拍特征、相位（重拍）判定与小节周期检验。"""
import json

import librosa
import numpy as np

SR, HOP = 22050, 64
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t_env = np.load(r"work\_env64.npz")["t"]

S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
mel = librosa.feature.melspectrogram(S=S ** 2, sr=SR, n_fft=2048, hop_length=HOP, n_mels=64)
freqs_mel = librosa.mel_frequencies(n_mels=64, fmin=0, fmax=SR / 2)
low_idx = freqs_mel < 120
onset_low = librosa.onset.onset_strength(S=librosa.power_to_db(mel[low_idx] ** 0.5 + 1e-10),
                                         sr=SR, hop_length=HOP)
chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP, fmin=65, n_octaves=4)
# 低音色度（只取 50-250Hz 的 CQT）
bass_cqt = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=50, n_bins=36, bins_per_octave=12))
bass_chroma = librosa.feature.chroma_cqt(C=bass_cqt, sr=SR, hop_length=HOP)
fps = SR / HOP

def peak(env, t, pre=0.035, post=0.06):
    a = max(int((t - pre) * fps), 0)
    b = min(int((t + post) * fps) + 1, len(env))
    return float(env[a:b].max()) if b > a else 0.0


def frame(t):
    return min(max(int(round(t * fps)), 0), chroma.shape[1] - 1)


SECTIONS = [("A", 0.582, 0.53120, 0.10, 54.40),
            ("B", 58.430, 0.56280, 58.30, 106.00)]

beats = []
for name, phase0, T, t0, t1 in SECTIONS:
    k = 0
    while True:
        t = phase0 + k * T
        if t > t1 + 1e-6:
            break
        if t >= t0 - 1e-6:
            beats.append(dict(sec=name, k=k, t=t))
        k += 1

for b in beats:
    t = b["t"]
    b["low"] = peak(onset_low, t)
    b["full"] = peak(env, t)
    f = frame(t)
    b["bass"] = bass_chroma[:, f].copy()
    b["chr"] = chroma[:, f].copy()

# 逐拍差分
for i, b in enumerate(beats):
    if i == 0:
        b["bass_chg"] = 0.0
        b["chr_chg"] = 0.0
        continue
    a1, a2 = beats[i - 1], b
    def cosd(x, y):
        nx, ny = np.linalg.norm(x) + 1e-9, np.linalg.norm(y) + 1e-9
        return 1 - float(np.dot(x, y) / (nx * ny))
    b["bass_chg"] = cosd(a1["bass"], a2["bass"])
    b["chr_chg"] = cosd(a1["chr"], a2["chr"])

def z(vals):
    v = np.array(vals)
    return (v - np.median(v)) / (np.percentile(v, 75) - np.percentile(v, 25) + 1e-9)

for key in ("low", "full", "bass_chg", "chr_chg"):
    zz = z([b[key] for b in beats])
    for b, v in zip(beats, zz):
        b[key + "_z"] = float(v)

# 分相位统计（在各段内部重新编号，从段首拍=0）
for sec in ("A", "B"):
    print(f"\n=== 段 {sec} 相位统计（段首拍记为 phase 0）===")
    sb = [b for b in beats if b["sec"] == sec]
    for p in range(4):
        sel = [b for b in sb if b["k"] % 4 == p]
        print(f"phase {p}: n={len(sel):2d} low={np.mean([b['low_z'] for b in sel]):+.2f} "
              f"full={np.mean([b['full_z'] for b in sel]):+.2f} "
              f"bass_chg={np.mean([b['bass_chg_z'] for b in sel]):+.2f} "
              f"chr_chg={np.mean([b['chr_chg_z'] for b in sel]):+.2f}")

# 小节长度假设检验：特征向量在 beat 序列上的自相关
for sec in ("A", "B"):
    sb = [b for b in beats if b["sec"] == sec]
    mat = np.array([np.concatenate([b["bass"], b["chr"], [b["low_z"], b["full_z"]]]) for b in sb])
    mat = mat - mat.mean(axis=0)
    print(f"\n段 {sec} 小节周期自相关（lag 以拍计）:")
    for lag in range(1, 9):
        a = mat[:-lag]
        b2 = mat[lag:]
        num = np.sum(a * b2)
        den = np.sqrt(np.sum(a * a) * np.sum(b2 * b2)) + 1e-9
        print(f"  lag {lag}: corr={num/den:+.3f}")

print("\n=== 逐拍明细（前 48 拍）===")
print("sec k  t      low_z full_z basschg_z chrchg_z  相位标记")
for b in beats[:48]:
    marks = "".join(["K" if b["low_z"] > 0.5 else ".",
                     "S" if b["full_z"] > 0.5 else "."])
    print(f"{b['sec']} {b['k']:3d} {b['t']:7.3f} {b['low_z']:+6.2f} {b['full_z']:+6.2f} "
          f"{b['bass_chg_z']:+9.2f} {b['chr_chg_z']:+8.2f}  {marks}")

json.dump([{k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in b.items()} for b in beats],
          open(r"work\_grid_beats.json", "w"), ensure_ascii=False, indent=1)
print("\ntotal beats", len(beats))
