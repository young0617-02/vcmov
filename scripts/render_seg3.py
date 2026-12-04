#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 第三段渲染器：drop1 17.04–54.45s（18 拍 / 4 块 / 1122 帧）
------------------------------------------------------------
严格按已确认分句表执行，文案逐字不改写；所有画面变化的起点只来自
work/bgm-beats.json 的 18 个重拍（downbeat[7..24]），脚本内不写帧号。

版面（与前两段同一套系统）：
  上带 480/960/1440（延迟）· 文字槽 y 318–440 · 舞台区 452–836 · 下带 480/960/1440（即时）
  文字 84px Black 单行；换句用"槽内上滚"（遮罩窗口 + 位移），不新增动效种类。

块结构：
  块一 17.04–27.67  硬币落中轴/左转朱红并亮屏/右侧 105 滚动/左侧放大右侧压暗/两根估值条
  块二 27.67–36.17  贴现曲线/虚线对照/曲线变陡剪刀张开/贴底并标折后数值
  块三 36.17–44.68  划掉「意志」/三个机制块依次滑入/合拢与箭头/第三块只留锁形轮廓
  块四 44.68–53.18  整体翻面暖金退场/朱红上爬/红点分裂/连成下坠线 + 一拍空镜

输出：build/frames_seg3/%04d.png、build/timeline-seg3.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_pilot_v2 as v2  # noqa: E402
from render_pilot import (  # noqa: E402
    BG, D_LINE, FPS, GOLD, GUIDE, H, RED, SUPERSAMPLE, SW, SH, TEXT, W,
    ease_out_cubic, load_font, make_text_layer,
)
from render_seg2 import make_odometer, paste_odometer  # noqa: E402

ROOT = v2.ROOT
BEATS_PATH = v2.BEATS_PATH
FRAMES_DIR = os.path.join(ROOT, "build", "frames_seg3")
FRAMES_DIR_PURE = os.path.join(ROOT, "build", "frames_seg3_pure")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview_seg3")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-seg3.json")
TIMELINE_PATH_PURE = os.path.join(ROOT, "build", "timeline-seg3-pure.json")

SS = SUPERSAMPLE
SEG_START = 17.038          # downbeat[8]（分句表写作 17.04）
SEG_END = 54.45             # drop1 末（break 起点）
TOTAL_FRAMES = int(round((SEG_END - SEG_START) * FPS))   # 1122

TEXT_SIZE = 84
TEXT_X = 252
TEXT_BASE = 410             # v2：文字槽内墨迹上下留白 32/31（原 400 时为 22/41）
SLOT_TOP, SLOT_BOT = 306, 452
ROLL_PX = 88
D_ROLL = 0.34
COLS = [480, 960, 1440]
STAGE_TOP, STAGE_BOT = 452, 836
STAGE_H = STAGE_BOT - STAGE_TOP

# v2 精修：舞台矢量元素整体放大 1.2 倍（以舞台条带中心为缩放原点，不重排）
STAGE_SCALE = 1.2

# 纯排版版（--pure）：去掉上下插画带，舞台整体下移到整屏下半部并居中
PURE = False
STAGE_DY_PURE = 122          # 452→574；下边界 836→958，上下各留 122
STAGE_Y_OFF = 0.0            # 纯排版版 +122：同一套图形坐标整体下移，不做重排
WASH_CREST_PURE = 915.0      # 朱红升至 915，避开 1.2 倍放大后的红点（最低约 896）

# 块三三个机制框的小注（按各块对应文案归位；28px，只给三个词）
CAPTIONS = ["自动扣款", "挪走诱惑", "长期合约"]

LINES: list[str | None] = [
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
    None,   # 53.18 一拍空镜
]

STRIKE_IDX = 9              # 「所以"忍住"，从来不靠意志」

ILL_TOP = ["delay_rings", "delay_wheat", "delay_compound"]
ILL_BOTTOM = ["instant_takeout", "instant_phone", "instant_bottle"]

