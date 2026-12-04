#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 第四段渲染器：间奏 + drop2（54.45–94.46s / 1200 帧）
------------------------------------------------------------
纯排版：无上下插画带、不加载任何插画贴图；硬币/曲线/箭头/细线/图标为矢量排版元素。

结构（拍点全部来自 work/bgm-beats.json，脚本内不写帧号）：
  间奏 54.45–58.40  黑场单行「及时享乐的账单，也是复利。」（无重拍）
  第一块 58.401–67.414  你以为你只是在花钱 / 其实你在借 / 分期的利息 / 每月多还三百
  第二块 67.414–76.428  钱只是第一条 / 身体也在借 / 技能也是 / 每一笔贴现（四条细线下坠→箭头）
  第三块 76.428–85.442  两条曲线分开 / 剪刀张开 / 更早开始等 / 卖点（金红曲线）
  第四块 85.442–92.203  贫穷（转黑）/ 但 / 房租药学费三格 / 信贷与「这不是选择」

硬约束：
  * 文案逐字取自分句表，不改写
  * 「20,000」与差值标「示意」；全段不出现"穷人"；"贫穷"首次出现在 85.442
  * 所有画面变化起点只落在重拍上（揭示/滚动均从拍点起算）

输出：build/frames_seg4/%04d.png、build/timeline-seg4.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_pilot as rp  # noqa: E402
from render_pilot import BG, FPS, GOLD, GUIDE, H, RED, SW, SH, TEXT, W, ease_out_cubic  # noqa: E402
from render_tail_common import (  # noqa: E402
    dim, draw_arrow_down, font, ink_bbox, mixc, paste_counter, paste_layer,
    polyline_partial, rich_layer, soft_glow, text_width, value_strip,
)

ROOT = rp.ROOT
BEATS_PATH = rp.BEATS_PATH
SS = rp.SUPERSAMPLE

FRAMES_DIR = os.path.join(ROOT, "build", "frames_seg4")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview_seg4")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-seg4.json")

SEG_START = 54.45
SEG_END = 94.46
TOTAL_FRAMES = int(round((SEG_END - SEG_START) * FPS))   # 1200 帧 = 40.00s

MAIN = 84
BIG = 168
HERO = 96
SMALL = 54
NOTE = 28
SAFE_L, SAFE_R = 252, 1668
CENTER = 960
BASELINE_SLOT = 410         # 左对齐正文基线（v2：文字槽内墨迹上下留白 32/31）
CY = 540                    # 居中卡片基线（墨迹垂直居中）

# v2 精修：舞台矢量元素整体放大 1.2 倍（绕 (960, 760) 缩放，不改文字排版）
STAGE_SCALE = 1.2
STAGE_SCALE_CX, STAGE_SCALE_CY = 960.0, 760.0

# 文案（逐字取自分句表）
L_INTRO = "及时享乐的账单，也是复利。"
L0 = "你以为你只是在花钱"
L1A, L1B = "其实你在", "借"
L2 = "分期的利息，是最贵的那种便宜"
L3 = "每月多还三百，五年两万"
L4A, L4B, L4C = "钱只是第", "一", "条"
L5 = "身体也在借：熬夜是向明天要精力"
L6 = "技能也是：今天不学，明天更贵"
L7 = "每一笔，都在给未来贴现"
L8 = "五年后，两条曲线分开"
L9 = "一条往上，一条往下"
L10A, L10B, L10C = "不是他更聪明，是他", "更早", "开始等"
L11 = "而你，把每一次等待都卖掉了"
L12 = "贫穷，常常就是这样贴现出来的"
L13 = "但"
L14 = "有些人的\"等一等\"，要先付房租"
L15 = "信贷、病、没人教过你——都会让延迟变成奢侈品"
L15_NOTE = "这不是选择"

BOUNDARY_NOTE = "94.456 与尾段第一拍重合，drop2 末句「所以这不是懒」无独立帧位，已按尾段窗口执行并由上游确认"

