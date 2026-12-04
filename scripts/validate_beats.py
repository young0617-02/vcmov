#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
卡点校验脚本（渲染后运行）
------------------------------------------------------------
目的：不信任渲染器的日志，直接从**真实渲染出来的帧序列**检测画面变化落点，
      再与 bgm-beats.json 中的重拍（downbeats）比对，输出最大偏差帧数。

判定口径（自适应，兼顾大字块与小幅揭示）：
  1. 逐帧下采样为灰度缩略图，计算相邻帧平均绝对差 d[i]（0-255 灰度标度）。
     帧序列是 PNG 无损图，画面完全相同时 d[i] 严格为 0。
  2. 以极低底噪 floor 切出“变化段”（d > floor 的连续区间，间隔 <= 2 帧合并）。
  3. 每段的**起始帧**定义为段内首个满足 d >= max(0.25 * 段内峰值, floor) 的帧，
     即变化真正“破土”的那一帧，避免长尾动画把起点推后。
  4. 对每个期望重拍帧 round(t*fps)，在 ±TOL 内寻找最近的变化起始帧；
     偏差 <= TOL 记为命中。TOL 默认 2 帧（30fps 下 66.7ms，与需求一致）。

用法：
  python validate_beats.py \
      --frames build/frames \
      --fps 30 \
      --beats work/bgm-beats.json \
      --start 0 --end 10.66 \
      --report work/beat-check.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import numpy as np
from PIL import Image

THUMB_W, THUMB_H = 320, 180
# 变化段的最低底噪门槛（平均灰度差，0-255 标度）
DEFAULT_FLOOR = 0.05
# 段内起始点判定比例：达到段峰值的 25% 即视为变化开始
ONSET_RATIO = 0.25


def load_frames(frames_dir: str) -> list[str]:
    """按文件名自然序返回 PNG 帧路径（文件名使用零填充帧号）。"""
    names = [n for n in os.listdir(frames_dir) if n.lower().endswith(".png")]
    names.sort()
    if not names:
        raise SystemExit(f"[FATAL] 帧目录为空：{frames_dir}")
    return [os.path.join(frames_dir, n) for n in names]


def thumbnail_gray(path: str) -> np.ndarray:
    """读取一帧并转为固定尺寸灰度缩略图（float32）。"""
    with Image.open(path) as im:
        arr = np.asarray(im.convert("L").resize((THUMB_W, THUMB_H), Image.BILINEAR), dtype=np.float32)
    return arr


def compute_diffs(paths: list[str]) -> np.ndarray:
    """返回长度 len(paths)-1 的帧间平均绝对差。"""
    diffs = np.zeros(len(paths) - 1, dtype=np.float32)
    prev = thumbnail_gray(paths[0])
    for i, p in enumerate(paths[1:]):
        cur = thumbnail_gray(p)
        diffs[i] = float(np.mean(np.abs(cur - prev)))
        prev = cur
    return diffs


def detect_change_onsets(diffs: np.ndarray, floor: float) -> list[dict[str, Any]]:
    """
    切出变化段并定位每段的起始帧（帧号以 0 为起点；diffs[i] 对应第 i+1 帧）。
    """
    above = diffs > floor
    segments: list[tuple[int, int]] = []
    i = 0
    n = len(diffs)
    while i < n:
        if above[i]:
            j = i
            while j + 1 < n and above[j + 1]:
                j += 1
            segments.append((i, j))
            i = j + 1
        else:
            i += 1

    # 合并间隔 <= 2 帧的相邻段（遮罩/位移造成的 diff 抖动）
    merged: list[tuple[int, int]] = []
    for seg in segments:
        if merged and seg[0] - merged[-1][1] <= 2:
            merged[-1] = (merged[-1][0], seg[1])
        else:
            merged.append(seg)

    onsets: list[dict[str, Any]] = []
    for s, e in merged:
        # diffs 下标 s..e 对应帧 s+1..e+1
        lo, hi = s + 1, e + 1
        peak = float(np.max(diffs[s:e + 1]))
        threshold = max(ONSET_RATIO * peak, floor)
        onset_frame = lo
        for k in range(s, e + 1):
            if diffs[k] >= threshold:
                onset_frame = k + 1
                break
        peak_frame = s + 1 + int(np.argmax(diffs[s:e + 1]))
        onsets.append({
            "onsetFrame": onset_frame,
            "peakFrame": peak_frame,
            "endFrame": hi,
            "frames": hi - lo + 1,
            "peakDiff": round(peak, 3),
        })
    return onsets