SEED = (960.0, 600.0)
DOTS: list[tuple[float, float]] = []


def SY(y: float) -> float:
    """舞台局部 y（1x）→ 舞台图层 y（2x）。STAGE_Y_OFF 用于纯排版版整体下移。"""
    return (y + STAGE_Y_OFF - STAGE_TOP) * SS


def dim(color, k: float):
    return tuple(int(round(c * k)) for c in color)


def mixc(a, b, t: float):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def recolor(layer: Image.Image, k: float) -> Image.Image:
    r, g, b, a = layer.split()
    f = lambda v: min(255, int(round(v * k)))  # noqa: E731
    return Image.merge("RGBA", (r.point(f), g.point(f), b.point(f), a))


def draw_polyline_partial(d, pts, p: float, color, width: float = 2.0) -> None:
    if p <= 0 or len(pts) < 2:
        return
    segs = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    remain = sum(segs) * ease_out_cubic(p)
    for (a, b), length in zip(zip(pts, pts[1:]), segs):
        if remain <= 0:
            break
        t = min(1.0, remain / length) if length > 0 else 1.0
        end = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        d.line([(a[0] * SS, SY(a[1])), (end[0] * SS, SY(end[1]))], fill=color, width=max(1, int(width * SS)))
        remain -= length


def draw_dashed_partial(d, a, b, p: float, color, dash: float = 11.0, gap: float = 9.0,
                        width: float = 1.0) -> None:
    if p <= 0:
        return
    total = math.hypot(b[0] - a[0], b[1] - a[1])
    target = total * ease_out_cubic(p)
    s = 0.0
    while s < target:
        e = min(s + dash, target)
        t0, t1 = s / total, e / total
        p0 = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
        p1 = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
        d.line([(p0[0] * SS, SY(p0[1])), (p1[0] * SS, SY(p1[1]))], fill=color,
               width=max(1, int(width * SS)))
        s += dash + gap


def draw_arrow(d, x0: float, x1: float, y: float, p: float, color, width: float = 1.5) -> None:
    if p <= 0:
        return
    xe = x0 + (x1 - x0) * ease_out_cubic(p)
    d.line([(x0 * SS, SY(y)), (xe * SS, SY(y))], fill=color, width=max(1, int(width * SS)))
    if p > 0.85:
        head = 9.0 * ((p - 0.85) / 0.15)
        d.polygon([(xe * SS, SY(y)), ((xe - head) * SS, SY(y - head * 0.6)),
                   ((xe - head) * SS, SY(y + head * 0.6))], fill=color)


def curve_points(k: float) -> list[tuple[float, float]]:
    pts = []
    for i in range(0, 101):
        t = i / 10.0
        v = 100.0 / (1.0 + k * t)
        pts.append((380.0 + t * 120.0, 812.0 - v / 100.0 * 300.0))
    return pts


def curve_value(k: float, t: float) -> float:
    return 100.0 / (1.0 + k * t)


def init_dots() -> None:
    global DOTS
    if DOTS:
        return
    rng = np.random.default_rng(20261123)
    pts = []
    for i in range(39):
        x = 400.0 + 1120.0 * (i / 38.0)
        trend = 520.0 + (x - 400.0) / 1120.0 * 210.0
        y = trend + float(rng.uniform(-14.0, 14.0))
        pts.append((x, y))
    DOTS = pts