B: list[float] = []          # 本地拍点（含越界边界拍 94.456）
BEAT_IDX0 = 0                # B[0] 在 bgm-beats.json downbeats 里的下标
LAYERS: dict[int, tuple] = {}
CENTER_BASE: dict[int, float] = {}   # 居中卡片：按墨迹反推的基线
COUNTERS: dict[str, dict] = {}

LINE_X = [1180, 1290, 1400, 1510]
LINE_TOP = 520.0
LINE_LEN = 108.0
ORIGIN = (480.0, 880.0)
CURVE_LEN = 900.0


# ---------------------------------------------------------------- 版面构建
def build_layout(beat_data: dict) -> None:
    global B, BEAT_IDX0
    downbeats = [float(t) for t in beat_data["downbeats"]]
    BEAT_IDX0 = next(i for i, t in enumerate(downbeats) if t >= SEG_START)
    B = [t - SEG_START for t in downbeats if SEG_START <= t < SEG_END + 0.01]
    assert len(B) == 17, f"段内拍点应为 17（含边界拍），实际 {len(B)}"

    LAYERS[0] = rich_layer([(L0, HERO, 900, TEXT)])
    LAYERS[1] = rich_layer([(L1A, MAIN, 900, dim(TEXT, 0.30)), (L1B, BIG, 900, RED)])
    LAYERS[2] = rich_layer([(L2, MAIN, 900, TEXT)])
    LAYERS[3] = rich_layer([(L3, MAIN, 900, TEXT)])
    LAYERS[4] = rich_layer([(L4A, MAIN, 900, dim(TEXT, 0.80)), (L4B, MAIN, 900, RED),
                            (L4C, MAIN, 900, dim(TEXT, 0.80))])
    LAYERS[5] = rich_layer([(L5, MAIN, 900, TEXT)])
    LAYERS[6] = rich_layer([(L6, MAIN, 900, TEXT)])
    LAYERS[7] = rich_layer([(L7, MAIN, 900, TEXT)])
    LAYERS[8] = rich_layer([(L8, MAIN, 900, TEXT)])
    LAYERS[9] = rich_layer([(L9, MAIN, 900, TEXT)])
    LAYERS[10] = rich_layer([(L10A, MAIN, 900, TEXT), (L10B, MAIN, 900, GOLD),
                             (L10C, MAIN, 900, TEXT)])
    LAYERS[11] = rich_layer([(L11, MAIN, 900, TEXT)])
    LAYERS[14] = rich_layer([(L14, MAIN, 900, TEXT)])
    LAYERS[15] = rich_layer([(L15, SMALL, 900, TEXT)])

    # 12 / 13 单独成层：贫穷二字要与其余字分开动
    LAYERS["pov"] = rich_layer([("贫穷", 100, 900, RED)])
    LAYERS["oth12"] = rich_layer([("，常常就是这样贴现出来的", 100, 900, dim(TEXT, 0.85))])
    LAYERS["dan"] = rich_layer([("但", 220, 900, TEXT)])

    COUNTERS["twelve"] = value_strip([str(i) for i in range(13)], 34, 900, GOLD)
    COUNTERS["money"] = value_strip(["300", "18,000", "20,000"], 88, 900, GOLD)


# ---------------------------------------------------------------- 文本
def draw_rich(canvas, key, x, baseline, p, anchor="l", alpha=1.0):
    layer, base = LAYERS[key]
    paste_layer(canvas, layer, base, x, baseline, p, alpha, anchor=anchor)


