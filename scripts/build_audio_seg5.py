#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第五段（尾段 94.46–106.12s + 0.3s 静音）音轨构建
------------------------------------------------------------
* BGM 取 94.46–105.723（11.263s），在 105.723 重拍处硬切（留 8ms 去咔哒淡出）。
* 105.723–106.12 画面停住但音乐已收；106.12 起 0.30s 纯静音，与画面黑场对齐。
* 音效落点全部取自 downbeats[36..41]，写的是相对段首的本地时间。
* 电平定标沿用既有规则：音效目标峰值 = 该时刻 BGM 局部峰值 − X dB；整轨限幅到 −1 dBFS。
  本段没有分区电平（不像 seg4 的间奏要单独压到 −26 LUFS），所以不留头room，
  靠尾端限幅把峰值统一收在 −1 dBFS，与 seg4 的 −1.02 dBFS 对齐。

输出：build/seg5-mix.wav（11.9667s / 48k / 24bit / 立体声）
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
OUT_PATH = os.path.join(BUILD_DIR, "seg5-mix.wav")

SEG_START = 94.46
CUT_SEC = 106.12
MUSIC_END = 105.723                       # 音乐硬切点（最后一个重拍）
FPS = 30
TOTAL_FRAMES = 359                        # 350 内容 + 9 黑场
DURATION = TOTAL_FRAMES / FPS             # 11.9667s

HEADROOM_DB = 0.0


def decode_bgm_slice(start_sec: float, duration_sec: float) -> np.ndarray:
    out_wav = os.path.join(BUILD_DIR, "_bgm_slice_seg5.wav")
    cmd = [FFMPEG, "-y", "-v", "error", "-ss", f"{start_sec:.6f}", "-i", BGM_PATH,
           "-t", f"{duration_sec:.6f}", "-ar", str(SR), "-ac", "2",
           "-c:a", "pcm_s24le", out_wav]
    subprocess.run(cmd, check=True)
    data, sr = sf.read(out_wav, dtype="float32", always_2d=True)
    assert sr == SR, f"BGM 重采样失败：{sr}"
    return data


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    downbeats = [float(t) for t in beat_data["downbeats"]]

    total = int(round(DURATION * SR))
    music_len = int(round((MUSIC_END - SEG_START) * SR))
    bgm = decode_bgm_slice(SEG_START, MUSIC_END - SEG_START)
    if len(bgm) < music_len:
        bgm = np.pad(bgm, ((0, music_len - len(bgm)), (0, 0)))
    bgm = bgm[:music_len].copy()

    # 硬切：8ms 淡出避免咔哒；之后整段静音
    fo = min(int(0.008 * SR), music_len)
    bgm[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

    bgm *= 10 ** (HEADROOM_DB / 20.0)
    print(f"[INFO] BGM 头room {HEADROOM_DB:+.1f}dB（本段不分小区电平，交由尾端限幅统一）")
    print(f"[INFO] BGM 94.460–{MUSIC_END:.3f}s 硬切（{music_len / SR:.4f}s），"
          f"其后 {(DURATION - MUSIC_END + SEG_START):.3f}s 静音")

    mix = np.zeros((total, 2), dtype=np.float32)
    mix[:music_len] = bgm

    b0 = next(t for t in downbeats if abs(t - 94.456) < 0.01)
    beats = [t for t in downbeats if b0 - 1e-6 <= t <= MUSIC_END + 0.01]
    assert len(beats) == 6, f"尾段应有 6 个重拍，实际 {len(beats)}"

    # (相对拍号, 类型, 素材, 相对BGM电平dB, 声像)
    events: list[tuple[int, str, str, float, float]] = [
        (0, "land", "bassdrum_hit.wav", -8, 0.0),
        (1, "tick", "clock_tick.ogg", -14, -0.30),
        (2, "structure", "pizz_cello_C3.wav", -12, 0.15),
        (3, "structure", "pizz_cello_D4.wav", -12, -0.15),
        (4, "cost", "bassdrum_muted.wav", -12, 0.0),
        (5, "land", "bassdrum_fff.wav", -5, 0.0),
    ]

    print(f"{'本地时间':>8} {'类型':<10} {'素材':<20} {'BGM局部峰值':>11} {'音效峰值':>9}")
    for bi, kind, name, rel_db, pan in events:
        local_t = max(0.0, beats[bi] - SEG_START)
        sfx_data = apply_fades(load_sfx(name))
        c = int(round(local_t * SR))
        lo = max(0, c - int(0.15 * SR))
        hi = min(music_len, c + int(0.30 * SR))
        bgm_peak = float(np.max(np.abs(bgm[lo:hi]))) if hi > lo else 0.0
        target = max(bgm_peak * (10 ** (rel_db / 20.0)), 1e-6)
        if kind == "tick":
            target = max(target, 10 ** (-26 / 20.0))
        l_gain = target * min(1.0, 1.0 - max(0.0, pan))
        r_gain = target * min(1.0, 1.0 + min(0.0, pan))
        seg = sfx_data.copy()
        seg[:, 0] *= l_gain
        seg[:, 1] *= r_gain
        # 不越过音乐硬切点：音效在 105.723 之后一律不发声
        end = min(music_len, c + len(seg))
        if end > c:
            mix[c:end] += seg[:end - c]
        print(f"{local_t:8.3f} {kind:<10} {name:<20} "
              f"{20 * np.log10(max(bgm_peak, 1e-9)):9.1f}dB "
              f"{20 * np.log10(max(target, 1e-9)):8.1f}dB")

    peak = float(np.max(np.abs(mix)))
    if peak > 0.891:
        mix *= 0.891 / peak
        print(f"[LIMIT] 峰值 {20 * np.log10(peak):.2f}dBFS -> -1.00dBFS")
    tail_silence = int(round((DURATION - (MUSIC_END - SEG_START)) * SR))
    print(f"[INFO] 最终峰值 {20 * np.log10(max(float(np.max(np.abs(mix))), 1e-9)):.2f}dBFS，"
          f"时长 {len(mix) / SR:.4f}s，尾部静音 {tail_silence / SR:.3f}s")
    tail = mix[-tail_silence:]
    print(f"[INFO] 尾部静音段实测峰值 "
          f"{20 * np.log10(max(float(np.max(np.abs(tail))), 1e-12)):.1f}dBFS")

    sf.write(OUT_PATH, mix, SR, subtype="PCM_24")
    print(f"[DONE] 混音 -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