def build_layout(beat_data: dict) -> dict:
    downbeats = [float(t) for t in beat_data["downbeats"]]
    stages = downbeats[7:25]      # 17.038(7) … 53.178(24)，共 18 拍
    f_main = load_font(TEXT_SIZE, 900)

    layers = [None if s is None else make_text_layer(s, f_main, TEXT) for s in LINES]

    strike_text = LINES[STRIKE_IDX] or ""
    prefix = strike_text.split("意志")[0]
    x0 = TEXT_X + float(f_main.getlength(prefix)) / SS
    x1 = x0 + float(f_main.getlength("意志")) / SS

    # 105：固定「10」+ 滚动末位；按亮度预生成 6 档，压暗时取最近档
    num_strip, cell_w, cell_h, asc, n = make_odometer(f_main, GOLD, "012345")
    layer_10, base_10 = make_text_layer("10", f_main, GOLD)
    variants = []
    for k in (1.0, 0.88, 0.76, 0.64, 0.52, 0.40):
        variants.append({"k": k, "layer10": recolor(layer_10, k), "strip": recolor(num_strip, k),
                         "base10": base_10, "cell_w": cell_w, "cell_h": cell_h,
                         "asc": asc, "n": n})
    w10 = float(f_main.getlength("10")) / SS
    wd = max(float(f_main.getlength(d)) for d in "012345") / SS
    # 末位数字在 odometer 单元格内居中，贴图起点需要左移这段内边距才能与「10」紧排
    off5 = (cell_w - float(f_main.getlength("5"))) / 2.0 / SS

    return {
        "stages": stages,
        "layers": layers,
        "strike": {"x0": x0, "x1": x1, "y": TEXT_BASE - 0.30 * TEXT_SIZE},
        "num": {"variants": variants, "x": 1440.0 - (w10 + wd) / 2.0, "base": 650,
                "w10": w10, "off5": off5},
        # 小字号标签字体只加载一次，避免逐帧读字体文件
        "fonts": {"note26": load_font(26, 400), "note24": load_font(24, 400),
                  "val38": load_font(38, 900), "cap28": load_font(28, 400)},
    }


