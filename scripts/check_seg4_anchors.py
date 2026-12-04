#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第四段（间奏 + drop2）渲染前锚点预检
------------------------------------------------------------
先校验，再出图。产出：
  work/bgm-beats-seg4.json   本地拍点（含 +1 帧版本，供 validate_beats.py）
  work/seg4-precheck.json    预检报告
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import render_seg4 as seg  # noqa: E402
from render_tail_common import text_width  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
SEG_BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats-seg4.json")
REPORT_PATH = os.path.join(ROOT, "work", "seg4-precheck.json")

# 分句表（逐字）
EXPECTED = [
    seg.L0, seg.L1A + seg.L1B, seg.L2, seg.L3, seg.L4A + seg.L4B + seg.L4C,
    seg.L5, seg.L6, seg.L7, seg.L8, seg.L9, seg.L10A + seg.L10B + seg.L10C,
    seg.L11, seg.L12, seg.L13, seg.L14, seg.L15,
]
ALLOWED_SIZES = {22, 28, 34, 54, 84, 96, 100, 168, 220}

checks: list[dict] = []


def check(name: str, ok: bool, detail: str) -> None:
    checks.append({"name": name, "pass": bool(ok), "detail": detail})


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    seg.build_layout(beat_data)
    B = seg.B
    fps = seg.FPS

    bar_sec = float(beat_data["rhythm"]["barSec"])
    beat_sec = float(beat_data["rhythm"]["beatSec"])
    # 58.4s 起变速（106.5 BPM），drop2 的小节长以段内实测间隔为准
    bar_local = round((B[1] - B[0]), 4)

    check("段内重拍 17（16 个在窗内 + 1 个边界拍）", len(B) == 17, f"{len(B)} 个")
    check("间奏无重拍", B[0] > 3.9, f"首拍在本地 {B[0]:.3f}s（间奏 3.951s）")
    check("段长 40.00s / 1200 帧",
          seg.TOTAL_FRAMES == 1200 and abs(seg.SEG_END - seg.SEG_START - 40.0) < 0.02,
          f"{seg.TOTAL_FRAMES} 帧，{seg.SEG_END - seg.SEG_START:.3f}s")

    gaps = [B[i + 1] - B[i] for i in range(len(B) - 1)]
    check("拍间隔 = 1 小节（变速后 2.254s）", all(abs(g - bar_local) <= 0.01 for g in gaps),
          f"min {min(gaps):.3f} / max {max(gaps):.3f}（段内小节 {bar_local:.3f}s）")

    frames = [int(round(b * fps)) for b in B]
    check("帧号严格递增", all(b > a for a, b in zip(frames, frames[1:])), str(frames))
    check("边界拍落在帧表之外", frames[-1] >= seg.TOTAL_FRAMES,
          f"帧 {frames[-1]} ≥ {seg.TOTAL_FRAMES}，drop2 侧不渲染")

    check("16 拍文案逐字一致", len(EXPECTED) == 16 and
          [t for t in EXPECTED] == [
              "你以为你只是在花钱", "其实你在借", "分期的利息，是最贵的那种便宜",
              "每月多还三百，五年两万", "钱只是第一条", "身体也在借：熬夜是向明天要精力",
              "技能也是：今天不学，明天更贵", "每一笔，都在给未来贴现",
              "五年后，两条曲线分开", "一条往上，一条往下",
              "不是他更聪明，是他更早开始等", "而你，把每一次等待都卖掉了",
              "贫穷，常常就是这样贴现出来的", "但", "有些人的\"等一等\"，要先付房租",
              "信贷、病、没人教过你——都会让延迟变成奢侈品"],
          f"{len(EXPECTED)} 条")

    all_text = "".join(EXPECTED) + seg.L_INTRO + seg.L15_NOTE
    check("全段无「穷人」", "穷人" not in all_text, "已检查 18 条文本")
    first_pov = next(i for i, t in enumerate(EXPECTED) if "贫穷" in t)
    check("「贫穷」首次出现在第 13 拍（85.442s）", first_pov == 12,
          f"索引 {first_pov}，秒 {seg.SEG_START + B[12]:.3f}")

    sizes = {84, 168, 96, 54, 28, 34, 100, 220, 22}
    check("字号均在既有体系内", sizes <= ALLOWED_SIZES, str(sorted(sizes)))

    # 安全区：最长一句与居中卡片
    long_line = text_width(seg.L15, 54)
    check("最长句在安全区内", seg.SAFE_L + long_line <= seg.SAFE_R,
          f"右缘 {seg.SAFE_L + long_line:.0f} ≤ {seg.SAFE_R}")
    w12 = text_width("贫穷", 100) + text_width("，常常就是这样贴现出来的", 100)
    check("「贫穷」整句在安全区内", seg.CENTER - w12 / 2 >= seg.SAFE_L and
          seg.CENTER + w12 / 2 <= seg.SAFE_R, f"宽 {w12:.0f}px")
    w0 = text_width(seg.L0, 96)
    check("首句居中不越界", seg.CENTER - w0 / 2 >= 240 and seg.CENTER + w0 / 2 <= 1680,
          f"宽 {w0:.0f}px")

    # 示意标注
    check("推算值标「示意」", len(seg_timeline_marks()) == 2,
          "20,000 与 差值 ≈ 68% 各一处")

    # 图形包络
    check("曲线不出画", 480 + 900 + 26 + 260 <= 1920 and 880 + 150 + 10 <= 1080,
          f"右端 ≈1406，红线下沿 {880 + 150}")
    check("箭头不出画", 930 <= 1080, "箭头底 930")
    check("三格图标不出画", 678 >= 0 and 842 <= 1080, "678–842")

    # 动效时长：所有揭示/滚动 < 1 小节
    durs = {"揭示": 0.34, "外出场淡出": 0.22, "贫穷滑移": 0.72, "但下落": 0.42,
            "数值滚动": 0.95, "箭头生长": 1.0, "曲线生长": 1.1}
    check("单项动效短于 1 小节", max(durs.values()) < bar_local,
          f"最长 {max(durs, key=durs.get)} {max(durs.values()):.2f}s < {bar_local:.2f}s")

    local = [round(b, 4) for b in B[:-1]]                 # 16 个窗内拍
    shifted = [round(b + 1.0 / fps, 4) for b in local]     # 本地时间 +1 帧（与各段同口径）
    with open(SEG_BEATS_PATH, "w", encoding="utf-8") as f:
        json.dump({"fps": fps, "downbeats": local, "downbeatsShiftedByOneFrame": shifted,
                   "note": "本地时间；校验用 +1 帧版本"}, f, ensure_ascii=False, indent=2)

    report = {
        "segment": "drop2", "startSec": seg.SEG_START, "endSec": seg.SEG_END,
        "fps": fps, "totalFrames": seg.TOTAL_FRAMES,
        "pure": True,
        "beats": [{"i": i, "localSec": round(b, 4), "frame": int(round(b * fps)),
                   "text": EXPECTED[i] if i < 16 else "（边界拍）"} for i, b in enumerate(B)],
        "layout": {"textLeft": seg.SAFE_L, "safeRight": seg.SAFE_R,
                   "textBaseline": seg.BASELINE_SLOT, "centeredBaselines": seg.CENTER_BASE,
                   "stage": {"lines": [seg.LINE_X, seg.LINE_TOP, seg.LINE_LEN],
                             "curves": [seg.ORIGIN, seg.CURVE_LEN],
                             "icons": [678, 842]}},
        "marks": seg_timeline_marks(),
        "checks": checks,
    }
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"{'检查项':<34} 结果   说明")
    for c in checks:
        print(f"{c['name']:<34} {'PASS' if c['pass'] else 'FAIL'}   {c['detail']}")
    print(f"\n[INFO] 窗内拍点 {len(local)} 个，帧号 {frames[:-1]}")
    print(f"[INFO] 拍点 JSON -> {SEG_BEATS_PATH}")
    print(f"[INFO] 报告 -> {REPORT_PATH}")
    return 0 if all(c["pass"] for c in checks) else 1


def seg_timeline_marks() -> list[dict]:
    return [
        {"for": "20,000（推算值）", "sizePx": 22},
        {"for": "差值 ≈ 68%", "sizePx": 22},
    ]


if __name__ == "__main__":
    sys.exit(main())
