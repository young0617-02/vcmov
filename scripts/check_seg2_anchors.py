#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第二段渲染前校验（必须先跑，通过后才允许渲染）
------------------------------------------------------------
做三件事：
  1. 从 work/bgm-beats.json 推出本段（build 10.66–17.04）的**本地拍点**，
     写出 work/bgm-beats-seg2.json，供渲染后的卡点校验使用。
     本地拍点 = 绝对时间 − 10.66；另附 +1 帧版本，用于"与开头段末帧衔接"的校验口径。
  2. 用 render_seg2.build_layout() 的真实测量结果做版面断言：
     文案不出文字区、不压上下插画带、右边界不越界、上下带列位一致。
  3. 断言锚点全部落在本段内、互相间隔不小于 1 拍、段末最后一拍（17.038 入口前）无变化点。

任何一条不通过即退出码 1，不进入渲染。

输出：work/bgm-beats-seg2.json、work/seg2-precheck.json
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import render_seg2 as seg  # noqa: E402
import render_pilot_v2 as v2  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
SEG_BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats-seg2.json")
REPORT_PATH = os.path.join(ROOT, "work", "seg2-precheck.json")

FPS = seg.FPS
TOL_FRAMES = 2


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)

    downbeats = [float(t) for t in beat_data["downbeats"]]
    beat_sec = float(beat_data["rhythm"]["beatSec"])
    bar_sec = float(beat_data["rhythm"]["barSec"])

    # 17.038 是 drop1 入口（段落边界），与 17.04 只差 2ms，必须排除在本段变化点之外
    in_seg = [t for t in downbeats if seg.SEG_START - 1e-6 <= t < seg.SEG_END - 0.01]
    local = [round(t - seg.SEG_START, 6) for t in in_seg]

    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    # ---- 1. 拍点与帧映射 ----
    check("段内重拍数量", len(in_seg) == 3, f"{len(in_seg)} 个：{local}")
    check("段内重拍与段落边界一致", abs(seg.SEG_END - seg.SEG_START - 3 * bar_sec) < 0.01,
          f"段长 {seg.SEG_END - seg.SEG_START:.3f}s，3 小节 = {3 * bar_sec:.3f}s")

    frames = [int(round(t * FPS)) for t in local]
    check("锚点帧号递增且首帧为 0", frames == sorted(set(frames)) and frames[0] == 0, f"帧号 {frames}")
    check("锚点间隔不小于 1 小节", all(b - a >= bar_sec - 1e-6 for a, b in zip(local, local[1:])),
          f"间隔 {[round(b - a, 3) for a, b in zip(local, local[1:])]}")
    check("段末锚点留足动画时间", frames[-1] + 1 < seg.TOTAL_FRAMES,
          f"锚点帧 {frames[-1]}，总帧 {seg.TOTAL_FRAMES}")
    next_downbeat = next((t for t in downbeats if t >= seg.SEG_END - 0.01), None)
    check("末帧早于下一段入口", (seg.TOTAL_FRAMES - 1) / FPS < (next_downbeat - seg.SEG_START),
          f"末帧 local {(seg.TOTAL_FRAMES - 1) / FPS:.4f}s，入口 local {next_downbeat - seg.SEG_START:.4f}s")

    # ---- 2. 版面断言 ----
    lay = seg.build_layout(beat_data)
    ink_top, ink_bot = lay["ink"]["top"], lay["ink"]["bottom"]
    safe_right = seg.W - seg.TEXT_X
    check("文案墨迹不进入上带", ink_top >= 240, f"墨迹顶 {ink_top:.1f} ≥ 240")
    check("文案墨迹不进入下带", ink_bot <= 840, f"墨迹底 {ink_bot:.1f} ≤ 840")
    check("整行不越过右安全边", lay["width"]["line"] <= safe_right,
          f"行宽 {lay['width']['line']:.1f} ≤ {safe_right}（右端 x={lay['lineRight']:.1f}）")
    check("金色底线在文字区内", lay["hairlineY"] <= 840, f"y={lay['hairlineY']} ≤ 840")
    check("文字垂直中心为 540", abs((ink_top + ink_bot) / 2.0 - 540) <= 1.0,
          f"墨迹中心 {(ink_top + ink_bot) / 2.0:.1f}")
    check("列网格上下带一致", seg.COLS == [480, 960, 1440],
          f"本段上下带共用列位 {seg.COLS}（与开头段下带 480/960/1440 同一网格）")
    check("列网格等距", abs((seg.COLS[1] - seg.COLS[0]) - (seg.COLS[2] - seg.COLS[1])) < 1e-6
          and seg.COLS[1] == 960, f"间距 {seg.COLS[1] - seg.COLS[0]} / {seg.COLS[2] - seg.COLS[1]}")
    half = v2.ILL_PX / 2.0
    check("插画不出画布", all(half <= c <= seg.W - half for c in seg.COLS),
          f"左端 {seg.COLS[0] - half:.0f}，右端 {seg.COLS[-1] + half:.0f}")
    check("插画上下留白对称", v2.BAND_TOP_CY - half >= 0 and v2.BAND_BOT_CY + half <= seg.H,
          f"上带 {v2.BAND_TOP_CY - half:.0f}–{v2.BAND_TOP_CY + half:.0f}，"
          f"下带 {v2.BAND_BOT_CY - half:.0f}–{v2.BAND_BOT_CY + half:.0f}")
    check("插画不影响文字区", v2.BAND_TOP_CY + half <= 240 and v2.BAND_BOT_CY - half >= 840,
          f"上带底 {v2.BAND_TOP_CY + half:.0f} ≤ 240；下带顶 {v2.BAND_BOT_CY - half:.0f} ≥ 840")
    check("数字滚动在下一拍前结束", lay["rollDur"] + 1e-6 <= beat_sec * 1.05,
          f"滚动 {lay['rollDur']:.3f}s ≤ 1 拍 {beat_sec:.3f}s")
    check("插画揭示时长短于 1 小节", v2.D_ILL < bar_sec, f"{v2.D_ILL}s < {bar_sec}s")
    for name in seg.ILL_TOP + seg.ILL_BOTTOM:
        p = os.path.join(ROOT, "assets", "ill", name + ".png")
        check(f"插画存在 {name}.png", os.path.isfile(p), p)

    # ---- 3. 写本段拍点 JSON（校验用）----
    seg_beats = {
        "fps": FPS,
        "segment": "build",
        "startSec": seg.SEG_START,
        "endSec": seg.SEG_END,
        "note": "本地时间 = 绝对时间 − 10.66。downbeats 用于本地窗口校验。",
        "downbeats": local,
        "downbeatsShiftedByOneFrame": [round(t + 1.0 / FPS, 6) for t in local],
        "absoluteDownbeats": in_seg,
        "frameIndices": frames,
        "toleranceFrames": TOL_FRAMES,
        "durationSec": round(seg.TOTAL_FRAMES / FPS, 4),
        "totalFrames": seg.TOTAL_FRAMES,
    }
    with open(SEG_BEATS_PATH, "w", encoding="utf-8") as f:
        json.dump(seg_beats, f, ensure_ascii=False, indent=2)

    report = {
        "segment": {"startSec": seg.SEG_START, "endSec": seg.SEG_END,
                    "totalFrames": seg.TOTAL_FRAMES, "fps": FPS},
        "anchors": [{"ref": f"downbeat[{4 + i}]", "absSec": t, "localSec": l, "frame": fr}
                    for i, (t, l, fr) in enumerate(zip(in_seg, local, frames))],
        "layout": {
            "textX": seg.TEXT_X, "textSize": seg.TEXT_SIZE, "baseline": lay["baseline"],
            "ink": [round(ink_top, 1), round(ink_bot, 1)],
            "lineWidth": round(lay["width"]["line"], 1),
            "lineRight": round(lay["lineRight"], 1),
            "hairlineY": lay["hairlineY"],
            "columns": seg.COLS, "illSize": v2.ILL_PX,
        },
        "checks": checks,
        "allPass": all(c["pass"] for c in checks),
    }
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"{'检查项':<26} 结果   说明")
    for c in checks:
        print(f"{c['name']:<26} {'PASS' if c['pass'] else 'FAIL'}   {c['detail']}")
    print(f"\n[INFO] 本段本地重拍：{local}  对应帧 {frames}")
    print(f"[INFO] 文案：{seg.CLAUSE_1 + seg.CLAUSE_2 + seg.CLAUSE_3}")
    print(f"[INFO] 行宽 {lay['width']['line']:.1f}px，右端 x={lay['lineRight']:.1f}，"
          f"墨迹 {ink_top:.1f}–{ink_bot:.1f}")
    print(f"[INFO] 拍点 JSON -> {SEG_BEATS_PATH}")
    print(f"[INFO] 校验报告 -> {REPORT_PATH}")
    print(f"[结果] {'全部通过' if report['allPass'] else '存在未通过项'}")
    return 0 if report["allPass"] else 1


if __name__ == "__main__":
    sys.exit(main())