# ---------------------------------------------------------------- 块一
def draw_block1(stage: Image.Image, ages: list[float]) -> None:
    d = ImageDraw.Draw(stage)
    a0 = ages[0]
    grow = min(1.0, a0 / 0.34)
    scale_left = 1.0 + 0.18 * ease_out_cubic(min(1.0, ages[3] / 0.34))
    k_right = 1.0 - 0.60 * ease_out_cubic(min(1.0, ages[3] / 0.34))

    cy = 586.0
    slot_w, slot_h = 300.0, 220.0

    # 左槽：段首长出；19.17 起转朱红并亮屏
    lw, lh = slot_w * scale_left, slot_h * scale_left
    lx0, lx1 = 480.0 - lw / 2, 480.0 + lw / 2
    ly1 = cy + lh / 2
    left_color = RED if ages[1] > 0 else GUIDE
    d.rounded_rectangle([lx0 * SS, SY(ly1 - lh * grow), lx1 * SS, SY(ly1)],
                        radius=10 * SS, outline=left_color, width=SS)
    if ages[1] > 0:
        pp = ease_out_cubic(min(1.0, ages[1] / 0.42))
        ph = (lh - 6) * pp
        # 一屏亮光：整块白，不加分割线（分割线会读成百叶窗/条形码）
        d.rounded_rectangle([(lx0 + 3) * SS, SY(ly1 - 3 - ph), (lx1 - 3) * SS, SY(ly1 - 3)],
                            radius=7 * SS, fill=TEXT)

    # 右槽
    ry1 = cy + slot_h / 2
    right_color = dim(GOLD, k_right) if ages[2] > 0 else dim(GUIDE, k_right)
    d.rounded_rectangle([(1440 - slot_w / 2) * SS, SY(ry1 - slot_h * grow),
                         (1440 + slot_w / 2) * SS, SY(ry1)],
                        radius=10 * SS, outline=right_color, width=SS)

    # 硬币：段首从舞台上方落定到中轴（起点 y=500，保证整枚硬币在舞台内）
    if ages[1] <= 0:
        pf = ease_out_cubic(min(1.0, a0 / 0.30))
        cx_coin, cy_coin, r = 960.0, 500.0 + (cy - 500.0) * pf, 44.0
    else:
        # 滑出用线性：缓动会让硬币在前 3 帧内瞬移出画，读不出"滑走"
        ps = min(1.0, ages[1] / 0.34)
        cx_coin, cy_coin, r = 960.0 - 1020.0 * ps, cy, 44.0
    if cx_coin > -60:
        d.ellipse([(cx_coin - r) * SS, SY(cy_coin - r), (cx_coin + r) * SS, SY(cy_coin + r)], fill=GOLD)
        d.ellipse([(cx_coin - r + 7) * SS, SY(cy_coin - r + 7),
                   (cx_coin + r - 7) * SS, SY(cy_coin + r - 7)], outline=BG, width=SS)

    # 右侧 105：10 + 滚动末位
    if ages[2] > 0:
        idx = min(5, max(0, int(round((1.0 - k_right) / 0.12))))
        v = LAYOUT["num"]["variants"][idx]
        nx, nbase = LAYOUT["num"]["x"], LAYOUT["num"]["base"]
        nbase_layer = nbase + STAGE_Y_OFF - STAGE_TOP   # 图层内基线（1x）
        stage.paste(v["layer10"], (int(round(nx * SS)), int(round(nbase_layer * SS - v["base10"]))),
                    v["layer10"])
        px = nx + LAYOUT["num"]["w10"] - LAYOUT["num"]["off5"]
        paste_odometer(stage, v["strip"], px, nbase_layer, min(1.0, ages[2] / 0.55),
                       v["cell_w"], v["cell_h"], v["asc"], v["n"])
        d.text((1440 * SS, SY(722)), "示意", font=LAYOUT["fonts"]["note26"], fill=dim(GOLD, 0.7), anchor="ms")

    # 估值条（共用基线，右（以后）明显矮一截）
    if ages[4] > 0:
        pb = ease_out_cubic(min(1.0, ages[4] / 0.34))
        d.line([(400 * SS, SY(830)), (1520 * SS, SY(830))], fill=GUIDE, width=SS)
        for cx, hgt, col in ((480.0, 110.0, RED), (1440.0, 62.0, dim(GOLD, k_right))):
            hh = hgt * pb
            d.rectangle([(cx - 45) * SS, SY(830 - hh), (cx + 45) * SS, SY(830)], fill=col)


# ---------------------------------------------------------------- 块二
def draw_block2(stage: Image.Image, ages: list[float]) -> None:
    d = ImageDraw.Draw(stage)
    # 27.667 起画曲线；29.793 加虚线对照；31.919 曲线骤降（剪刀张开）；34.045 贴底并标折后数值
    a5, a6, a7, a8 = ages[5], ages[6], ages[7], ages[8]

    p_axis = min(1.0, a5 / 0.40)
    if p_axis > 0:
        xe = 380 + (1580 - 380) * ease_out_cubic(p_axis)
        d.line([(380 * SS, SY(812)), (xe * SS, SY(812))], fill=GUIDE, width=SS)

    k = 0.35
    if a7 > 0:
        k = 0.35 + (1.9 - 0.35) * ease_out_cubic(min(1.0, a7 / 0.40))
    if a8 > 0:
        k = 1.9 + (3.2 - 1.9) * ease_out_cubic(min(1.0, a8 / 0.40))

    # v2：两条曲线加粗（2.0→3.0），虚线对照同步加粗；折后数值标签放大到 48px
    draw_polyline_partial(d, curve_points(k), min(1.0, a5 / 0.55), GOLD, 3.0)

    if a6 > 0:
        draw_dashed_partial(d, (380, 510), (1580, 660), min(1.0, a6 / 0.45),
                            dim(GOLD, 0.45), width=2.0)

    if a8 > 0:
        v = curve_value(k, 10.0)
        y_end = 812.0 - v / 100.0 * 300.0
        d.ellipse([(1575) * SS, SY(y_end - 5), (1585) * SS, SY(y_end + 5)], fill=GOLD)
        d.text((1500 * SS, SY(762)), f"≈ {int(round(v))}", font=LAYOUT["fonts"]["val38"],
               fill=GOLD, anchor="ms")

    if a5 > 0:
        d.text((384 * SS, SY(492)), "示意", font=LAYOUT["fonts"]["note24"],
               fill=dim(GOLD, 0.5), anchor="ls")