def draw_text(canvas, i: int, age: float) -> None:
    p = min(1.0, age / 0.34)
    if i == -1:
        draw_rich(canvas, "intro", CENTER, CENTER_BASE["intro"], min(1.0, age / 0.5), anchor="c")
        return
    if i <= 3:
        if i == 0:
            g = min(1.0, age / 0.55)
            canvas.paste(GLOW_RGB, (0, 0), GLOW_MASK.point(lambda v: int(round(v * 0.70 * g))))
            draw_rich(canvas, 0, CENTER, CENTER_BASE[0], p, anchor="c")
        elif i == 1:
            draw_rich(canvas, 1, CENTER, CENTER_BASE[1], p, anchor="c")
        elif i == 2:
            draw_rich(canvas, 2, SAFE_L, BASELINE_SLOT, p)
            draw_twelve(canvas, age)
        else:
            draw_rich(canvas, 3, SAFE_L, BASELINE_SLOT, p)
            draw_money(canvas, age)
        return
    if i <= 11:
        draw_rich(canvas, i, SAFE_L, BASELINE_SLOT, p)
        return
    if i == 12:
        draw_b12(canvas, age)
        return
    if i == 13:
        draw_b13(canvas, age)
        return
    if i == 14:
        draw_rich(canvas, 14, SAFE_L, BASELINE_SLOT, p)
        return
    # i >= 15
    draw_rich(canvas, 15, SAFE_L, BASELINE_SLOT, p)
    a = min(1.0, max(0.0, (age - 0.35) / 0.45))
    if a > 0:
        d = ImageDraw.Draw(canvas)
        f = font(NOTE, 400)
        txt = L15_NOTE
        w = float(f.getlength(txt)) / SS
        d.text(((SAFE_L + w) * SS, 464 * SS), txt, font=f,
               fill=dim(TEXT, 0.72 * a), anchor="rs")


def draw_twelve(canvas, age: float) -> None:
    """「×12 期」：数字从 0 滚到 12，0.55s。"""
    d = ImageDraw.Draw(canvas)
    f = font(34, 900)
    vs = COUNTERS["twelve"]
    x = SAFE_L
    d.text((x * SS, 500 * SS), "×", font=f, fill=dim(GOLD, 0.92), anchor="ls")
    x += float(f.getlength("×")) / SS + 6
    paste_counter(canvas, vs, x, 500, min(1.0, age / 0.55), anchor="l", snap=True)
    x += vs["cell_w"] / SS + 6
    d.text((x * SS, 500 * SS), "期", font=f, fill=dim(GOLD, 0.92), anchor="ls")


def money_progress(p: float) -> float:
    """300（0–0.45s）→ 18,000（0.45–0.65s 滚）→ 20,000（0.78–0.95s 滚）。"""
    if p < 0.45:
        return 0.0
    if p < 0.65:
        return 0.5 * ease_out_cubic((p - 0.45) / 0.20)
    if p < 0.78:
        return 0.5
    if p < 0.95:
        return 0.5 + 0.5 * ease_out_cubic((p - 0.78) / 0.17)
    return 1.0


def draw_money(canvas, age: float) -> None:
    """「每月多还三百，五年两万」下的推算值：300 → 18,000 → 20,000，标「示意」。"""
    p = min(1.0, age / 2.0)
    paste_counter(canvas, COUNTERS["money"], 1200, 690, max(1e-4, money_progress(p)),
                  alpha=min(1.0, age / 0.3))
    a = min(1.0, max(0.0, (age - 0.4) / 0.4))
    if a > 0:
        d = ImageDraw.Draw(canvas)
        d.text((1200 * SS, 742 * SS), "示意", font=font(22, 400),
               fill=dim(GOLD, 0.70 * a), anchor="ms")


def draw_b12(canvas, age: float) -> None:
    """「贫穷」朱红居中，其余字退场（0.4s 淡出，贫穷 0.18s 起滑到正中）。"""
    pov, pbase = LAYERS["pov"]
    oth, obase = LAYERS["oth12"]
    w_pov = text_width("贫穷", 100)
    w_oth = text_width("，常常就是这样贴现出来的", 100)
    x0 = CENTER - (w_pov + w_oth) / 2.0
    fade = 1.0 - min(1.0, age / 0.22)
    if fade > 0:
        paste_layer(canvas, oth, obase, x0 + w_pov, 576, 1.0, fade, slide_px=0)
    s = ease_out_cubic(min(1.0, max(0.0, (age - 0.22) / 0.50)))
    xp = x0 + (CENTER - w_pov / 2.0 - x0) * s
    paste_layer(canvas, pov, pbase, xp, 576, min(1.0, age / 0.30), 1.0, slide_px=0)


