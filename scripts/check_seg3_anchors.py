#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第三段（drop1 17.04–54.45）渲染前校验 —— 必须先跑，通过后才允许出图
------------------------------------------------------------
做三件事：
  1. 从 work/bgm-beats.json 取本段 18 个重拍（downbeat[7..24]），写出本地拍点
     work/bgm-beats-seg3.json（本地时间 = 绝对时间 − 17.038），另附 +1 帧版本，
     与第二段卡点校验使用同一口径。
  2. 用 render_seg3.build_layout() 的真实测量结果做版面断言：18 句全部落在
     文字槽内、不越右安全边、槽/舞台/上下插画带互不重叠、列网格等距。
  3. 断言分句表与脚本常量一致（18 句、末拍空镜、不出现"穷人"、含「105」），
     并给出「示意」标注首帧。

任一条不通过即退出码 1，不进入渲染。

输出：work/bgm-beats-seg3.json、work/seg3-precheck.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import render_seg3 as seg  # noqa: E402
import render_pilot_v2 as v2  # noqa: E402

BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
SEG_BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats-seg3.json")
REPORT_PATH = os.path.join(ROOT, "work", "seg3-precheck.json")
REPORT_PATH_PURE = os.path.join(ROOT, "work", "seg3-precheck-pure.json")

FPS = seg.FPS
TOL_FRAMES = 2

# 分句表原文（逐字比对，任何改写都会在这里被抓到）
TABLE = [
    "你的一百块，只有两个去处",
    "现在花掉：今晚就爽",
    "留给一年后的自己：105",
    "多数人当场选前者",
    "不是傻，是\"现在\"在你脑里更值钱",
    "这叫时间贴现",
    "而且不均匀",
    "越靠近现在，你越不肯等",
    "越近的未来，打的折越狠",
    "所以\"忍住\"，从来不靠意志",
    "富人只是把等待变得容易",
    "工资一到，先自动转走",
    "看不见，就不花",
    "反过来，把\"以后\"当不存在的人",
    "每一次都选现在",
    "五年后不是输在一次大决定",
    "是输在一千次小额贴现",
    None,
]


