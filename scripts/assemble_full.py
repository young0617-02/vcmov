#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全片装配（第一步：v1 完整版）
------------------------------------------------------------
把五段已验收成片按**绝对时间轴**拼成一条连续母版：
  0.000–10.660  开头段（纯排版 v1，320 帧但只取到 10.66）
  10.660–17.040 seg2-pure
  17.040–54.450 seg3-drop1-pure
  54.450–94.460 seg4-drop2
  94.460–106.120 seg5 v2

做法（不是简单 concat）：
  * 视频：按全局 30fps 网格逐帧重建。第 k 帧时刻 tk=k/30，归属区间 [start,end) 的段，
    取该段本地第 round((tk-start)*30) 帧；越界则夹到段末帧（只在段长取整差 1 帧时发生）。
    这样段首段尾既不重叠也不留缝，开头段多出的 6.7ms 自然被裁掉。
  * 音频：按 tl 把各段无损 wav 写进同一条母带，段长取整造成的 <=13ms 缺口用
    前后样本线性插值补上（避免出现数字静音台阶）。

输出：build/frames_full/0000.png…、build/full-master.wav、work/beats-full.json
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
OUT_FRAMES = os.path.join(BUILD, "frames_full")
MASTER_WAV = os.path.join(BUILD, "full-master.wav")

FPS = 30
TOTAL_SEC = 106.12
TOTAL_FRAMES = int(round(TOTAL_SEC * FPS))   # 3184 帧 = 106.1333s
SR = 48000

# (名称, 帧目录, 段首绝对秒, 帧数, 混音 wav)
SEGS = [
    ("seg1-opening", "frames", 0.0, 320, "mix.wav"),
    ("seg2-pure", "frames_seg2_pure", 10.66, 191, "seg2-mix.wav"),
    ("seg3-drop1", "frames_seg3_pure", 17.038, 1122, "seg3-mix.wav"),
    ("seg4-drop2", "frames_seg4", 54.45, 1200, "seg4-mix.wav"),
    ("seg5-ending", "frames_seg5", 94.46, 359, "seg5-mix.wav"),
]

# v2 接缝精修：每段首帧压在重拍所在帧上；若该段第 0 帧本身是空白（遮罩揭示从 0 开始），
# 丢掉这 1 帧空白首帧，让第一帧"可见内容"压在拍点上，避免"停住 → 空一下 → 再入场"。
# 实测：seg2/seg3 第 0 帧即有内容（轨道节点 / 硬币），不丢；seg4/seg5 第 0 帧为纯背景，丢 1 帧。
SKIP = {
    "seg2-pure": 0,
    "seg3-drop1": 0,
    "seg4-drop2": 1,
    "seg5-ending": 1,
}


