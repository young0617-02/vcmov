# -*- coding: utf-8 -*-
"""最终复核图：全曲波形+重拍+段落，以及两处放大。"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SR = 22050
y = np.load(r"work\_y22.npy")
d = json.load(open(r"work\bgm-beats.json", encoding="utf-8"))
db = d["downbeats"]
t = np.arange(len(y)) / SR

fig, axes = plt.subplots(3, 1, figsize=(26, 13))
ax = axes[0]
ax.plot(t[::4], y[::4], lw=0.15, color="#444")
ax.set_xlim(0, len(y) / SR)
ax.set_ylim(-1, 1)
for s in d["sections"]:
    ax.axvspan(s["startSec"], s["endSec"], alpha=0.10)
    ax.text((s["startSec"] + s["endSec"]) / 2, 0.88, s["nameZh"], ha="center", fontsize=9)
for x in db:
    ax.axvline(x, color="red", lw=0.7, alpha=0.75)
ax.set_title("full track: red = downbeats (47), shaded = sections")

for ax, (a, b) in zip(axes[1:], [(20, 30), (64, 74)]):
    i0, i1 = int(a * SR), int(b * SR)
    ax.plot(np.arange(i0, i1) / SR, y[i0:i1], lw=0.25, color="#222")
    for x in db:
        if a <= x <= b:
            ax.axvline(x, color="red", lw=1.6)
    for x in [b2 for b2 in d["beats"] if a <= b2 <= b]:
        ax.axvline(x, color="green", lw=0.7, alpha=0.55)
    ax.set_xlim(a, b)
    ax.set_ylim(-1, 1)
    ax.set_xticks(np.arange(a, b + 0.01, 0.5))
    ax.tick_params(axis="x", labelrotation=90)
    ax.set_title(f"zoom {a}-{b}s: red=downbeat, green=beat")
fig.tight_layout()
fig.savefig(r"work\_final_check.png", dpi=110)
print("ok")
