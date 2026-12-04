# -*- coding: utf-8 -*-
"""最终网格验证：重拍落点覆盖率、频段相位统计、段落边界、削波检查。"""
import json

import librosa
import numpy as np

SR, HOP = 22050, 64
FPS = SR / HOP
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t_env = np.load(r"work\_env64.npz")["t"]

frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                    backtrack=False, delta=0.008, wait=3)
ot = t_env[frames]

T_A, PH_A = 0.531472, 0.5622
T_B, PH_B = 0.563367, 58.4006

beats = []
k = 0
while PH_A + k * T_A <= 54.4:
    t = PH_A + k * T_A
    if t >= 0:
        beats.append({"sec": "A", "k": k, "t": t})
    k += 1
k = 0
while PH_B + k * T_B <= 106.123:
    beats.append({"sec": "B", "k": k, "t": PH_B + k * T_B})
    k += 1

S = np.abs(librosa.stft(y, n_fft=1024, hop_length=HOP))
freqs = librosa.fft_frequencies(sr=SR, n_fft=1024)
e_k = S[(freqs >= 35) & (freqs < 100)].sum(axis=0)
e_c = S[(freqs >= 1000) & (freqs < 5000)].sum(axis=0)
e_h = S[(freqs >= 6000) & (freqs < 11000)].sum(axis=0)


def win_mean(e, t, a=0.0, b=0.08):
    i0, i1 = int((t + a) * FPS), int((t + b) * FPS) + 1
    return float(e[max(i0, 0):max(i1, 0)].mean()) if i1 > i0 else 0.0


for b in beats:
    b["kickE"] = win_mean(e_k, b["t"])
    b["clapE"] = win_mean(e_c, b["t"])
    b["hatE"] = win_mean(e_h, b["t"])

# 归一化（段内）
for sec in ("A", "B"):
    sb = [b for b in beats if b["sec"] == sec]
    for key in ("kickE", "clapE", "hatE"):
        v = np.array([b[key] for b in sb])
        med = np.median(v)
        iqr = np.percentile(v, 75) - np.percentile(v, 25) + 1e-9
        for b, x in zip(sb, (v - med) / iqr):
            b[key + "_z"] = float(x)

print("=== 频段能量按相位（k mod 4）===")
for sec in ("A", "B"):
    print(f"\n段 {sec}:")
    for p in range(4):
        sel = [b for b in beats if b["sec"] == sec and b["k"] % 4 == p]
        print(f"  p{p}: n={len(sel):2d} kick {np.mean([b['kickE_z'] for b in sel]):+.2f} "
              f"clap {np.mean([b['clapE_z'] for b in sel]):+.2f} "
              f"hat {np.mean([b['hatE_z'] for b in sel]):+.2f}")

# 重拍落点覆盖率
print("\n=== 重拍处 ±40ms 内存在起音的比例 ===")
for sec, phase in (("A", 3), ("B", 0)):
    db = [b for b in beats if b["sec"] == sec and b["k"] % 4 == phase]
    hits = 0
    offs = []
    for b in db:
        near = ot[(ot >= b["t"] - 0.04) & (ot <= b["t"] + 0.04)]
        if len(near):
            hits += 1
            offs.append((near[np.argmin(np.abs(near - b["t"]))] - b["t"]) * 1000)
    print(f"  段 {sec}: {hits}/{len(db)} = {hits/len(db)*100:.0f}%, "
          f"偏移中位数 {np.median(offs):+.1f}ms, |偏移| 最大 {np.max(np.abs(offs)):.1f}ms")

# 段落边界：0.1s 高/低频能量比
hop = int(0.1 * SR)
rms10 = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
t10 = np.arange(len(rms10)) * 0.1
print("\n=== 10-18s 高频占比与 RMS ===")
for i, t in enumerate(t10):
    if 9.0 <= t < 18.0:
        i0 = int(t * SR)
        seg = y[i0:i0 + hop]
        if len(seg) < 100:
            continue
        Sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        fr = np.fft.rfftfreq(len(seg), 1 / SR)
        hi = Sp[(fr > 4000)].sum() / (Sp.sum() + 1e-9)
        print(f"{t:5.1f} rms={rms10[i]:.3f} hi4k={hi*100:4.1f}%")

# 削波与直流
print("\n=== 削波/直流 ===")
print("peak:", float(np.max(np.abs(y))), "samples>1.0:", int(np.sum(np.abs(y) > 1.0)),
      "ratio:", float(np.mean(np.abs(y) > 1.0)))
print("dc offset:", float(np.mean(y)))
print("末 0.3s RMS:", float(np.sqrt(np.mean(y[-int(0.3*SR):]**2))))
print("首 0.1s RMS:", float(np.sqrt(np.mean(y[:int(0.1*SR)]**2))))

json.dump([{k: (float(v) if isinstance(v, (np.floating, float)) else v) for k, v in b.items()}
           for b in beats], open(r"work\_final_beats_check.json", "w"),
          ensure_ascii=False, indent=1)
