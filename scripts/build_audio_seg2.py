#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第二段（build 10.66–17.04s）音轨构建
------------------------------------------------------------
与 v1 同一套规则，只换时间窗口：
  * BGM 截取 10.66–17.04s（48k / 24bit / 立体声）。
  * 音效时间点只取自 work/bgm-beats.json（重拍或拍点），不写裸时间。
  * 音色对应表不变：时间流逝→钟表 tick；结构建立→大提琴拨弦；代价/下坠→低音鼓闷击；
    段首落点→低音鼓强击。
  * 电平定标不变：音效目标峰值 = 该时刻 BGM 局部峰值（-150ms~+300ms）− X dB；
    tick 有绝对可闻下限 −26dBFS；整轨峰值限制到 −1dBFS。

本段落点（绝对时间 → 本地）：
  10.660 落点 + 结构      12.786 时间流逝（数字开始滚动）
  13.317 时间流逝（滚动中） 14.912 结构 + 极轻的代价闷击（问句落地）

输出：build/seg2-mix.wav
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_audio import FFMPEG, ROOT, SFX_DIR, SR, apply_fades, load_sfx  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
BGM_PATH = os.path.join(ROOT, "assets", "bgm.mp3")
BUILD_DIR = os.path.join(ROOT, "build")
OUT_PATH = os.path.join(BUILD_DIR, "seg2-mix.wav")

SEG_START = 10.66
SEG_END = 17.04


def decode_bgm_slice(start_sec: float, duration_sec: float) -> np.ndarray:
    """从指定位置截取 BGM（解码后重采样到 48k 立体声），不依赖系统解码器。"""
    out_wav = os.path.join(BUILD_DIR, "_bgm_slice_seg2.wav")
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-ss", f"{start_sec:.6f}",
        "-i", BGM_PATH,
        "-t", f"{duration_sec:.6f}",
        "-ar", str(SR), "-ac", "2",
        "-c:a", "pcm_s24le",
        out_wav,
    ]
    import subprocess
    subprocess.run(cmd, check=True)
    data, sr = sf.read(out_wav, dtype="float32", always_2d=True)
    assert sr == SR, f"BGM 重采样失败：{sr}"
    return data


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    beats = [float(t) for t in beat_data["beats"]]
    downbeats = [float(t) for t in beat_data["downbeats"]]

    t_enter, t_five, t_ask = downbeats[4], downbeats[5], downbeats[6]
    # 滚动中点的 tick：12.786 之后的下一拍（取自拍点数组，不手写时间）
    i_five = beats.index(t_five)
    t_five_beat2 = beats[i_five + 1]

    duration = SEG_END - SEG_START
    total_samples = int(round(duration * SR))
    bgm = decode_bgm_slice(SEG_START, duration)
    if len(bgm) < total_samples:
        bgm = np.pad(bgm, ((0, total_samples - len(bgm)), (0, 0)))
    bgm = bgm[:total_samples]
    mix = bgm.copy()

    events = [
        {"t": t_enter, "kind": "land", "sfx": "bassdrum_fff.wav", "rel_db": -4, "pan": 0.0},
        {"t": t_enter, "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -9, "pan": 0.18},
        {"t": t_five, "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": -0.35},
        {"t": t_five_beat2, "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": 0.35},
        {"t": t_ask, "kind": "structure", "sfx": "pizz_cello_D4.wav", "rel_db": -9, "pan": -0.2},
        {"t": t_ask, "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -10, "pan": 0.0},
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
        gain = target_peak
        pan = ev["pan"]
        l_gain = gain * min(1.0, 1.0 - max(0.0, pan))
        r_gain = gain * min(1.0, 1.0 + min(0.0, pan))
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
          f"时长 {len(mix) / SR:.4f}s")

    sf.write(OUT_PATH, mix, SR, subtype="PCM_24")
    print(f"[DONE] 混音 -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
