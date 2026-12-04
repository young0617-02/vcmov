#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 第二段渲染器：build 段 10.66–17.04s（6.38s / 191 帧）
------------------------------------------------------------
承接开头段的钩子：同一起点，五年后为什么分叉。

版式（相对开头段的差别）：
  * 单行递进（不再用「主词 + 副句」两行），x=252 左对齐，整行在文字区 240–840 垂直居中。
  * 上带三张与下带三张使用同一列网格 480 / 960 / 1440（开头段上带 400/960/1520 的对齐改动
    在此段落体现；开头段本身按用户要求不重渲）。
  * 动效仍在既定四类内：遮罩揭示 + 位移动入（文字/插画）、数字滚动（「5 年」的 5）、线条生长（金色底线）。
  * 朱红「代价」侧不放大：下带三张只在最后一拍（问句）出现一次，尺寸与开头段相同。

节奏（拍点全部来自 work/bgm-beats.json，脚本内不写帧号）：
  downbeat[4] 10.660  段首：上带三张「延迟」揭示 + 第一句「同一个起点」
  downbeat[5] 12.786  第一句加强：「，5 年」揭示，数字 0→5 滚动（一拍），金色底线生长
  downbeat[6] 14.912  第二句「后，为什么分叉？」揭示 + 下带三张「即时」揭示
  （17.038 是 drop1 入口，属于下一段，本段末帧之前不安排任何画面变化）

输出：build/frames_seg2/%04d.png、build/timeline-seg2.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_pilot_v2 as v2  # noqa: E402  复用插画贴图实现
from render_pilot import (  # noqa: E402
    BG, D_LINE, D_REVEAL, FPS, GOLD, GUIDE, RAIL_CY, RAIL_X, RED, SUPERSAMPLE,
    SW, SH, TEXT, W, H, draw_hline, ease_out_cubic, load_font, make_text_layer,
    paste_reveal,
)
from render_tail_common import dim, polyline_partial  # noqa: E402

SS = SUPERSAMPLE

ROOT = v2.ROOT
BEATS_PATH = v2.BEATS_PATH
FRAMES_DIR = os.path.join(ROOT, "build", "frames_seg2")
FRAMES_DIR_PURE = os.path.join(ROOT, "build", "frames_seg2_pure")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview_seg2")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-seg2.json")
TIMELINE_PATH_PURE = os.path.join(ROOT, "build", "timeline-seg2-pure.json")

SEG_START = 10.66
SEG_END = 17.04
TOTAL_FRAMES = int(round((SEG_END - SEG_START) * FPS))   # 191 帧 = 6.3667s

# 版面（1x 坐标）
TEXT_SIZE = 88
TEXT_X = 252
TEXT_CY = 540                 # 文字区 240–840 的垂直中心
GAP_EM = 0.22                 # 数字与「年」之间的字距（em）
COLS = [480, 960, 1440]       # 上下带共用列网格（对齐已同步）
HAIRLINE_DY = 22              # 金色底线相对基线
D_ROLL_BEATS = 1.0            # 数字滚动时长 = 1 拍

# 文案（单行递进：三拍逐级加强，不出现第二行）
CLAUSE_1 = "同一个起点"        # 10.660
CLAUSE_2 = "，5年"            # 12.786（5 为滚动数字，金色）
CLAUSE_3 = "后，为什么分叉？"    # 14.912
DIGITS = "012345"             # 滚动序列 0→5

ILL_TOP = ["delay_rings", "delay_wheat", "delay_compound"]
ILL_BOTTOM = ["instant_takeout", "instant_phone", "instant_bottle"]