def draw_b13(canvas, age: float) -> None:
    """「但」单独落下，压住上一句（贫穷被压到 18% 亮度并被推低，让出落点）。"""
    pov, pbase = LAYERS["pov"]
    w_pov = text_width("贫穷", 100)
    dan, dbase = LAYERS["dan"]
    q = min(1.0, age / 0.42)
    drop = -210.0 * (1.0 - q * q)          # 重力加速下落
    pushed = 214.0 * (q * q)               # 上一句被压下去的位移
    paste_layer(canvas, pov, pbase, CENTER - w_pov / 2.0, 576 + pushed, 1.0, 0.18, slide_px=0)
    paste_layer(canvas, dan, dbase, CENTER, 620 + drop, 1.0, 1.0, slide_px=0, anchor="c")


# ---------------------------------------------------------------- 图形
def draw_body_lines(canvas, i: int, age: float) -> None:
    d = ImageDraw.Draw(canvas)
    since5 = age + (B[i] - B[5]) if i >= 5 else 0.0
    since6 = age + (B[i] - B[6]) if i >= 6 else 0.0
    if i in (5, 6):
        fade = 1.0 if i == 5 else 1.0
        for k in range(3):
            off = 84.0 * (min(1.0, since5 / 4.4) ** 2)
            y0 = LINE_TOP + off
            d.line([(LINE_X[k] * SS, y0 * SS), (LINE_X[k] * SS, (y0 + LINE_LEN) * SS)],
                   fill=dim(mixc(GUIDE, TEXT, 0.42), fade), width=max(1, int(1.6 * SS)))
        if i == 6:
            off4 = 170.0 * (min(1.0, since6 / 2.1) ** 2.2)
            y0 = LINE_TOP + off4
            d.line([(LINE_X[3] * SS, y0 * SS), (LINE_X[3] * SS, (y0 + LINE_LEN) * SS)],
                   fill=dim(mixc(GUIDE, RED, 0.35), 1.0), width=max(1, int(1.6 * SS)))
    else:  # 74.175 四线汇成一条往下的箭头
        p = min(1.0, age / 0.55)
        fade = 1.0 - min(1.0, age / 0.45)
        if fade > 0:
            for k in range(4):
                d.line([(LINE_X[k] * SS, LINE_TOP * SS), (LINE_X[k] * SS, (LINE_TOP + LINE_LEN) * SS)],
                       fill=dim(GUIDE, fade), width=max(1, int(1.4 * SS)))
        for k in range(4):
            polyline_partial(d, [(LINE_X[k], LINE_TOP + LINE_LEN), (1345.0, 700.0)],
                             p, dim(mixc(GUIDE, GOLD, 0.55), 0.9), 1.6)
        draw_arrow_down(d, 1345.0, 700.0, 930.0, p, dim(GOLD, 0.95), 2.2, 16.0)


