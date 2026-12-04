#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第三段（drop1 17.038–54.45s）音轨构建
------------------------------------------------------------
规则与 v1 / seg2 完全相同，只换时间窗口与落点：
  * BGM 截取 17.038–54.45s（48k / 24bit / 立体声）。
  * 所有落点只取自 work/bgm-beats.json（downbeat[7..24] 与相邻拍点），不写裸时间。
  * 动作—音色对应表（沿用，不新增乐器）：
      数值增长 → 马林巴（marimba，对应"马林巴/玻璃琴"一族）
      下坠 / 代价 → 低音鼓闷击（bassdrum_muted）
      时间流逝 → 钟表 tick（clock_tick）
      结构建立 → 拨弦（pizz_cello）
      落点 / 翻面 → 低音鼓强击（bassdrum_hit / bassdrum_fff）
  * 电平定标不变：音效目标峰值 = 该时刻 BGM 局部峰值（-150ms~+300ms）− X dB；
    tick 有绝对可闻下限 −26dBFS；整轨峰值限制到 −1dBFS。

本段落点（18 拍，块一→块四）：
  17.038 落点+结构 · 19.164 硬币滑走(代价) · 21.290/21.821 105 增长(两音)
  23.415 结构 · 25.541 结构 · 27.667 结构 · 29.793 tick · 31.919 下坠
  34.045 增长 · 36.171 结构 · 38.297/40.423/42.548 结构（三块建立/两次合拢）
  44.674 翻面落点 · 46.800 代价 · 48.926/49.458 两次 tick（红点分裂）
  51.052 下坠 · 53.178 空镜（不发声，交给抽空）

输出：build/seg3-mix.wav
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_audio import FFMPEG, ROOT, SR, apply_fades, load_sfx  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
BGM_PATH = os.path.join(ROOT, "assets", "bgm.mp3")
BUILD_DIR = os.path.join(ROOT, "build")
OUT_PATH = os.path.join(BUILD_DIR, "seg3-mix.wav")

SEG_START = 17.038
SEG_END = 54.45


def decode_bgm_slice(start_sec: float, duration_sec: float) -> np.ndarray:
    out_wav = os.path.join(BUILD_DIR, "_bgm_slice_seg3.wav")
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-ss", f"{start_sec:.6f}",
        "-i", BGM_PATH,
        "-t", f"{duration_sec:.6f}",
        "-ar", str(SR), "-ac", "2",
        "-c:a", "pcm_s24le",
        out_wav,
    ]
    subprocess.run(cmd, check=True)
    data, sr = sf.read(out_wav, dtype="float32", always_2d=True)
    assert sr == SR, f"BGM 重采样失败：{sr}"
    return data


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    beats = [float(t) for t in beat_data["beats"]]
    downbeats = [float(t) for t in beat_data["downbeats"]]

    def db(i: int) -> float:
        """本段第 i 拍（0 起）的绝对时间。"""
        return downbeats[7 + i]

    def next_beat(t: float) -> float:
        """t 之后的第一个拍点（用于滚动/分裂的收尾音）。"""
        return beats[beats.index(t) + 1]

    duration = SEG_END - SEG_START
    total_samples = int(round(duration * SR))
    bgm = decode_bgm_slice(SEG_START, duration)
    if len(bgm) < total_samples:
        bgm = np.pad(bgm, ((0, total_samples - len(bgm)), (0, 0)))
    bgm = bgm[:total_samples]
    mix = bgm.copy()

    events = [
        # 块一：硬币 / 两种去处
        {"t": db(0), "kind": "land", "sfx": "bassdrum_fff.wav", "rel_db": -3, "pan": 0.0},
        {"t": db(0), "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -10, "pan": 0.20},
        {"t": db(1), "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -11, "pan": -0.25},
        {"t": db(2), "kind": "value", "sfx": "marimba_G4.wav", "rel_db": -8, "pan": 0.25},
        {"t": next_beat(db(2)), "kind": "value", "sfx": "marimba_C6.wav", "rel_db": -9, "pan": 0.25},
        {"t": db(3), "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -10, "pan": 0.0},
        {"t": db(4), "kind": "structure", "sfx": "pizz_cello_D4.wav", "rel_db": -9, "pan": -0.20},
        # 块二：贴现曲线
        {"t": db(5), "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -11, "pan": 0.20},
        {"t": db(6), "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -9, "pan": -0.30},
        {"t": db(7), "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -9, "pan": 0.0},
        {"t": db(8), "kind": "value", "sfx": "marimba_G4.wav", "rel_db": -9, "pan": 0.30},
        # 块三：机制
        {"t": db(9), "kind": "structure", "sfx": "pizz_cello_D4.wav", "rel_db": -10, "pan": -0.15},
        {"t": db(10), "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -9, "pan": 0.0},
        {"t": db(11), "kind": "structure", "sfx": "pizz_cello_D4.wav", "rel_db": -10, "pan": 0.20},
        {"t": db(12), "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -10, "pan": -0.20},
        # 块四：翻面 / 一千次
        {"t": db(13), "kind": "land", "sfx": "bassdrum_hit.wav", "rel_db": -6, "pan": 0.0},
        {"t": db(14), "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -12, "pan": 0.0},
        {"t": db(15), "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -9, "pan": -0.30},
        {"t": next_beat(db(15)), "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -10, "pan": 0.30},
        {"t": db(16), "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -6, "pan": 0.0},
        # db(17) 53.178 空镜：不发声
    ]

    print(f"{'本地时间':>8} {'类型':<10} {'素材':<20} {'BGM局部峰值':>11} {'音效峰值':>9}")
    for ev in events:
        local_t = ev["t"] - SEG_START
        sfx_data = apply_fades(load_sfx(ev["sfx"]))
        c = int(round(local_t * SR))
        lo = max(0, c - int(0.15 * SR))
        hi = min(total_samples, c + int(0.30 * SR))
        bgm_peak = float(np.max(np.abs(bgm[lo:hi]))) if hi > lo else 0.0
        target_peak = bgm_peak * (10 ** (ev["rel_db"] / 20.0))
        if ev["kind"] == "tick":
            target_peak = max(target_peak, 10 ** (-26 / 20.0))
        pan = ev["pan"]
        l_gain = target_peak * min(1.0, 1.0 - max(0.0, pan))
        r_gain = target_peak * min(1.0, 1.0 + min(0.0, pan))
        seg = sfx_data.copy()
        seg[:, 0] *= l_gain
        seg[:, 1] *= r_gain
        start = max(0, c)
        end = min(total_samples, start + len(seg))
        if end > start:
            mix[start:end] += seg[:end - start]
        print(f"{local_t:8.3f} {ev['kind']:<10} {ev['sfx']:<20} "
              f"{20 * np.log10(max(bgm_peak, 1e-9)):9.1f}dB "
              f"{20 * np.log10(max(target_peak, 1e-9)):8.1f}dB")

    peak = float(np.max(np.abs(mix)))
    if peak > 0.891:
        mix *= 0.891 / peak
        print(f"[LIMIT] 峰值 {20 * np.log10(peak):.2f}dBFS -> -1.00dBFS")
    print(f"[INFO] 最终峰值 {20 * np.log10(max(float(np.max(np.abs(mix))), 1e-9)):.2f}dBFS，"
          f"时长 {len(mix) / SR:.4f}s，事件 {len(events)} 个")

    sf.write(OUT_PATH, mix, SR, subtype="PCM_24")
    print(f"[DONE] 混音 -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
