# -*- coding: utf-8 -*-
"""检查节拍序列异常（跳拍/插拍/漂移）。"""
import numpy as np

d = np.load(r"work\_beatfeat.npz")
bt = d["beat_times"]
ioi = np.diff(bt)
print("index time ioi_ms dev_from_prev_ms cumulative_resid")
med = np.median(ioi)
acc = 0.0
for i, t in enumerate(bt):
    if i == 0:
        print(f"{i:3d} {t:7.3f}")
        continue
    dev = (ioi[i - 1] - med) * 1000
    acc += dev
    flag = " <<<" if abs(dev) > 40 else ""
    if abs(dev) > 25 or i % 10 == 0:
        print(f"{i:3d} {t:7.3f} {ioi[i-1]*1000:7.1f} {dev:+8.1f} {acc:+8.1f}{flag}")
print("\n显著的 IOI 异常:")
for i in range(1, len(bt)):
    if abs(ioi[i - 1] - med) > 0.04:
        print(f"beat {i-1}->{i}: t={bt[i-1]:.3f}->{bt[i]:.3f} ioi={ioi[i-1]*1000:.1f}ms "
              f"(median {med*1000:.1f})")
