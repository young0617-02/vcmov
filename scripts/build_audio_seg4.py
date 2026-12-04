#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第四段（间奏 + drop2 54.45–94.45s）音轨构建
------------------------------------------------------------
* 间奏 54.45–58.40：BGM 压到 -26 LUFS（用 ffmpeg loudnorm 实测后反算增益），
  叠加一枚立式钢琴 A3 单音（VSCO 2 CE，CC0）+ 2.8s 合成混响长尾。
* drop2 58.40–94.45：BGM 恢复原电平；音效落点全部取自 bgm-beats.json 的 downbeats[20..35]。
* 电平定标沿用既有规则：音效目标峰值 = 该时刻 BGM 局部峰值 − X dB；整轨限幅到 −1 dBFS。

输出：build/seg4-mix.wav（40.00s / 48k / 24bit / 立体声）
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_audio import FFMPEG, ROOT, SR, apply_fades, load_sfx  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
BGM_PATH = os.path.join(ROOT, "assets", "bgm.mp3")
BUILD_DIR = os.path.join(ROOT, "build")
OUT_PATH = os.path.join(BUILD_DIR, "seg4-mix.wav")

SEG_START = 54.45
SEG_END = 94.45
DURATION = SEG_END - SEG_START          # 40.00s
INTERLUDE_END = 58.401                   # drop2 第一拍
TARGET_LUFS = -26.0


def decode_bgm_slice(start_sec: float, duration_sec: float) -> np.ndarray:
    out_wav = os.path.join(BUILD_DIR, "_bgm_slice_seg4.wav")
    cmd = [FFMPEG, "-y", "-v", "error", "-ss", f"{start_sec:.6f}", "-i", BGM_PATH,
           "-t", f"{duration_sec:.6f}", "-ar", str(SR), "-ac", "2",
           "-c:a", "pcm_s24le", out_wav]
    subprocess.run(cmd, check=True)
    data, sr = sf.read(out_wav, dtype="float32", always_2d=True)
    assert sr == SR, f"BGM 重采样失败：{sr}"
    return data


def measure_lufs(data: np.ndarray) -> float:
    """用 ffmpeg loudnorm 实测一段音频的积分响度（LUFS）。"""
    tmp = os.path.join(BUILD_DIR, "_lufs_probe.wav")
    sf.write(tmp, data, SR, subtype="PCM_24")
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-i", tmp,
           "-af", "loudnorm=I=-23:TP=-2:LRA=11:print_format=json", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r'"input_i"\s*:\s*"(-?\d+(?:\.\d+)?)"', p.stderr)
    if not m:
        raise RuntimeError("loudnorm 未返回 input_i")
    return float(m.group(1))


def make_ir(seconds: float = 2.8, decay: float = 0.75, seed: int = 20261124) -> np.ndarray:
    """合成混响脉冲响应：指数衰减噪声，能量归一。"""
    rng = np.random.default_rng(seed)
    n = int(round(seconds * SR))
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t / decay)
    ir[: int(0.012 * SR)] *= np.linspace(0.0, 1.0, int(0.012 * SR))   # 去预延迟尖峰
    ir /= np.sqrt(np.sum(ir ** 2))
    return ir