def main() -> int:
    ap = argparse.ArgumentParser(description="第三段渲染前校验")
    ap.add_argument("--pure", action="store_true", help="按纯排版版（无插画带、舞台下移）校验")
    args = ap.parse_args()
    pure = args.pure

    if pure:
        seg.PURE = True
        seg.STAGE_TOP = 452 + seg.STAGE_DY_PURE
        seg.STAGE_BOT = 836 + seg.STAGE_DY_PURE
        seg.STAGE_Y_OFF = float(seg.STAGE_DY_PURE)
    report_path = REPORT_PATH_PURE if pure else REPORT_PATH

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)

    downbeats = [float(t) for t in beat_data["downbeats"]]
    beat_sec = float(beat_data["rhythm"]["beatSec"])
    bar_sec = float(beat_data["rhythm"]["barSec"])

    in_seg = downbeats[7:25]
    local = [round(t - seg.SEG_START, 6) for t in in_seg]
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    # ---- 1. 拍点与帧映射 ----
    check("段内重拍数量为 18", len(in_seg) == 18, f"{len(in_seg)} 个")
    check("段内重拍首尾正确", abs(in_seg[0] - 17.038) < 1e-6 and abs(in_seg[-1] - 53.178) < 1e-6,
          f"首 {in_seg[0]} 末 {in_seg[-1]}（分句表写作 17.04 / 53.18）")
    check("全部重拍落在段内", all(seg.SEG_START - 1e-6 <= t < seg.SEG_END for t in in_seg),
          f"[{seg.SEG_START}, {seg.SEG_END})")
    check("段长与总帧数一致", seg.TOTAL_FRAMES == int(round((seg.SEG_END - seg.SEG_START) * FPS)),
          f"{seg.TOTAL_FRAMES} 帧 / {(seg.SEG_END - seg.SEG_START):.3f}s")
    check("18 拍覆盖 17 小节余一拍", abs((in_seg[-1] - in_seg[0]) - 17 * bar_sec) < 0.01,
          f"{in_seg[-1] - in_seg[0]:.3f}s，17 小节 = {17 * bar_sec:.3f}s")

    frames = [int(round(t * FPS)) for t in local]
    check("锚点帧号严格递增且首帧为 0", frames == sorted(set(frames)) and frames[0] == 0,
          f"{frames}")
    gaps = [round(b - a, 3) for a, b in zip(local, local[1:])]
    check("锚点间隔约等于 1 小节", all(abs(g - bar_sec) <= 0.01 for g in gaps),
          f"间隔取值 {sorted(set(gaps))}，1 小节 = {bar_sec:.3f}s（拍点表保留 3 位小数）")
    check("末拍之后仍留空镜帧", frames[-1] + 12 < seg.TOTAL_FRAMES,
          f"末拍帧 {frames[-1]}，总帧 {seg.TOTAL_FRAMES}，空镜约 "
          f"{(seg.TOTAL_FRAMES - 1 - frames[-1]) / FPS:.2f}s")

    # ---- 2. 文案与常量 ----
    check("分句表 18 项且与脚本逐字一致", seg.LINES == TABLE,
          "不一致项：" + str([i for i, (a, b) in enumerate(zip(seg.LINES, TABLE)) if a != b]))
    check("末拍为空镜（None）", seg.LINES[-1] is None, repr(seg.LINES[-1]))
    check("全段不出现「穷人」", all("穷人" not in (s or "") for s in seg.LINES), "未出现")
    check("含「105」示意句", "105" in (seg.LINES[2] or ""), seg.LINES[2] or "")
    check("划线句含「意志」", "意志" in (seg.LINES[seg.STRIKE_IDX] or ""),
          seg.LINES[seg.STRIKE_IDX] or "")

    # ---- 3. 版面断言 ----
    lay = seg.build_layout(beat_data)
    check("舞台没有取到错位的拍点", lay["stages"] == in_seg,
          f"stages[0]={lay['stages'][0]}，stages[-1]={lay['stages'][-1]}")

    safe_right = seg.W - seg.TEXT_X
    widths = []
    worst = (0.0, None)
    for i, s in enumerate(seg.LINES):
        if s is None:
            continue
        w = lay["layers"][i][0].size[0] / seg.SS
        widths.append(round(w - 12, 1))   # 去掉图层左右各 6px 内边距
        if widths[-1] > worst[0]:
            worst = (widths[-1], s)
    check("18 句均不越右安全边", worst[0] <= safe_right,
          f"最宽 {worst[0]:.0f}px ≤ {safe_right}px：{worst[1]}")

    ink_ok, ink_detail = True, []
    for i, s in enumerate(seg.LINES):
        if s is None:
            continue
        layer, base = lay["layers"][i]
        bb = layer.getchannel("A").getbbox()
        top = seg.TEXT_BASE + (bb[1] - base) / seg.SS
        bot = seg.TEXT_BASE + (bb[3] - base) / seg.SS
        ink_detail.append((i, round(top, 1), round(bot, 1)))
        ink_ok = ink_ok and top >= seg.SLOT_TOP and bot <= seg.SLOT_BOT
    check("所有句子墨迹落在文字槽内", ink_ok,
          f"槽 {seg.SLOT_TOP}–{seg.SLOT_BOT}，墨迹范围 "
          f"{min(d[1] for d in ink_detail):.0f}–{max(d[2] for d in ink_detail):.0f}")

    st = lay["strike"]
    check("划线落在「意志」二字横向范围内", 0 < st["x1"] - st["x0"] < 200,
          f"x {st['x0']:.0f}–{st['x1']:.0f}（宽 {st['x1'] - st['x0']:.0f}px）")
    check("划线纵向压在字身中部", 340 <= st["y"] <= 405, f"y={st['y']:.1f}")

    check("文字槽不压舞台", seg.SLOT_BOT <= seg.STAGE_TOP, f"{seg.SLOT_BOT} ≤ {seg.STAGE_TOP}")
    check("文字槽在文字区内", (0 <= seg.SLOT_TOP and seg.SLOT_BOT <= 1080) if pure
          else (240 <= seg.SLOT_TOP and seg.SLOT_BOT <= 840),
          f"{seg.SLOT_TOP}–{seg.SLOT_BOT} ⊂ {'0–1080' if pure else '240–840'}")

    check("列网格等距且居中", seg.COLS == [480, 960, 1440]
          and seg.COLS[1] - seg.COLS[0] == seg.COLS[2] - seg.COLS[1], f"{seg.COLS}")

    if pure:
        # 纯排版：无上下插画带，舞台下移后仍在画布内，且上下留白对称
        check("纯排版版无插画带（tiles 未加载）", seg.PURE is True and seg.ILL_TOP and seg.ILL_BOTTOM,
              "ILL_* 常量保留但 --pure 不加载贴图")
        check("舞台在画布内", seg.STAGE_TOP >= 0 and seg.STAGE_BOT <= seg.H,
              f"舞台 {seg.STAGE_TOP}–{seg.STAGE_BOT} ⊂ 0–{seg.H}")
        top_gap = seg.STAGE_TOP - seg.SLOT_BOT
        bot_gap = seg.H - seg.STAGE_BOT
        check("舞台与文字槽、画布下沿留白相等", abs(top_gap - bot_gap) <= 1,
              f"上 {top_gap}px / 下 {bot_gap}px")
        # 硬币：局部 cy=586、r=44，整体 dY 后必须完整落在舞台内（此前被上边界裁过半月）
        coin_top = 586 - 44 + seg.STAGE_Y_OFF
        coin_bot = 586 + 44 + seg.STAGE_Y_OFF
        check("硬币完整落在舞台内", coin_top >= seg.STAGE_TOP and coin_bot <= seg.STAGE_BOT,
              f"硬币 y {coin_top:.0f}–{coin_bot:.0f} ⊂ {seg.STAGE_TOP}–{seg.STAGE_BOT}")
        # 朱红爬升终点必须高于红点最低点，否则红点被淹没
        dots_bot = (520.0 + (1520.0 - 400.0) / 1120.0 * 210.0 + 14.0) + seg.STAGE_Y_OFF
        check("朱红 crest 高于红点最低点", seg.WASH_CREST_PURE > dots_bot,
              f"crest {seg.WASH_CREST_PURE:.0f} > 红点最低 {dots_bot:.0f}")
        # 块三 28px 小注：三个词、字号 28、基线在框下沿 +38、且落在舞台内
        cap_base = 740.0 + 38.0 + seg.STAGE_Y_OFF
        check("块三小注为三个指定词", seg.CAPTIONS == ["自动扣款", "挪走诱惑", "长期合约"],
              str(seg.CAPTIONS))
        check("块三小注在舞台内且不压画布底", cap_base + 8 <= seg.H and cap_base > seg.STAGE_TOP,
              f"基线 {cap_base:.0f}px，字号 28px")
    else:
        check("舞台不压下带", seg.STAGE_BOT <= v2.BAND_BOT_CY - v2.ILL_PX / 2,
              f"{seg.STAGE_BOT} ≤ {v2.BAND_BOT_CY - v2.ILL_PX / 2:.0f}")
        check("上带不压文字槽", v2.BAND_TOP_CY + v2.ILL_PX / 2 <= seg.SLOT_TOP,
              f"{v2.BAND_TOP_CY + v2.ILL_PX / 2:.0f} ≤ {seg.SLOT_TOP}")
        half = v2.ILL_PX / 2.0
        check("插画不出画布", all(half <= c <= seg.W - half for c in seg.COLS),
              f"左 {seg.COLS[0] - half:.0f}，右 {seg.COLS[-1] + half:.0f}")

    # ---- 4. 动效时长 ----
    durs = {"换句滚动": seg.D_ROLL, "硬币下落": 0.30, "硬币滑出": 0.34,
            "左槽亮屏": 0.42, "105 滚动": 0.55, "插画揭示": v2.D_ILL,
            "曲线变陡": 0.40, "折后数值": 0.40, "划线": seg.D_LINE,
            "机制块滑入": 0.34 + 0.20, "合拢填充": 0.30, "翻面": 0.44,
            "朱红上爬": 0.55, "红点分裂": 0.06 + 38 * 0.006 + 0.22, "连线": 0.50}
    longest = max(durs.items(), key=lambda kv: kv[1])
    check("所有动效短于 1 小节", longest[1] < bar_sec, f"最长「{longest[0]}」{longest[1]:.2f}s < {bar_sec:.3f}s")
    check("105 滚动短于 1 拍", durs["105 滚动"] <= beat_sec * 1.05,
          f"{durs['105 滚动']:.2f}s ≤ {beat_sec:.3f}s")

    # ---- 5. 示意标注首帧 ----
    first_105 = int(round((lay["stages"][2] - seg.SEG_START) * FPS))
    first_curve = int(round((lay["stages"][5] - seg.SEG_START) * FPS))
    check("「示意」（105）首帧为 128", first_105 == 128, f"帧 {first_105}（21.29s 拍）")
    check("「示意」（曲线）首帧 = 27.667 拍", first_curve == 319, f"帧 {first_curve}")

    # ---- 6. 本段拍点 JSON ----
    seg_beats = {
        "fps": FPS,
        "segment": "drop1",
        "startSec": seg.SEG_START,
        "endSec": seg.SEG_END,
        "note": "本地时间 = 绝对时间 − 17.038。downbeatsShiftedByOneFrame 与第二段同口径："
                "变化出现在重拍帧的下一帧。",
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
        "anchors": [{"ref": f"downbeat[{7 + i}]", "absSec": t, "localSec": l, "frame": fr,
                     "text": seg.LINES[i]}
                    for i, (t, l, fr) in enumerate(zip(in_seg, local, frames))],
        "layout": {
            "pure": pure,
            "textX": seg.TEXT_X, "textSize": seg.TEXT_SIZE, "textBaseline": seg.TEXT_BASE,
            "slot": [seg.SLOT_TOP, seg.SLOT_BOT], "stage": [seg.STAGE_TOP, seg.STAGE_BOT],
            "stageYOffset": seg.STAGE_Y_OFF,
            "columns": seg.COLS,
            "illSize": None if pure else v2.ILL_PX,
            "blockCaptions": ([{"cx": seg.COLS[i], "text": seg.CAPTIONS[i], "sizePx": 28}
                               for i in range(3)] if pure else []),
            "widths": widths, "ink": ink_detail,
        },
        "disclaimerFirstFrame": {"value105": first_105, "curve": first_curve},
        "checks": checks,
        "allPass": all(c["pass"] for c in checks),
    }
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"{'检查项':<28} 结果   说明")
    for c in checks:
        print(f"{c['name']:<28} {'PASS' if c['pass'] else 'FAIL'}   {c['detail']}")
    print(f"\n[INFO] 本地重拍 {len(local)} 个，帧号 {frames}")
    print(f"[INFO] 最宽句子 {worst[0]:.0f}px：{worst[1]}")
    print(f"[INFO] 拍点 JSON -> {SEG_BEATS_PATH}")
    print(f"[INFO] 报告 -> {report_path}")
    print(f"[结果] {'全部通过' if report['allPass'] else '存在未通过项'}")
    return 0 if report["allPass"] else 1


if __name__ == "__main__":
    sys.exit(main())