def make_odometer(font, color, digits: str):
    """把数字 0..5 纵向排成一条带，供遮罩窗口滚动取用（数字滚动动效）。"""
    asc, desc = font.getmetrics()
    cell_h = asc + desc
    adv = max(float(font.getlength(d)) for d in digits)
    pad = 4 * SUPERSAMPLE
    cell_w = int(math.ceil(adv)) + pad * 2
    n = len(digits)
    strip = Image.new("RGBA", (cell_w, cell_h * n), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    for i, ch in enumerate(digits):
        x = (cell_w - float(font.getlength(ch))) / 2.0
        d.text((x, i * cell_h + asc), ch, font=font, fill=color + (255,), anchor="ls")
    return strip, cell_w, cell_h, asc, n


def paste_odometer(canvas: Image.Image, strip: Image.Image, x_1x: float, baseline_1x: float,
                   progress: float, cell_w: int, cell_h: int, asc: int, n: int) -> None:
    """窗口固定在文字基线上，数字带向上滑动 —— 读数从 0 滚到 5。

    这里用线性进度（不做缓动）：缓动会把读数前段拉得太快，只剩最后两帧停在 5，
    线性步进才像"一格格数上去"。
    """
    p = max(0.0, min(1.0, progress))
    if p <= 0:
        return
    k = int(round(p * (n - 1) * cell_h))
    k = max(0, min((n - 1) * cell_h, k))
    crop = strip.crop((0, k, cell_w, k + cell_h))
    canvas.paste(crop, (int(round(x_1x * SS)), int(round(baseline_1x * SS - asc))), crop)


def build_layout(beat_data: dict) -> dict:
    """预渲染文字图层并测量版面（渲染与渲染前校验共用同一份几何）。"""
    downbeats = [float(t) for t in beat_data["downbeats"]]
    t_enter, t_five, t_ask = downbeats[4], downbeats[5], downbeats[6]
    beat_sec = float(beat_data["rhythm"]["beatSec"])

    f_main = load_font(TEXT_SIZE, 900)
    layer_1, base_1 = make_text_layer(CLAUSE_1, f_main, TEXT)
    layer_comma, base_comma = make_text_layer("，", f_main, TEXT)
    layer_nian, base_nian = make_text_layer("年", f_main, TEXT)
    # v2：第三句拆成「后，为什么 / 分叉 / ？」，其中「分叉」转朱红并补一道分叉线
    P3_A, P3_B, P3_C = "后，为什么", "分叉", "？"
    layer_3a, base_3a = make_text_layer(P3_A, f_main, TEXT)
    layer_3b, base_3b = make_text_layer(P3_B, f_main, RED)
    layer_3c, base_3c = make_text_layer(P3_C, f_main, TEXT)
    strip, cell_w, cell_h, asc, n = make_odometer(f_main, GOLD, DIGITS)

    # 基线由墨迹框反推：让第一句的墨迹在文字区正中（y=540）
    # 图层是 2x 超采样，墨迹偏移必须先折算回 1x 版面再参与几何计算
    alpha = layer_1.getchannel("A")
    bb = alpha.getbbox()
    ink_top_rel = (bb[1] - base_1) / SS
    ink_bot_rel = (bb[3] - base_1) / SS
    baseline = int(round(TEXT_CY - (ink_top_rel + ink_bot_rel) / 2.0))

    w1 = f_main.getlength(CLAUSE_1) / SS
    w_comma = f_main.getlength("，") / SS
    w_digit = max(float(f_main.getlength(d)) for d in DIGITS) / SS
    gap = GAP_EM * TEXT_SIZE
    w_nian = f_main.getlength("年") / SS
    w3a = f_main.getlength(P3_A) / SS
    w3b = f_main.getlength(P3_B) / SS
    w3c = f_main.getlength(P3_C) / SS

    x_p2 = TEXT_X + w1
    x_digit = x_p2 + w_comma
    x_nian = x_digit + w_digit + gap
    x_p3 = x_nian + w_nian
    x_p3b = x_p3 + w3a
    x_p3c = x_p3b + w3b
    line_right = x_p3c + w3c

    return {
        "layer1": layer_1, "base1": base_1,
        "layer_comma": layer_comma, "base_comma": base_comma,
        "layer_nian": layer_nian, "base_nian": base_nian,
        "layer3a": layer_3a, "base3a": base_3a,
        "layer3b": layer_3b, "base3b": base_3b,
        "layer3c": layer_3c, "base3c": base_3c,
        "strip": strip, "cell_w": cell_w, "cell_h": cell_h, "asc": asc, "n": n,
        "baseline": baseline,
        "ink": {"top": baseline + ink_top_rel, "bottom": baseline + ink_bot_rel},
        "x": {"p1": TEXT_X, "comma": x_p2, "digit": x_digit, "nian": x_nian, "p3": x_p3,
              "p3b": x_p3b, "p3c": x_p3c, "fork_cx": x_p3b + w3b / 2.0},
        "width": {"p1": w1, "comma": w_comma, "digit": w_digit, "gap": gap,
                  "nian": w_nian, "p3": w3a + w3b + w3c, "p3b": w3b, "line": line_right - TEXT_X},
        "lineRight": line_right,
        "hairlineY": baseline + HAIRLINE_DY,
        "t": {"enter": t_enter, "five": t_five, "ask": t_ask},
        "rollDur": beat_sec * D_ROLL_BEATS,
    }


def draw_fork(canvas: Image.Image, lay: dict, p: float) -> None:
    """「分叉」下方补一道分叉线：一根主干向下，再分成金（向上）/ 朱红（向下）两支。"""
    if p <= 0:
        return
    cx = lay["x"]["fork_cx"] + 6.0            # 图层左内边距 6px
    y0 = lay["ink"]["bottom"] + 30.0
    d = ImageDraw.Draw(canvas)
    polyline_partial(d, [(cx, y0), (cx, y0 + 44.0)], min(1.0, p / 0.45), GOLD, 2.5)
    pb = max(0.0, (p - 0.35) / 0.65)
    polyline_partial(d, [(cx, y0 + 44.0), (cx - 108.0, y0 + 116.0)], pb, dim(GOLD, 0.9), 2.5)
    polyline_partial(d, [(cx, y0 + 44.0), (cx + 108.0, y0 + 124.0)], pb, dim(RED, 0.95), 2.5)
    if pb > 0.9:
        d.ellipse([(cx - 4) * SS, (y0 + 40.0) * SS, (cx + 4) * SS, (y0 + 48.0) * SS],
                  fill=dim(GOLD, 0.9))


def main() -> int:
    ap = argparse.ArgumentParser(description="第二段（build）渲染")
    ap.add_argument("--preview", action="store_true", help="只渲染样张到 build/preview_seg2")
    ap.add_argument("--pure", action="store_true",
                    help="纯排版版：去掉上下插画带，文字区占满整屏（字号/位置/动效不变）")
    args = ap.parse_args()
    pure = args.pure

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)

    lay = build_layout(beat_data)
    t_enter, t_five, t_ask = lay["t"]["enter"], lay["t"]["five"], lay["t"]["ask"]

    tiles_top = [] if pure else [v2.load_tile(n) for n in ILL_TOP]
    tiles_bottom = [] if pure else [v2.load_tile(n) for n in ILL_BOTTOM]

    out_dir = PREVIEW_DIR if args.preview else (FRAMES_DIR_PURE if pure else FRAMES_DIR)
    timeline_path = TIMELINE_PATH_PURE if pure else TIMELINE_PATH
    os.makedirs(out_dir, exist_ok=True)

    def local(sec: float) -> float:
        return sec - SEG_START

    layout_doc = {
        "textX": TEXT_X,
        "textBaseline": lay["baseline"],
        "textSize": TEXT_SIZE,
        "textInk": [round(lay["ink"]["top"], 1), round(lay["ink"]["bottom"], 1)],
        "textArea": [0, 1080] if pure else [240, 840],
        "hairlineY": lay["hairlineY"],
        "lineRight": round(lay["lineRight"], 1),
        "bands": "removed" if pure else "present",
    }
    if not pure:
        layout_doc.update({
            "bandTop": [0, 240],
            "bandBottom": [840, 1080],
            "illSize": v2.ILL_PX,
            "columns": COLS,
            "upperCenterY": v2.BAND_TOP_CY,
            "lowerCenterY": v2.BAND_BOT_CY,
        })

    timeline = {
        "fps": FPS,
        "segment": "build",
        "startSec": SEG_START,
        "endSec": SEG_END,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "layout": layout_doc,
        "text": {
            "full": CLAUSE_1 + CLAUSE_2 + CLAUSE_3,
            "clauses": [
                {"text": CLAUSE_1, "sec": t_enter, "x": TEXT_X},
                {"text": CLAUSE_2, "sec": t_five, "x": round(lay["x"]["comma"], 1),
                 "note": "「5」为金色滚动数字，0→5，时长 1 拍"},
                {"text": CLAUSE_3, "sec": t_ask, "x": round(lay["x"]["p3"], 1)},
            ],
            "digitRoll": {"from": 0, "to": 5, "durationSec": round(lay["rollDur"], 4)},
        },
        "anchors": {
            "enter": {"beatRef": "downbeat[4]", "sec": t_enter, "localSec": round(local(t_enter), 4),
                      "frame": int(round(local(t_enter) * FPS))},
            "five": {"beatRef": "downbeat[5]", "sec": t_five, "localSec": round(local(t_five), 4),
                     "frame": int(round(local(t_five) * FPS))},
            "ask": {"beatRef": "downbeat[6]", "sec": t_ask, "localSec": round(local(t_ask), 4),
                    "frame": int(round(local(t_ask) * FPS))},
        },
        "effects": ["遮罩揭示 + 位移动入", "数字滚动", "线条生长"],
        "illustrations": [] if pure else [
            {"file": f"assets/ill/{name}.png", "band": "top", "centerX": COLS[i],
             "beatRef": "downbeat[4]", "sec": t_enter}
            for i, name in enumerate(ILL_TOP)
        ] + [
            {"file": f"assets/ill/{name}.png", "band": "bottom", "centerX": COLS[i],
             "beatRef": "downbeat[6]", "sec": t_ask}
            for i, name in enumerate(ILL_BOTTOM)
        ],
        "notes": ([
            "纯排版版：上下插画带全部移除，文字区 240–840 扩展为整屏 0–1080",
            "字号 88、文字 x=252、基线、重拍锚点、动效种类与时长均未改动",
            "插画停用后本段只剩文字 + 静态轨标 + 金色底线",
        ] if pure else [
            "上带列位 480/960/1440，与下带同一列网格（开头段对齐改动的同步）",
            "朱红「代价」侧只在下带出现一次，尺寸 216 不变，未放大",
            "段首为硬切：与开头段末帧的衔接待整片统一处理",
        ]),
    }

    frame_list: list[int] = list(range(TOTAL_FRAMES))
    if args.preview:
        frame_list = [1, 20, 63, 70, 120, 128, 150, 190]

    for frame_idx in frame_list:
        t_local = frame_idx / FPS
        t_abs = SEG_START + t_local
        canvas = Image.new("RGB", (SW, SH), BG)

        # 静态轨标（与开头段同一视觉标记：竖向轨 + 中心金点，第 0 帧即存在，不产生变化段）
        d = ImageDraw.Draw(canvas)
        d.line([((RAIL_X - 72) * SS, RAIL_CY * SS), (RAIL_X * SS, RAIL_CY * SS)],
               fill=GUIDE, width=1 * SS)
        d.line([(RAIL_X * SS, (RAIL_CY - 250) * SS), (RAIL_X * SS, (RAIL_CY + 250) * SS)],
               fill=GUIDE, width=1 * SS)
        node = 3 * SS
        d.rectangle([(RAIL_X * SS - node, RAIL_CY * SS - node),
                     (RAIL_X * SS + node, RAIL_CY * SS + node)], fill=GOLD)

        # 上带：段首揭示三张「延迟」（纯排版版不绘制）
        p_top = (t_abs - t_enter) / v2.D_ILL
        if p_top > 0 and tiles_top:
            for i, tile in enumerate(tiles_top):
                v2.paste_ill(canvas, tile, COLS[i], v2.BAND_TOP_CY, p_top, +1)

        # 下带：问句那一拍揭示三张「即时」（纯排版版不绘制）
        p_bot = (t_abs - t_ask) / v2.D_ILL
        if p_bot > 0 and tiles_bottom:
            for i, tile in enumerate(tiles_bottom):
                v2.paste_ill(canvas, tile, COLS[i], v2.BAND_BOT_CY, p_bot, -1)

        # 第一句
        p1 = (t_abs - t_enter) / D_REVEAL
        if p1 > 0:
            paste_reveal(canvas, lay["layer1"], lay["base1"], TEXT_X, lay["baseline"], p1, slide_px=14)

        # 第二拍：逗号 + 滚动数字 + 「年」+ 金色底线
        p2 = (t_abs - t_five) / D_REVEAL
        if p2 > 0:
            paste_reveal(canvas, lay["layer_comma"], lay["base_comma"], lay["x"]["comma"],
                         lay["baseline"], p2, slide_px=14)
            paste_reveal(canvas, lay["layer_nian"], lay["base_nian"], lay["x"]["nian"],
                         lay["baseline"], p2, slide_px=14)
            draw_hline(canvas, TEXT_X, lay["x"]["nian"] + lay["width"]["nian"],
                       lay["hairlineY"], (t_abs - t_five) / D_LINE, GOLD, 1)
        p_roll = (t_abs - t_five) / lay["rollDur"]
        paste_odometer(canvas, lay["strip"], lay["x"]["digit"], lay["baseline"], p_roll,
                       lay["cell_w"], lay["cell_h"], lay["asc"], lay["n"])

        # 第三拍：问句（「分叉」朱红 + 一道分叉线）
        p3 = (t_abs - t_ask) / D_REVEAL
        if p3 > 0:
            paste_reveal(canvas, lay["layer3a"], lay["base3a"], lay["x"]["p3"],
                         lay["baseline"], p3, slide_px=14)
            paste_reveal(canvas, lay["layer3b"], lay["base3b"], lay["x"]["p3b"],
                         lay["baseline"], p3, slide_px=14)
            paste_reveal(canvas, lay["layer3c"], lay["base3c"], lay["x"]["p3c"],
                         lay["baseline"], p3, slide_px=14)
            draw_fork(canvas, lay, (t_abs - t_ask) / 0.5)

        out = canvas.resize((W, H), Image.LANCZOS)
        out.save(os.path.join(out_dir, f"{frame_idx:04d}.png"), compress_level=3)

        if frame_idx % 40 == 0 or args.preview:
            print(f"[RENDER] {frame_idx:>4}/{TOTAL_FRAMES}  t={t_local:6.3f}s (abs {t_abs:6.3f}s) -> {out_dir}")

    if not args.preview:
        with open(timeline_path, "w", encoding="utf-8") as f:
            json.dump(timeline, f, ensure_ascii=False, indent=2)
        print(f"[DONE] 共 {TOTAL_FRAMES} 帧 -> {out_dir}")
        print(f"[DONE] 锚点解析 -> {timeline_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