def draw_icons(canvas, i: int, age: float) -> None:
    """三格细线图标：房租 / 药 / 学费；92.203 起在 2.2s 内缓慢变暗。"""
    d = ImageDraw.Draw(canvas)
    cx_list = [480, 960, 1440]
    top, bot, half_w = 678.0, 842.0, 104.0
    for k, cx in enumerate(cx_list):
        if i >= 15:
            # v2：三格依次起步、在 2.1s 内缓慢压暗，避免 2.25s 死帧
            p = min(1.0, max(0.0, (age - k * 0.14) / 2.10))
            k_dim = 1.0 - 0.82 * ease_out_cubic(p)
        else:
            k_dim = 1.0
        col = dim(mixc(GUIDE, TEXT, 0.45), k_dim)
        p = min(1.0, age / 0.36)
        slide = 10.0 * (1.0 - ease_out_cubic(p))
        y0 = top + slide
        y1 = bot + slide
        d.rounded_rectangle([(cx - half_w) * SS, y0 * SS, (cx + half_w) * SS, y1 * SS],
                            radius=6 * SS, outline=col, width=max(1, int(1.6 * SS)))
        mid = (y0 + y1) / 2.0
        if k == 0:      # 房租：屋顶 + 门
            d.line([((cx - 46) * SS, (mid + 6) * SS), (cx * SS, (mid - 40) * SS),
                    ((cx + 46) * SS, (mid + 6) * SS)], fill=col, width=max(1, int(2.0 * SS)))
            d.rectangle([(cx - 26) * SS, (mid + 6) * SS, (cx + 26) * SS, (mid + 44) * SS],
                        outline=col, width=max(1, int(1.8 * SS)))
        elif k == 1:    # 药：十字
            d.rectangle([(cx - 8) * SS, (mid - 34) * SS, (cx + 8) * SS, (mid + 34) * SS],
                        outline=col, width=max(1, int(1.8 * SS)))
            d.rectangle([(cx - 34) * SS, (mid - 8) * SS, (cx + 34) * SS, (mid + 8) * SS],
                        outline=col, width=max(1, int(1.8 * SS)))
        else:           # 学费：书页
            d.rectangle([(cx - 40) * SS, (mid - 30) * SS, (cx + 40) * SS, (mid + 32) * SS],
                        outline=col, width=max(1, int(1.8 * SS)))
            d.line([(cx * SS, (mid - 30) * SS), (cx * SS, (mid + 32) * SS)],
                   fill=col, width=max(1, int(1.6 * SS)))
            for j in range(1, 3):
                yy = mid - 30 + j * 20
                d.line([((cx - 30) * SS, yy * SS), ((cx - 8) * SS, yy * SS)],
                       fill=col, width=max(1, int(1.4 * SS)))


def draw_falling_red(canvas, age: float) -> None:
    """92.203 起红线继续下坠：右端在 2.15s 内缓慢下沉，画面全程有变化。"""
    p = min(1.0, max(0.0, age / 2.15))
    if p <= 0:
        return
    d = ImageDraw.Draw(canvas)
    x0, x1 = 1120.0, 1568.0
    y0, drop = 866.0, 118.0 * ease_out_cubic(p)
    pts = [(x0 + (x1 - x0) * (j / 24.0),
            y0 + drop * ((j / 24.0) ** 1.7) + 10.0 * math.sin(j / 24.0 * math.pi)) for j in range(25)]
    polyline_partial(d, pts, 1.0, dim(RED, 0.92), 2.5)
    ex, ey = pts[-1]
    d.ellipse([(ex - 3.5) * SS, (ey - 3.5) * SS, (ex + 3.5) * SS, (ey + 3.5) * SS],
              fill=dim(RED, 0.95))


def curve_pts(ox: float, y0: float, kind: str, p: float, k: float) -> list[tuple[float, float]]:
    pts = []
    n = 48
    for j in range(n + 1):
        u = (j / n) * max(0.0, min(1.0, p))
        x = ox + CURVE_LEN * u
        if kind == "gold":
            y = y0 - 330.0 * (u ** 1.7)
        else:
            y = y0 + k * (u ** 1.35)
        pts.append((x, y))
    return pts


