# -*- coding: utf-8 -*-
"""相位锁定回归：用真实起音精修 T 与相位；并检查尾段速度。"""
import numpy as np
import librosa

SR, HOP = 22050, 64
FPS = SR / HOP
y = np.load(r"work\_y22.npy")
env = np.load(r"work\_env64.npz")["env"]
t_env = np.load(r"work\_env64.npz")["t"]

frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                    backtrack=False, delta=0.01, wait=4)
ot = t_env[frames]
ost = env[frames]


def refine(t0, t1, T, ph, tol=0.06, iters=6, min_w=0.15):
    sel = (ot >= t0) & (ot <= t1) & (ost >= min_w)
    ts, ss = ot[sel], ost[sel]
    for _ in range(iters):
        n = np.round((ts - ph) / T)
        resid = ts - (ph + n * T)
        m = np.abs(resid) < tol
        if m.sum() < 10:
            return None
        A = np.vstack([np.ones(m.sum()), n[m]]).T
        w = ss[m]
        coef, *_ = np.linalg.lstsq(A * w[:, None], ts[m] * w, rcond=None)
        ph, T = coef[0], coef[1]
        tol = max(tol * 0.8, 0.03)
    n = np.round((ts - ph) / T)
    resid = ts - (ph + n * T)
    m = np.abs(resid) < 0.05
    return ph, T, m.sum(), len(ts), np.percentile(np.abs(resid[m]), 95), ts[m].min(), ts[m].max()


cases = [("A_full", 0.05, 54.4, 0.5312, 0.582),
         ("A_early", 0.05, 30.0, 0.5312, 0.582),
         ("A_late", 25.0, 54.4, 0.5312, 0.582),
         ("B_full", 58.3, 102.4, 0.5628, 58.43),
         ("B_early", 58.3, 80.0, 0.5628, 58.43),
         ("B_late", 75.0, 102.4, 0.5628, 58.43),
         ("B_tail", 94.0, 106.1, 0.5628, 58.43),
         ("tail2", 100.0, 106.12, 0.5628, 58.43)]
for name, t0, t1, T, ph in cases:
    r = refine(t0, t1, T, ph)
    if not r:
        print(f"{name}: 拟合失败")
        continue
    ph2, T2, nin, ntot, p95, tmin, tmax = r
    print(f"{name}: ph={ph2:.4f} T={T2:.6f} BPM={60/T2:.3f} inliers={nin}/{ntot} "
          f"p95resid={p95*1000:.1f}ms span={tmin:.2f}-{tmax:.2f}")

# 尾段局部速度（8s/4s 窗自相关，精细）
print("\n尾段局部速度:")
for t0 in (88, 92, 96, 98, 100, 102):
    a, b = int(t0 * FPS), int(min(t0 + 6, 106.1) * FPS)
    seg = env[a:b] - env[a:b].mean()
    ac = librosa.autocorrelate(seg, max_size=len(seg))
    lags = np.arange(int(FPS * 60 / 130), int(FPS * 60 / 90))
    # 抛物线插值峰值
    li = lags[np.argmax(ac[lags])]
    y0, y1, y2 = ac[li - 1], ac[li], ac[li + 1]
    delta = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    lag = li + delta
    print(f"  {t0}-{min(t0+6,106.1):.1f}s: lag={lag:.3f} frames -> {60*FPS/lag:.2f} BPM "
          f"(peak {ac[li]/ac[0]:.2f})")