def main() -> int:
    ap = argparse.ArgumentParser(description="渲染帧序列 vs 重拍数据 卡点校验")
    ap.add_argument("--frames", required=True)
    ap.add_argument("--fps", type=float, required=True)
    ap.add_argument("--beats", required=True)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=10.66)
    ap.add_argument("--tolerance", type=int, default=2)
    ap.add_argument("--floor", type=float, default=DEFAULT_FLOOR)
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    with open(args.beats, "r", encoding="utf-8") as f:
        beats_data = json.load(f)

    # 校验窗口为左闭右开 [start, end)：段落终点（如 10.660s）之后的画面不属于本段，
    # 不能作为期望落点，否则会把“段末无变化”误判为漏拍。
    expected_secs = [float(t) for t in beats_data["downbeats"]
                     if args.start - 1e-6 <= float(t) < args.end - 1e-6]

    paths = load_frames(args.frames)
    total_frames = len(paths)
    print(f"[INFO] 帧数 {total_frames}，时长 {total_frames / args.fps:.4f}s，帧率 {args.fps:g}")
    print(f"[INFO] 窗口内重拍（{len(expected_secs)} 个）：{expected_secs}")

    diffs = compute_diffs(paths)
    onsets = detect_change_onsets(diffs, args.floor)
    print(f"[INFO] 检出画面变化段 {len(onsets)} 个：")
    for c in onsets:
        print(f"       起始帧 {c['onsetFrame']:>4} ({c['onsetFrame'] / args.fps:7.3f}s)  "
              f"峰值帧 {c['peakFrame']:>4}  持续 {c['frames']:>2} 帧  峰值差 {c['peakDiff']}")

    results = []
    used: set[int] = set()
    for t in expected_secs:
        expected_frame = int(round(t * args.fps))
        if not onsets:
            results.append({
                "downbeatSec": round(t, 3), "expectedFrame": expected_frame,
                "matchedOnsetFrame": None, "deviationFrames": None,
                "deviationMs": None, "pass": False, "reason": "无任何画面变化",
            })
            continue
        best = min(onsets, key=lambda c: abs(c["onsetFrame"] - expected_frame))
        delta = abs(best["onsetFrame"] - expected_frame)
        used.add(best["onsetFrame"])
        results.append({
            "downbeatSec": round(t, 3),
            "expectedFrame": expected_frame,
            "expectedSec": round(expected_frame / args.fps, 4),
            "matchedOnsetFrame": best["onsetFrame"],
            "matchedOnsetSec": round(best["onsetFrame"] / args.fps, 4),
            "deviationFrames": delta,
            "deviationMs": round(delta / args.fps * 1000, 1),
            "pass": delta <= args.tolerance,
        })

    devs = [r["deviationFrames"] for r in results if r["deviationFrames"] is not None]
    max_dev = max(devs) if devs else None
    all_pass = bool(results) and all(r["pass"] for r in results)
    extra = [c for c in onsets if c["onsetFrame"] not in used]

    report = {
        "meta": {
            "framesDir": args.frames, "fps": args.fps,
            "frameCount": total_frames, "durationSec": round(total_frames / args.fps, 4),
            "window": {"startSec": args.start, "endSec": args.end},
            "toleranceFrames": args.tolerance,
            "toleranceMs": round(args.tolerance / args.fps * 1000, 1),
            "floor": args.floor, "onsetRatio": ONSET_RATIO,
        },
        "downbeats": results,
        "maxDeviationFrames": max_dev,
        "maxDeviationMs": round(max_dev / args.fps * 1000, 1) if max_dev is not None else None,
        "allPass": all_pass,
        "extraChanges": extra,
        "changeSegments": onsets,
    }

    print("\n[结果]")
    for r in results:
        flag = "PASS" if r["pass"] else "FAIL"
        if r["matchedOnsetFrame"] is None:
            print(f"  {r['downbeatSec']:>7.3f}s  期望帧 {r['expectedFrame']:>4}  -> 未命中  [{flag}]")
        else:
            print(f"  {r['downbeatSec']:>7.3f}s  期望帧 {r['expectedFrame']:>4}  "
                  f"实际 {r['matchedOnsetFrame']:>4}  偏差 {r['deviationFrames']} 帧 / "
                  f"{r['deviationMs']}ms  [{flag}]")
    print(f"  最大偏差：{max_dev} 帧 ({report['maxDeviationMs']}ms)，容差 {args.tolerance} 帧")
    if extra:
        print(f"  [注意] {len(extra)} 个变化段未对应重拍：{[c['onsetFrame'] for c in extra]}")
    print(f"  总体：{'通过' if all_pass else '未通过'}")

    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"[INFO] 报告已写入 {args.report}")

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