def draw_curves(canvas, i: int, age: float) -> None:
    d = ImageDraw.Draw(canvas)
    since8 = age + (B[i] - B[8]) if i >= 8 else 0.0
    pg = min(1.0, since8 / 1.1)
    ox = ORIGIN[0]
    if i >= 10:
        ox -= 100.0 * ease_out_cubic(min(1.0, age / 0.6))
    y0 = ORIGIN[1]
    if i == 11:
        red_k = 100.0 + 50.0 * ease_out_cubic(min(1.0, age / 0.5))
    else:
        red_k = 100.0
    polyline_partial(d, curve_pts(ox, y0, "gold", pg, 0), 1.0, dim(GOLD, 0.95), 3.0)
    polyline_partial(d, curve_pts(ox, y0, "red", pg, red_k), 1.0, dim(RED, 0.95), 3.0)
    # 起点同一点
    d.ellipse([(ox - 5) * SS, (y0 - 5) * SS, (ox + 5) * SS, (y0 + 5) * SS],
              fill=dim(GOLD, 0.9))
    if i >= 9:
        a = min(1.0, (age + (B[9] - B[i]) if i > 9 else age) / 0.5) if i == 9 else 1.0
        lx = ox + CURVE_LEN + 26.0
        d.text((lx * SS, 604 * SS), "差值 ≈ 68%", font=font(36, 900),
               fill=dim(GOLD, 0.92 * a), anchor="ls")
        d.text((lx * SS, 642 * SS), "示意", font=font(24, 400),
               fill=dim(GOLD, 0.62 * a), anchor="ls")
    if i == 11:
        # 卖点：红线上的短竖线
        p = min(1.0, age / 0.6)
        for j, u in enumerate((0.34, 0.58, 0.82)):
            if p > 0.25 * j:
                x = ox + CURVE_LEN * u
                y = y0 + red_k * (u ** 1.35)
                a = min(1.0, (p - 0.25 * j) / 0.3)
                d.line([(x * SS, (y - 14) * SS), (x * SS, (y + 14) * SS)],
                       fill=dim(TEXT, 0.75 * a), width=max(1, int(1.6 * SS)))


def draw_stage(canvas, i: int, age: float) -> None:
    if 5 <= i <= 7:
        draw_body_lines(canvas, i, age)
    elif 8 <= i <= 11:
        draw_curves(canvas, i, age)
    elif i in (14, 15):
        draw_icons(canvas, i, age)
        if i >= 15:
            draw_falling_red(canvas, age)


# ---------------------------------------------------------------- 主流程
GLOW_RGB, GLOW_MASK = None, None