def piano_with_reverb() -> np.ndarray:
    dry = load_sfx("piano_A3.wav")
    if dry.ndim == 1:
        dry = np.stack([dry, dry], axis=1)
    out = []
    for ch, seed in enumerate((20261124, 20261125)):
        ir = make_ir(seed=seed)
        wet = fftconvolve(dry[:, ch], ir)[: len(dry)]
        out.append(0.55 * dry[:, ch] + 0.62 * wet)
    sig = np.stack(out, axis=1).astype(np.float32)
    # 尾部 1.2s 淡出，避免截断
    tail = min(len(sig), int(1.2 * SR))
    sig[-tail:] *= np.linspace(1.0, 0.0, tail)[:, None]
    peak = float(np.max(np.abs(sig)))
    return sig * (10 ** (-13.0 / 20.0)) / max(peak, 1e-9)


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    downbeats = [float(t) for t in beat_data["downbeats"]]

    total = int(round(DURATION * SR))
    bgm = decode_bgm_slice(SEG_START, DURATION)
    if len(bgm) < total:
        bgm = np.pad(bgm, ((0, total - len(bgm)), (0, 0)))
    bgm = bgm[:total]

    # BGM 母带峰值贴在 0dBFS，先留 4dB 头room，避免叠加音效后被限幅整体压掉，
    # 也保证间奏能稳定落在 -26 LUFS（限幅若介入会把整轨连同间奏一起压暗）
    headroom_db = -4.0
    bgm *= 10 ** (headroom_db / 20.0)
    print(f"[INFO] BGM 预留 {headroom_db:+.1f}dB 头room（母带峰值 0dBFS）")

    # 间奏：BGM 压到 -26 LUFS
    n_intro = int(round((INTERLUDE_END - SEG_START) * SR))
    intro_lufs = measure_lufs(bgm[:n_intro])
    intro_gain = 10 ** ((TARGET_LUFS - intro_lufs) / 20.0)
    mix = bgm.copy()
    mix[:n_intro] *= intro_gain
    ramp = int(0.030 * SR)              # 30ms 斜坡，落点上不打火
    mix[n_intro - ramp:n_intro] *= np.linspace(intro_gain, 1.0, ramp)[:, None]
    after = measure_lufs(mix[:n_intro])
    print(f"[INFO] 间奏 BGM {intro_lufs:6.2f} LUFS -> 增益 {20 * np.log10(intro_gain):+6.2f}dB"
          f" -> 实测 {after:6.2f} LUFS")

    # 钢琴单音（54.45 落点）
    piano = piano_with_reverb()
    c = 0
    end = min(total, len(piano))
    mix[c:end] += piano[:end]
    print(f"[INFO] 钢琴 A3 单音 + 2.8s 混响，峰值 "
          f"{20 * np.log10(max(float(np.max(np.abs(piano))), 1e-9)):.1f}dBFS，"
          f"长度 {len(piano) / SR:.2f}s")

    b0 = next(t for t in downbeats if t >= INTERLUDE_END)
    beats = [t for t in downbeats if b0 - 1e-6 <= t < SEG_END - 0.01]
    assert len(beats) == 16, f"drop2 应有 16 个重拍，实际 {len(beats)}"

    # (相对拍号, 类型, 素材, 相对BGM电平dB, 声像)
    events: list[tuple[int, str, str, float, float]] = [
        (0, "land", "bassdrum_fff.wav", -3, 0.0),
        (0, "structure", "pizz_cello_C3.wav", -10, 0.18),
        (1, "structure", "pizz_cello_D4.wav", -11, -0.15),
        (1, "tick", "clock_tick.ogg", -14, 0.30),
        (2, "tick", "clock_tick.ogg", -9, -0.35),
        (3, "value", "marimba_G4.wav", -8, 0.25),
        (4, "structure", "pizz_cello_C3.wav", -11, 0.0),
        (5, "cost", "bassdrum_muted.wav", -11, -0.20),
        (6, "cost", "bassdrum_muted.wav", -10, 0.20),
        (7, "cost", "bassdrum_muted.wav", -8, 0.0),
        (8, "structure", "pizz_cello_D4.wav", -10, 0.15),
        (9, "value", "marimba_G4.wav", -10, -0.25),
        (10, "structure", "pizz_cello_C3.wav", -11, 0.0),
        (11, "cost", "bassdrum_muted.wav", -9, 0.10),
        (12, "land", "bassdrum_hit.wav", -5, 0.0),
        (13, "structure", "pizz_cello_C3.wav", -13, -0.10),
        (14, "structure", "pizz_cello_D4.wav", -12, 0.10),
        (15, "cost", "bassdrum_muted.wav", -9, 0.0),
        (15, "tick", "clock_tick.ogg", -14, 0.30),
    ]

    print(f"{'本地时间':>8} {'类型':<10} {'素材':<20} {'BGM局部峰值':>11} {'音效峰值':>9}")
    for bi, kind, name, rel_db, pan in events:
        t_abs = beats[bi]
        local_t = t_abs - SEG_START
        sfx_data = apply_fades(load_sfx(name))
        c = int(round(local_t * SR))
        lo = max(0, c - int(0.15 * SR))
        hi = min(total, c + int(0.30 * SR))
        bgm_peak = float(np.max(np.abs(bgm[lo:hi]))) if hi > lo else 0.0
        target = max(bgm_peak * (10 ** (rel_db / 20.0)), 1e-6)
        if kind == "tick":
            target = max(target, 10 ** (-26 / 20.0))
        l_gain = target * min(1.0, 1.0 - max(0.0, pan))
        r_gain = target * min(1.0, 1.0 + min(0.0, pan))
        seg = sfx_data.copy()
        seg[:, 0] *= l_gain
        seg[:, 1] *= r_gain
        end = min(total, c + len(seg))
        if end > c:
            mix[c:end] += seg[:end - c]
        print(f"{local_t:8.3f} {kind:<10} {name:<20} "
              f"{20 * np.log10(max(bgm_peak, 1e-9)):9.1f}dB "
              f"{20 * np.log10(max(target, 1e-9)):8.1f}dB")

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