# ---------------------------------------------------------------- 块三
def draw_block3(stage: Image.Image, ages: list[float]) -> None:
    d = ImageDraw.Draw(stage)
    bw, bh, cy = 380.0, 240.0, 620.0
    for cx, i in ((480.0, 0), (960.0, 1), (1440.0, 2)):
        a = ages[10] - i * 0.10
        if a <= 0:
            continue
        p = ease_out_cubic(min(1.0, a / 0.34))
        ox = -70.0 * (1.0 - p)
        x0, x1 = cx - bw / 2 + ox, cx + bw / 2 + ox
        y0, y1 = cy - bh / 2, cy + bh / 2
        if i < 2:
            d.rounded_rectangle([x0 * SS, SY(y0), x1 * SS, SY(y1)],
                                radius=10 * SS, outline=GOLD, width=SS)
        close_age = ages[11] if i == 0 else (ages[12] if i == 1 else 0.0)
        if close_age > 0:
            pf = ease_out_cubic(min(1.0, close_age / 0.30))
            d.rounded_rectangle([x0 * SS, SY(y1 - bh * pf), x1 * SS, SY(y1)],
                                radius=10 * SS, fill=(33, 29, 19))
        icx = cx + ox
        if i == 0:
            d.rounded_rectangle([(icx - 62) * SS, SY(cy - 40), (icx + 62) * SS, SY(cy + 40)],
                                radius=7 * SS, outline=GOLD, width=SS)
            d.line([((icx - 62) * SS, SY(cy - 14)), ((icx + 62) * SS, SY(cy - 14))],
                   fill=GOLD, width=SS)
            d.line([((icx - 62) * SS, SY(cy + 22)), ((icx - 8) * SS, SY(cy + 22))],
                   fill=dim(GOLD, 0.55), width=SS)
        elif i == 1:
            for sx in (-72.0, 72.0):
                d.rounded_rectangle([(icx + sx - 34) * SS, SY(cy - 24), (icx + sx + 34) * SS, SY(cy + 24)],
                                    radius=6 * SS, outline=GOLD, width=SS)
            draw_arrow(d, icx - 34, icx + 34, cy, min(1.0, a / 0.40), dim(GOLD, 0.85), 1.5)
        else:
            d.rounded_rectangle([(icx - 34) * SS, SY(cy - 6), (icx + 34) * SS, SY(cy + 46)],
                                radius=7 * SS, outline=GOLD, width=SS)
            d.arc([(icx - 24) * SS, SY(cy - 44), (icx + 24) * SS, SY(cy + 6)],
                  180, 360, fill=GOLD, width=SS)

        # 28px 小注：跟随方块一起滑入（不单独占一拍），只在纯排版版出现
        if PURE:
            d.text(((cx + ox) * SS, SY(y1 + 38)), CAPTIONS[i],
                   font=LAYOUT["fonts"]["cap28"], fill=dim(TEXT, 0.72), anchor="ms")

    if ages[11] > 0:
        draw_arrow(d, 690.0, 770.0, cy, min(1.0, ages[11] / 0.36), dim(GOLD, 0.9), 1.5)