def main() -> int:
    global GLOW_RGB, GLOW_MASK
    ap = argparse.ArgumentParser(description="第四段（间奏 + drop2）渲染")
    ap.add_argument("--preview", action="store_true", help="只渲染样张到 build/preview_seg4")
    args = ap.parse_args()

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    build_layout(beat_data)
    LAYERS["intro"] = rich_layer([(L_INTRO, MAIN, 900, TEXT)])
    for k in ("intro", 0, 1):
        layer, base = LAYERS[k]
        top, bot = ink_bbox(layer, base)
        CENTER_BASE[k] = round(CY - (top + bot) / 2.0, 1)
    GLOW_RGB, GLOW_MASK = soft_glow((SW, SH), RED, CENTER * SS, CENTER_BASE[0] * SS,
                                    540 * SS, 160 * SS, 1.0)

    out_dir = PREVIEW_DIR if args.preview else FRAMES_DIR
    os.makedirs(out_dir, exist_ok=True)

    widths = {i: round(text_width(t, s), 1) for i, (t, s) in {
        0: (L0, HERO), 1: (L1A + L1B, MAIN), 2: (L2, MAIN), 3: (L3, MAIN),
        4: (L4A + L4B + L4C, MAIN), 5: (L5, MAIN), 6: (L6, MAIN), 7: (L7, MAIN),
        8: (L8, MAIN), 9: (L9, MAIN), 10: (L10A + L10B + L10C, MAIN),
        11: (L11, MAIN), 14: (L14, MAIN), 15: (L15, SMALL),
    }.items()}

    timeline = {
        "fps": FPS,
        "segment": "drop2",
        "startSec": SEG_START,
        "endSec": SEG_END,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "pure": True,
        "layout": {
            "bands": "removed",
            "textSizeMain": MAIN, "textSizeEmphasis": BIG, "textSizeSmall": SMALL,
            "textLeft": SAFE_L, "safeRight": SAFE_R, "textBaseline": BASELINE_SLOT,
            "cardCenterY": CY,
            "widths": widths,
        },
        "interlude": {"startSec": SEG_START, "endSec": round(B[0] + SEG_START, 3),
                      "text": L_INTRO, "beatless": True},
        "beats": [
            {"i": i, "beatRef": f"downbeat[{BEAT_IDX0 + i}]", "sec": round(SEG_START + b, 3),
             "localSec": round(b, 4), "frame": int(round(b * FPS)),
             "text": (
                 [L_INTRO, L0, L1A + L1B, L2, L3, L4A + L4B + L4C, L5, L6, L7,
                  L8, L9, L10A + L10B + L10C, L11, L12, L13, L14, L15][i] if i <= 15
                 else "（边界拍，与尾段共用，drop2 侧不渲染）"
             )}
            for i, b in enumerate(B)
        ],
        "anchors": {
            "interlude": {"sec": SEG_START, "localSec": 0.0, "frame": 0, "beatless": True},
        },
        "marks": [
            {"text": "示意", "for": "20,000（推算值）", "x": 1200, "baseline": 742, "sizePx": 22},
            {"text": "示意", "for": "差值 ≈ 68%", "x": "origin+curveLen+26", "baseline": 640,
             "sizePx": 22, "anchor": "ls"},
        ],
        "boundary": {"sec": 94.456, "note": BOUNDARY_NOTE},
        "effects": ["遮罩揭示 + 位移动入", "数值滚动", "线条生长", "亮度/颜色迁移"],
        "notes": [
            "纯排版版：无上下插画带、不加载任何插画贴图；曲线/箭头/细线/图标均为矢量绘制",
            "间奏 3.95s 无重拍，文字在段首一次性揭示，之后不动",
            "所有卡片与图形变化的起点都取自 downbeats[20..35]，脚本内不写帧号",
            "94.456 为与尾段共用的边界拍，drop2 侧不渲染新画面",
        ],
    }
    with open(TIMELINE_PATH, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)

    frame_list = list(range(TOTAL_FRAMES))
    if args.preview:
        frame_list = [30, 125, 190, 260, 330, 400, 470, 530, 600, 665, 735, 800,
                      870, 940, 1005, 1070, 1170, 1199]

    for fi in frame_list:
        t = fi / FPS
        canvas = Image.new("RGB", (SW, SH), BG)
        i = -1
        for k, bt in enumerate(B):
            if t + 1e-9 >= bt:
                i = k
        if i >= 16:
            i = 16
        age = t - B[i] if i >= 0 else t
        draw_text(canvas, i, age)
        # 舞台图形单独一层：整体放大 1.2 倍后再压到画面上（文字不参与缩放）
        stage = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        draw_stage(stage, i, age)
        if STAGE_SCALE != 1.0:
            nw = int(round(SW * STAGE_SCALE))
            nh = int(round(SH * STAGE_SCALE))
            big = stage.resize((nw, nh), Image.LANCZOS)
            layer = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
            layer.paste(big, (int(round(STAGE_SCALE_CX * SS * (1 - STAGE_SCALE))),
                              int(round(STAGE_SCALE_CY * SS * (1 - STAGE_SCALE)))), big)
            canvas.paste(layer, (0, 0), layer)
        else:
            canvas.paste(stage, (0, 0), stage)
        canvas.resize((W, H), Image.LANCZOS).save(
            os.path.join(out_dir, f"{fi:04d}.png"), compress_level=3)
        if fi % 120 == 0:
            print(f"[RENDER] {fi:>5}/{TOTAL_FRAMES}  t={SEG_START + t:7.3f}s", flush=True)

    print(f"[DONE] {'样张' if args.preview else '共'} {len(frame_list)} 帧 -> {out_dir}")
    if not args.preview:
        print(f"[DONE] 时间线 -> {TIMELINE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