def main() -> int:
    os.makedirs(OUT_FRAMES, exist_ok=True)
    for n in os.listdir(OUT_FRAMES):
        if n.lower().endswith(".png"):
            os.remove(os.path.join(OUT_FRAMES, n))

    # ---------------- 视频：全局网格逐帧映射 ----------------
    src_cache: dict[str, list[str]] = {}
    for name, d, _, _, _ in SEGS:
        p = os.path.join(BUILD, d)
        names = sorted(n for n in os.listdir(p) if n.lower().endswith(".png"))
        assert len(names) > 0, f"帧目录为空：{p}"
        src_cache[name] = names

    stats: dict[str, int] = {s[0]: 0 for s in SEGS}
    held: list[tuple[int, str]] = []
    # 段首放置帧号 = 重拍所在帧；段与段之间不重叠、不留缝
    starts = [int(round(t0 * FPS)) for _, _, t0, _, _ in SEGS]
    assert starts[0] == 0 and all(b > a for a, b in zip(starts, starts[1:])), starts
    for k in range(TOTAL_FRAMES):
        idx = 0
        for j in range(len(SEGS)):
            if k >= starts[j]:
                idx = j
        name, d, t0, n, _ = SEGS[idx]
        skip = SKIP.get(name, 0)
        local = k - starts[idx] + skip
        if local < 0:
            local = 0
        if local >= n:
            held.append((k, name))
            local = n - 1
        src = os.path.join(BUILD, d, src_cache[name][local])
        dst = os.path.join(OUT_FRAMES, f"{k:04d}.png")
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)
        stats[name] += 1

    print(f"[VIDEO] 共 {TOTAL_FRAMES} 帧 = {TOTAL_FRAMES / FPS:.4f}s")
    for i, (name, _, t0, n, _) in enumerate(SEGS):
        print(f"        {name:<14} 拍点帧 {starts[i]:>4}  {stats[name]:>5} 帧"
              f"（源 {n} 帧，跳过首帧 {SKIP.get(name, 0)} 帧）")
    if held:
        print(f"[VIDEO] 段末取整差导致的重复帧：{held}")

    # ---------------- 音频：按绝对时间写进母带 ----------------
    total_samples = int(round(TOTAL_FRAMES / FPS * SR))
    master = np.zeros((total_samples, 2), dtype=np.float32)
    covered = np.zeros(total_samples, dtype=bool)
    print(f"[AUDIO] 母带 {total_samples} 采样 = {total_samples / SR:.4f}s")

    for i, (name, _, t0, _, wav_name) in enumerate(SEGS):
        t1 = SEGS[i + 1][2] if i + 1 < len(SEGS) else TOTAL_SEC
        a = int(round(t0 * SR))
        b = min(total_samples, int(round(t1 * SR)))
        data, sr = sf.read(os.path.join(BUILD, wav_name), dtype="float32", always_2d=True)
        assert sr == SR, f"{wav_name} 采样率 {sr} != {SR}"
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        n = min(len(data), b - a)
        master[a:a + n] = data[:n]
        covered[a:a + n] = True
        hole = (b - a) - n
        print(f"        {name:<14} {a / SR:8.3f}–{b / SR:8.3f}s  "
              f"写入 {n / SR:7.4f}s  缺口 {hole / SR * 1000:5.2f}ms")

    # 缺口线性插值（段长取整造成，最长 13ms），避免数字静音台阶
    idx = np.where(covered)[0]
    first, last = int(idx[0]), int(idx[-1])
    gaps = 0
    i = first
    while i <= last:
        if not covered[i]:
            j = i
            while j <= last and not covered[j]:
                j += 1
            left = master[i - 1] if i > 0 else np.zeros(2, dtype=np.float32)
            right = master[j] if j < total_samples else left
            span = j - i
            for c in range(2):
                master[i:j, c] = np.linspace(left[c], right[c], span, endpoint=False)
            gaps += 1
            print(f"[AUDIO] 补缝 {i / SR:.4f}–{j / SR:.4f}s（{span} 采样）")
            i = j
        else:
            i += 1
    if gaps == 0:
        print("[AUDIO] 无缺口")

    peak = float(np.max(np.abs(master)))
    print(f"[AUDIO] 母带峰值 {20 * np.log10(max(peak, 1e-9)):.2f}dBFS")
    sf.write(MASTER_WAV, master, SR, subtype="PCM_24")
    print(f"[DONE] 母带 -> {MASTER_WAV}")

    # ---------------- 全片拍点表（绝对时间，用于整片卡点校验） ----------------
    with open(os.path.join(ROOT, "work", "bgm-beats.json"), "r", encoding="utf-8") as f:
        downbeats = [float(t) for t in json.load(f)["downbeats"]]
    change_beats = (
        downbeats[0:4]          # seg1
        + downbeats[4:7]        # seg2（10.660 / 12.786 / 14.912）
        + downbeats[7:25]       # seg3 18 拍
        + downbeats[25:41]      # seg4 16 拍
        + downbeats[41:46]      # seg5 5 拍（105.723 为静置位，不计）
    )
    with open(os.path.join(ROOT, "work", "beats-full.json"), "w", encoding="utf-8") as f:
        json.dump({"fps": FPS, "downbeats": change_beats}, f, indent=2)
    print(f"[DONE] 全片变化拍点 {len(change_beats)} 个 -> work/beats-full.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