# ---------------------------------------------------------------- 块四
def draw_block4(stage: Image.Image, ages: list[float]) -> None:
    d = ImageDraw.Draw(stage)
    a15, a16 = ages[15], ages[16]
    init_dots()
    if a15 > 0:
        p_seed = ease_out_cubic(min(1.0, a15 / 0.16))
        r0 = 8.0 * p_seed
        d.ellipse([(SEED[0] - r0) * SS, SY(SEED[1] - r0), (SEED[0] + r0) * SS, SY(SEED[1] + r0)],
                  fill=RED)
        for i, (x, y) in enumerate(DOTS):
            p = min(1.0, max(0.0, (a15 - 0.06 - i * 0.006) / 0.22))
            if p <= 0:
                continue
            r = 8.0 * ease_out_cubic(p)
            d.ellipse([(x - r) * SS, SY(y - r), (x + r) * SS, SY(y + r)], fill=RED)
    if a16 > 0:
        pts = sorted(DOTS + [SEED], key=lambda q: q[0])
        # v2：53.178 起连线收细退场（不留整块红底收尾）
        q = ease_out_cubic(min(1.0, ages[17] / 0.45)) if len(ages) > 17 else 0.0
        col = mixc(mixc(RED, TEXT, 0.28), BG, q)
        draw_polyline_partial(d, pts, min(1.0, a16 / 0.50), col, 2.6 * (1.0 - 0.72 * q))


def draw_red_wash(canvas: Image.Image, ages: list[float]) -> None:
    """朱红从底边往上爬；纯排版版止于 915（不淹没放大后的红点）。

    v2：53.178 那一拍起整块朱红向下退场并淡出，不再以满底红块收尾。
    """
    if ages[14] <= 0:
        return
    p = ease_out_cubic(min(1.0, ages[14] / 0.55))
    crest = 1080.0 - (1080.0 - (WASH_CREST_PURE if PURE else 780.0)) * p
    peak = 0.85
    if len(ages) > 17 and ages[17] > 0:
        q = ease_out_cubic(min(1.0, ages[17] / 0.50))
        crest = crest + (1160.0 - crest) * q
        peak = 0.85 * (1.0 - q)
    ys = np.arange(SH, dtype=np.float32)
    alpha = np.clip((ys - (crest * SS - 110.0)) / 110.0, 0.0, 1.0) * (peak * 255.0)
    mask = Image.fromarray(alpha.astype(np.uint8)[:, None], "L").resize((SW, SH), Image.BILINEAR)
    canvas.paste(Image.new("RGB", (SW, SH), RED), (0, 0), mask)


# ---------------------------------------------------------------- 文字槽
def paste_line(slot: Image.Image, layer: Image.Image, base_in_layer: int, dy: float) -> None:
    y2 = int(round((TEXT_BASE + dy) * SS - base_in_layer - SLOT_TOP * SS))
    slot.paste(layer, (int(round(TEXT_X * SS)), y2), layer)


def draw_text_slot(canvas: Image.Image, t_abs: float, stages: list[float], layout: dict) -> None:
    idx = -1
    for i, ts in enumerate(stages):
        if t_abs >= ts - 1e-9:
            idx = i
    if idx < 0:
        return
    p = min(1.0, (t_abs - stages[idx]) / D_ROLL)
    layers = layout["layers"]
    cur, prev = layers[idx], (layers[idx - 1] if idx > 0 else None)
    if p >= 1.0 and cur is None:
        return
    slot = Image.new("RGBA", (SW, int((SLOT_BOT - SLOT_TOP) * SS)), (0, 0, 0, 0))
    if p >= 1.0:
        paste_line(slot, cur[0], cur[1], 0.0)
    else:
        if prev is not None:
            paste_line(slot, prev[0], prev[1], -ROLL_PX * p)
        if cur is not None:
            paste_line(slot, cur[0], cur[1], ROLL_PX * (1.0 - p))

    # 划掉「意志」：画在槽内，随文字一起滚动；用底色切断字形，读作删除线
    if idx == STRIKE_IDX:
        ps = min(1.0, max(0.0, (t_abs - stages[STRIKE_IDX]) / D_LINE))
        if ps > 0:
            st = layout["strike"]
            dy = ROLL_PX * (1.0 - p) if p < 1.0 else 0.0
            xe = st["x0"] + (st["x1"] - st["x0"]) * ease_out_cubic(ps)
            yline = (st["y"] + dy - SLOT_TOP) * SS
            ImageDraw.Draw(slot).line([((st["x0"] - 6) * SS, yline), ((xe + 6) * SS, yline)],
                                      fill=BG, width=4 * SS)

    canvas.paste(slot, (0, SLOT_TOP * SS), slot)


