#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 试片音轨构建：BGM 取 0–10.66s + 按重拍摆放 CC0 乐器音效。
------------------------------------------------------------
规则：
  * 音效时间点只来自 work/bgm-beats.json（重拍/拍点），不手写帧号或时间。
  * 音色按动作类型固定：
      时间流逝 -> 钟表 tick；结构建立 -> 拨弦；奖励/增长 -> 马林巴；代价/下坠 -> 低音鼓闷击。
    首个重拍额外叠加低音鼓强击作为明确落点音。
  * BGM 主导：每个音效的目标峰值按“该时刻 BGM 局部峰值 - X dB”计算，
    保证音效不压过底鼓；仅弱起段的钟表 tick 设绝对下限，保证可闻。
输出：build/mix.wav（48kHz / 24bit / 立体声）
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline.json")
BGM_PATH = os.path.join(ROOT, "assets", "bgm.mp3")
SFX_DIR = os.path.join(ROOT, "assets", "sfx")
BUILD_DIR = os.path.join(ROOT, "build")
FFMPEG = os.path.join(ROOT, "tools", "ffmpeg.exe")

SR = 48000
FPS = 30


def decode_bgm_slice(duration_sec: float) -> np.ndarray:
    """用随工程的 ffmpeg 解码 BGM 前段，重采样到 48k 立体声，避免依赖系统解码器。"""
    out_wav = os.path.join(BUILD_DIR, "_bgm_slice.wav")
    cmd = [
        FFMPEG, "-y", "-v", "error",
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


def load_sfx(name: str) -> np.ndarray:
    """读取音效并统一为 48k 立体声，裁掉首尾静音，归一化到峰值 1.0。"""
    path = os.path.join(SFX_DIR, name)
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    if sr != SR:
        g = np.gcd(int(sr), SR)
        data = resample_poly(data, SR // g, int(sr) // g, axis=0).astype(np.float32)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    # 裁掉引子静音（以峰值 2% 为阈），保留 2ms 预卷
    peak = float(np.max(np.abs(data)))
    if peak <= 0:
        return data
    idx = np.argmax(np.abs(data) > peak * 0.02)
    pre = int(0.002 * SR)
    start = max(0, idx - pre)
    end = len(data)
    # 裁掉尾部低于 -60dB 的尾巴
    thr = peak * 1e-3
    last = len(data) - 1 - int(np.argmax(np.abs(data[::-1]) > thr))
    end = min(end, last + 1)
    data = data[start:end].copy()
    data /= max(float(np.max(np.abs(data))), 1e-9)
    return data


def apply_fades(data: np.ndarray) -> np.ndarray:
    """2ms 淡入 + 末段 40ms 淡出，避免爆音。"""
    n = len(data)
    fi = min(int(0.002 * SR), n)
    fo = min(int(0.040 * SR), n)
    if n == 0:
        return data
    env = np.ones(n, dtype=np.float32)
    env[:fi] = np.linspace(0.0, 1.0, fi, endpoint=False)
    env[n - fo:] = np.linspace(1.0, 0.0, fo, endpoint=True)
    return data * env[:, None]


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    with open(TIMELINE_PATH, "r", encoding="utf-8") as f:
        timeline = json.load(f)

    beats = [float(t) for t in beat_data["beats"]]
    downbeats = [float(t) for t in beat_data["downbeats"]]
    duration = timeline["durationSec"]
    total_samples = int(round(duration * SR))

    bgm = decode_bgm_slice(duration)
    if len(bgm) < total_samples:
        bgm = np.pad(bgm, ((0, total_samples - len(bgm)), (0, 0)))
    bgm = bgm[:total_samples]
    mix = bgm.copy()

    # 音效事件：时间全部取自拍点数据
    # kind: land=落点, cost=代价, structure=结构, reward=奖励, tick=时间流逝
    events = [
        {"t": beats[0], "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": -0.35},
        {"t": beats[1], "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": 0.35},
        {"t": beats[2], "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": -0.35},
        {"t": downbeats[0], "kind": "land", "sfx": "bassdrum_fff.wav", "rel_db": -4, "pan": 0.0},
        {"t": downbeats[0], "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -9, "pan": 0.18},
        {"t": downbeats[1], "kind": "reward", "sfx": "marimba_G4.wav", "rel_db": -11, "pan": -0.15},
        {"t": downbeats[1], "kind": "structure", "sfx": "pizz_cello_D4.wav", "rel_db": -9, "pan": -0.2},
        {"t": downbeats[2], "kind": "cost", "sfx": "bassdrum_muted.wav", "rel_db": -5, "pan": 0.0},
        {"t": downbeats[3], "kind": "tick", "sfx": "clock_tick.ogg", "rel_db": -8, "pan": 0.35},
        {"t": downbeats[3], "kind": "structure", "sfx": "pizz_cello_C3.wav", "rel_db": -10, "pan": -0.15},
    ]

    print(f"{'时间':>7} {'类型':<10} {'素材':<20} {'BGM局部峰值':>10} {'音效峰值':>9}  {'关系':>8}")
    for ev in events:
        sfx_data = apply_fades(load_sfx(ev["sfx"]))
        # 该时刻 BGM 局部峰值（-150ms ~ +300ms），用于确定音效不得超过的电平
        c = int(ev["t"] * SR)
        lo = max(0, c - int(0.15 * SR))
        hi = min(total_samples, c + int(0.30 * SR))
        bgm_peak = float(np.max(np.abs(bgm[lo:hi]))) if hi > lo else 0.0
        target_peak = bgm_peak * (10 ** (ev["rel_db"] / 20.0))
        if ev["kind"] == "tick":
            target_peak = max(target_peak, 10 ** (-26 / 20.0))  # 弱起段可闻下限 -26dBFS
        gain = target_peak  # 素材已归一化到 1.0
        # 声像
        pan = ev["pan"]
        l_gain = gain * min(1.0, 1.0 - max(0.0, pan))
        r_gain = gain * min(1.0, 1.0 + min(0.0, pan))
        seg = sfx_data.copy()
        seg[:, 0] *= l_gain
        seg[:, 1] *= r_gain

        start = c
        end = min(total_samples, start + len(seg))
        if end > start:
            mix[start:end] += seg[:end - start]
        relation = "低于BGM" if target_peak <= bgm_peak + 1e-9 else "高于BGM"
        print(f"{ev['t']:7.3f} {ev['kind']:<10} {ev['sfx']:<20} "
              f"{20 * np.log10(max(bgm_peak, 1e-9)):9.1f}dB "
              f"{20 * np.log10(max(target_peak, 1e-9)):8.1f}dB  {relation:>8}")

    # 峰值限制到 -1dBFS（仅在需要时整体缩放，保相对关系）
    peak = float(np.max(np.abs(mix)))
    if peak > 0.891:
        mix *= 0.891 / peak
        print(f"[LIMIT] 峰值 {20 * np.log10(peak):.2f}dBFS -> -1.00dBFS")
    print(f"[INFO] 最终峰值 {20 * np.log10(max(float(np.max(np.abs(mix))), 1e-9)):.2f}dBFS，"
          f"时长 {len(mix) / SR:.4f}s")

    out = os.path.join(BUILD_DIR, "mix.wav")
    sf.write(out, mix, SR, subtype="PCM_24")
    print(f"[DONE] 混音 -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
