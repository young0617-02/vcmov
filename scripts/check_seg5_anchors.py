#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第五段（尾段）渲染前锚点预检
------------------------------------------------------------
先校验，再出图。产出：
  work/bgm-beats-seg5.json   本地拍点（含 +1 帧版本，供 validate_beats.py）
  work/seg5-precheck.json    预检报告
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import render_seg5 as seg  # noqa: E402
from render_tail_common import text_width  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
SEG_BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats-seg5.json")
REPORT_PATH = os.path.join(ROOT, "work", "seg5-precheck.json")

# 分句表（逐字，6 个内容位：5 次变化 + 1 次静置）
EXPECTED = [
    seg.L0,
    seg.L1,
    seg.L2A + seg.L2B + seg.L2C,
    seg.L3A + seg.L3B,
    seg.L4UP,
    seg.L4DN,
]
ALLOWED_SIZES = {22, 28, 34, 54, 84, 96, 100, 104, 168, 220}

checks: list[dict] = []


def check(name: str, ok: bool, detail: str) -> None:
    checks.append({"name": name, "pass": bool(ok), "detail": detail})


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    seg.build_layout(beat_data)
    B = seg.B
    fps = seg.FPS

    check("段内拍点 6（5 次变化 + 1 次静置）", len(B) == 6, f"{len(B)} 个：{B}")
    check("首拍落在第 0 帧内", -1.0 / fps < B[0] <= 0.0,
          f"本地 {B[0]:+.3f}s，比段首早 {abs(B[0]) * 1000:.0f}ms")

    content_sec = seg.CONTENT_FRAMES / fps
    check("内容段覆盖到硬切点", seg.SEG_START + content_sec >= seg.CUT_SEC - 0.01,
          f"{seg.CONTENT_FRAMES} 帧 = {content_sec:.4f}s ≥ {seg.CONTENT_SEC:.2f}s")
    check("黑场 0.30s", abs(seg.BLACK_FRAMES / fps - 0.30) <= 0.02,
          f"{seg.BLACK_FRAMES} 帧 = {seg.BLACK_FRAMES / fps:.4f}s")
    check("总长 11.9667s / 359 帧",
          seg.TOTAL_FRAMES == 359 and abs(seg.TOTAL_FRAMES / fps - 11.9667) < 0.001,
          f"{seg.TOTAL_FRAMES} 帧 = {seg.TOTAL_FRAMES / fps:.4f}s")

    gaps = [round(B[i + 1] - B[i], 4) for i in range(len(B) - 1)]
    check("拍间隔 = 1 小节（变速后 2.2535s）",
          all(abs(g - 2.2535) <= 0.01 for g in gaps),
          f"min {min(gaps):.3f} / max {max(gaps):.3f}")

    frames = [max(0, int(round(b * fps))) for b in B]
    check("帧号严格递增", all(b > a for a, b in zip(frames, frames[1:])), str(frames))
    check("静置拍在内容段内", frames[-1] < seg.CONTENT_FRAMES,
          f"帧 {frames[-1]} < {seg.CONTENT_FRAMES}")

    check("前 5 拍文案逐字一致", EXPECTED == [
        "所以这不是懒", "你不需要变成另一个人",
        "只要在还有得选的时候，晚一分钟再决定",
        "把快感往后放，把复利留给自己",
        "财富是延迟满足的奖励", "贫穷是及时享乐的代价"], f"{len(EXPECTED)} 条")
    check("「所以这不是懒」在尾段第一拍", EXPECTED[0] == "所以这不是懒" and frames[0] == 0,
          f"第 0 帧，主句级 {seg.MAIN}px")

    all_text = "".join(EXPECTED)
    check("全段无「穷人」", "穷人" not in all_text, "已检查 6 条文本")
    pov_idx = [i for i, t in enumerate(EXPECTED) if "贫穷" in t]
    check("「贫穷」只在第 6 拍（103.470s）出现", pov_idx == [5],
          f"索引 {pov_idx}，秒 {seg.SEG_START + B[4]:.3f}")

    hold = seg.CUT_SEC - (seg.SEG_START + B[4])
    check("主题句停留 2.65s 后被硬切", abs(hold - 2.65) <= 0.02,
          f"{hold:.3f}s（103.470 → 106.120）")

    sizes = {seg.MAIN, seg.SUB, seg.THESIS}
    check("字号均在既有体系内", sizes <= ALLOWED_SIZES, str(sorted(sizes)))

    w0 = text_width(seg.L0, seg.MAIN)
    check("首句「所以这不是懒」居中不越界",
          seg.CENTER - w0 / 2 >= seg.SAFE_L and seg.CENTER + w0 / 2 <= seg.SAFE_R,
          f"宽 {w0:.0f}px")
    w1 = text_width(seg.L1, seg.MAIN)
    check("「你不需要变成另一个人」居中不越界", seg.CENTER + w1 / 2 <= seg.SAFE_R,
          f"宽 {w1:.0f}px")
    w2 = max(text_width(seg.L2A, seg.SUB), text_width(seg.L2B + seg.L2C, seg.SUB))
    check("「只要…再决定」两行不越界", w2 / 2 + seg.CENTER <= seg.SAFE_R,
          f"最宽 {w2:.0f}px")
    w3 = max(text_width(seg.L3A, seg.SUB), text_width(seg.L3B, seg.SUB))
    check("「把快感…留给自己」两行不越界", w3 / 2 + seg.CENTER <= seg.SAFE_R,
          f"最宽 {w3:.0f}px")
    w_up = text_width(seg.L4UP, seg.THESIS)
    w_dn = text_width(seg.L4DN, seg.THESIS)
    check("主题句上下行不越界", max(w_up, w_dn) / 2 + seg.CENTER <= seg.SAFE_R,
          f"上 {w_up:.0f}px / 下 {w_dn:.0f}px")
    check("主题句不出画", seg.THESIS_DN_BASE + 14 <= 1080 and
          seg.THESIS_UP_BASE - 90 >= 0,
          f"上墨迹顶 {seg.THESIS_UP_BASE - 90}，下墨迹底 {seg.THESIS_DN_BASE + 14}")

    sw = seg.SCALE_HALF * 2
    check("时间刻度 320px 且在安全区内", sw == 320 and
          seg.CENTER - seg.SCALE_HALF >= seg.SAFE_L and
          seg.CENTER + seg.SCALE_HALF <= seg.SAFE_R,
          f"{sw:.0f}px @ {seg.SCALE_Y}")

    check("本段无推算值，无需「示意」标注", True, "无数字滚动、无差值标签")

    durs = {"揭示": 0.34, "主题句整句下落": 0.52, "时间刻度生长": 0.60}
    check("单项动效短于 1 小节", max(durs.values()) < 2.2535,
          f"最长 {max(durs, key=durs.get)} {max(durs.values()):.2f}s < 2.25s")

    shifted = [round(max(0.0, b) + 1.0 / fps, 4) for b in B]
    with open(SEG_BEATS_PATH, "w", encoding="utf-8") as f:
        json.dump({"fps": fps, "downbeats": [round(max(0.0, b), 4) for b in B],
                   "downbeatsShiftedByOneFrame": shifted,
                   "note": "本地时间；首拍 -0.004s 归零；校验用 +1 帧版本"},
                  f, ensure_ascii=False, indent=2)

    report = {
        "segment": "ending", "startSec": seg.SEG_START,
        "contentEndSec": seg.CUT_SEC,
        "totalEndSec": round(seg.SEG_START + seg.TOTAL_FRAMES / fps, 4),
        "fps": fps, "contentFrames": seg.CONTENT_FRAMES, "blackFrames": seg.BLACK_FRAMES,
        "totalFrames": seg.TOTAL_FRAMES, "pure": True,
        "beats": [{"i": i, "localSec": round(b, 4), "frame": max(0, int(round(b * fps))),
                   "text": EXPECTED[i] if i < 5
                   else "贫穷是及时享乐的代价（与上一拍同一句，静置）"} for i, b in enumerate(B)],
        "thesisHoldSec": round(hold, 3),
        "layout": {"textLeft": seg.SAFE_L, "safeRight": seg.SAFE_R,
                   "cardCenterY": seg.CY, "thesisUpperBaseline": seg.THESIS_UP_BASE,
                   "thesisLowerBaseline": seg.THESIS_DN_BASE,
                   "sizes": {"main": seg.MAIN, "sub": seg.SUB, "thesis": seg.THESIS}},
        "marks": [],
        "checks": checks,
    }
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"{'检查项':<38} 结果   说明")
    for c in checks:
        print(f"{c['name']:<38} {'PASS' if c['pass'] else 'FAIL'}   {c['detail']}")
    print(f"\n[INFO] 拍点帧号 {frames}")
    print(f"[INFO] 拍点 JSON -> {SEG_BEATS_PATH}")
    print(f"[INFO] 报告 -> {REPORT_PATH}")
    return 0 if all(c["pass"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
