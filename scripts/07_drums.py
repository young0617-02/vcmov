# -*- coding: utf-8 -*-
"""逐拍鼓组特征：底鼓/军鼓/镲的能量与起音强度，用于判定小节重拍相位。"""
import librosa
import numpy as np

SR, HOP = 22050, 256
y = np.load(r"work\_y22.npy")
d = np.load(r"work\_beatfeat.npz")
bt = d["beat_times"]

S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)


def band(lo, hi):
    m = (freqs >= lo) & (freqs < hi)
    return S[m].sum(axis=0)


kick_e = band(35, 100)
snare_e = band(150, 400)
mid_e = band(1000, 3000)
hat_e = band(6000, 11000)

onset_kick = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=30, fmax=100, n_mels=24)
onset_snare = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=150, fmax=400, n_mels=32)
onset_hat = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, fmin=6000, fmax=10500, n_mels=32)


def peak(env, t, pre=0.03, post=0.09):
    a = max(int((t - pre) * SR / HOP), 0)
    b = min(int((t + post) * SR / HOP), len(env))
    return float(env[a:b].max()) if b > a else 0.0


rows = []
for i, t in enumerate(bt):
    rows.append(dict(i=i, t=t,
                     kick=peak(onset_kick, t), snare=peak(onset_snare, t),
                     hat=peak(onset_hat, t),
                     kick_e=peak(kick_e, t, 0.02, 0.12),
                     snare_e=peak(snare_e, t, 0.02, 0.12)))

# 归一化
for k in ("kick", "snare", "hat", "kick_e", "snare_e"):
    v = np.array([r[k] for r in rows])
    med, iqr = np.median(v), np.percentile(v, 75) - np.percentile(v, 25) + 1e-9
    for r, x in zip(rows, (v - med) / iqr):
        r[k + "_z"] = float(x)

print("i   t     kick  snare hat  ph  K S H")
for r in rows:
    ph = r["i"] % 4
    K = "K" if r["kick_z"] > 0.4 else "."
    Sn = "S" if r["snare_z"] > 0.4 else "."
    H = "h" if r["hat_z"] > 0.4 else "."
    print(f"{r['i']:3d} {r['t']:7.3f} {r['kick_z']:+5.1f} {r['snare_z']:+5.1f} {r['hat_z']:+5.1f} "
          f"{ph}  {K} {Sn} {H}")

# 相位统计：按段统计（0-54.5 与 57.5-106）
for name, (t0, t1) in {"A(0-54.5)": (0, 54.5), "B(57.5-106)": (57.5, 106)}.items():
    print(f"\n段 {name} 各相位均值：")
    for p in range(4):
        sel = [r for r in rows if t0 <= r["t"] < t1 and r["i"] % 4 == p]
        if not sel:
            continue
        print(f"  phase {p}: n={len(sel):3d} kick={np.mean([r['kick_z'] for r in sel]):+.2f} "
              f"snare={np.mean([r['snare_z'] for r in sel]):+.2f} "
              f"hat={np.mean([r['hat_z'] for r in sel]):+.2f} "
              f"kick_e={np.mean([r['kick_e_z'] for r in sel]):+.2f}")

import json
json.dump(rows, open(r"work\_beat_rows.json", "w"), ensure_ascii=False, indent=1)