LAYOUT: dict = {}


def main() -> int:
    global LAYOUT, PURE, STAGE_TOP, STAGE_BOT, STAGE_Y_OFF
    ap = argparse.ArgumentParser(description="第三段（drop1）渲染")
    ap.add_argument("--preview", action="store_true", help="只渲染样张")
    ap.add_argument("--pure", action="store_true",
                    help="纯排版版：去掉上下插画带，舞台下移并占满下半屏")
    args = ap.parse_args()

    if args.pure:
        PURE = True
        STAGE_TOP, STAGE_BOT = 452 + STAGE_DY_PURE, 836 + STAGE_DY_PURE
        # 图形坐标整体下移：同一套局部坐标 + 位移参与图层换算，只挪位置不改形状
        STAGE_Y_OFF = float(STAGE_DY_PURE)

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)

    LAYOUT = build_layout(beat_data)
    stages = LAYOUT["stages"]
    tiles_top = [] if PURE else [v2.load_tile(n) for n in ILL_TOP]
    tiles_bottom = [] if PURE else [v2.load_tile(n) for n in ILL_BOTTOM]

    out_dir = PREVIEW_DIR if args.preview else (FRAMES_DIR_PURE if PURE else FRAMES_DIR)
    os.makedirs(out_dir, exist_ok=True)
    timeline_path = TIMELINE_PATH_PURE if PURE else TIMELINE_PATH

    timeline = {
        "fps": FPS,
        "segment": "drop1",
        "startSec": SEG_START,
        "endSec": SEG_END,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "layout": {
            "textX": TEXT_X, "textSize": TEXT_SIZE, "textBaseline": TEXT_BASE,
            "slot": [SLOT_TOP, SLOT_BOT], "stage": [STAGE_TOP, STAGE_BOT],
            "columns": COLS,
            "bands": "removed" if PURE else "present",
            **({} if PURE else {"upperCenterY": v2.BAND_TOP_CY,
                                "lowerCenterY": v2.BAND_BOT_CY, "illSize": v2.ILL_PX}),
        },
        "blockCaptions": ([{"cx": COLS[i], "text": CAPTIONS[i], "sizePx": 28,
                            "baseline": round(620 + 120 + 38 + STAGE_Y_OFF, 1),
                            "follows": "随机制块滑入，不单独占拍"}
                           for i in range(3)] if PURE else []),
        "anchors": [
            {"index": i, "ref": f"downbeat[{7 + i}]", "absSec": ts,
             "localSec": round(ts - SEG_START, 4), "frame": int(round((ts - SEG_START) * FPS)),
             "text": LINES[i]}
            for i, ts in enumerate(stages)
        ],
        "disclaimer": {"text": "示意", "where": "105 下方 + 贴现曲线左下",
                       "firstFrame": int(round((stages[2] - SEG_START) * FPS))},
        "notes": ([
            "纯排版版：上下插画带全部移除，舞台 452–836 下移到 574–958，整屏只留文字 + 排版图形",
            "字号 84、文案、重拍锚点、动效种类与时长均未改动",
            "硬币/估值条/曲线/机制框/红点按整屏重新定位，列网格 480/960/1440 与成组关系不变",
            "块三三个框增加 28px 小注（自动扣款 / 挪走诱惑 / 长期合约），随块滑入，不占新拍",
            "段首为硬切，与第二段末帧衔接留到全片拼接统一处理",
        ] if PURE else [
            "文案按分句表逐字渲染，未改写；引号沿用分句表里的直角双引号",
            "段首为硬切，与第二段末帧衔接留到全片拼接统一处理",
            "块间（27.67 / 36.17 / 44.68）为舞台硬切，文字用槽内上滚过渡",
        ]),
    }

    frame_list = list(range(TOTAL_FRAMES))
    if args.preview:
        # 每拍取"动画刚结束"的一帧（重拍帧 + 0.4~0.6s），另加段首、换句槽内滚动中途、末帧
        frame_list = [1, 15, 66, 70, 140, 200, 270, 340, 400, 460, 525, 590, 655,
                      720, 780, 845, 910, 975, 1035, 1096, 1121]

    for fi in frame_list:
        t_abs = SEG_START + fi / FPS
        ages = [max(0.0, t_abs - ts) for ts in stages]
        canvas = Image.new("RGB", (SW, SH), BG)

        p_top = min(1.0, ages[0] / v2.D_ILL)
        if p_top > 0 and tiles_top:
            off = 0.0
            if ages[13] > 0:
                off = -260.0 * ease_out_cubic(min(1.0, ages[13] / 0.42))
            for i, tile in enumerate(tiles_top):
                v2.paste_ill(canvas, tile, COLS[i], v2.BAND_TOP_CY + off, p_top, +1)

        p_bot = min(1.0, ages[1] / v2.D_ILL)
        if p_bot > 0 and tiles_bottom:
            for i, tile in enumerate(tiles_bottom):
                v2.paste_ill(canvas, tile, COLS[i], v2.BAND_BOT_CY, p_bot, -1)

        draw_red_wash(canvas, ages)

        stage = Image.new("RGBA", (SW, STAGE_H * SS), (0, 0, 0, 0))
        if t_abs < stages[13] + 0.22:
            if t_abs < stages[10]:
                draw_block1(stage, ages) if t_abs < stages[5] else draw_block2(stage, ages)
            else:
                draw_block3(stage, ages)
        else:
            draw_block4(stage, ages)

        if 0 < ages[13] < 0.44:
            p = ages[13] / 0.44
            sy = abs(math.cos(math.pi * p))
            h2 = max(2, int(STAGE_H * SS * sy))
            squashed = stage.resize((SW, h2), Image.LANCZOS)
            strip = Image.new("RGBA", (SW, STAGE_H * SS), (0, 0, 0, 0))
            strip.paste(squashed, (0, int((STAGE_H * SS - h2) / 2)), squashed)
        else:
            strip = stage
        # v2：整体放大 1.2 倍（以条带中心为原点），再贴回舞台区
        if STAGE_SCALE != 1.0:
            nw = int(round(SW * STAGE_SCALE))
            nh = int(round(STAGE_H * SS * STAGE_SCALE))
            scaled = strip.resize((nw, nh), Image.LANCZOS)
            px = int(round(SW / 2.0 - nw / 2.0))
            py = int(round(STAGE_TOP * SS - (nh - STAGE_H * SS) / 2.0))
            canvas.paste(scaled, (px, py), scaled)
        else:
            canvas.paste(strip, (0, int(STAGE_TOP * SS)), strip)

        draw_text_slot(canvas, t_abs, stages, LAYOUT)

        out = canvas.resize((W, H), Image.LANCZOS)
        out.save(os.path.join(out_dir, f"{fi:04d}.png"), compress_level=3)

        if fi % 120 == 0 or args.preview:
            print(f"[RENDER] {fi:>4}/{TOTAL_FRAMES}  t={t_abs:7.3f}s -> {out_dir}")

    if not args.preview:
        with open(timeline_path, "w", encoding="utf-8") as f:
            json.dump(timeline, f, ensure_ascii=False, indent=2)
        print(f"[DONE] 共 {TOTAL_FRAMES} 帧 -> {out_dir}")
        print(f"[DONE] 时间线 -> {timeline_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
