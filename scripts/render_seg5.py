#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 第五段渲染器：尾段（94.46–106.12s + 0.3s 黑场 / 359 帧）
------------------------------------------------------------
纯排版：无上下插画带、不加载任何插画贴图；刻度线为矢量排版元素。

结构（拍点全部来自 work/bgm-beats.json downbeats[36..41]，脚本内不写帧号）：
  94.456  所以这不是懒                  承接 drop2 边界论述，主句级字号
  96.710  你不需要变成另一个人            黑底白字居中
  98.963  只要在还有得选的时候，晚一分钟再决定  「晚一分钟」金色 + 时间刻度
  101.216 把快感往后放，把复利留给自己      上下分行，金色 / 灰白对置
  103.470 财富是延迟满足的奖励 / 贫穷是及时享乐的代价
          整句两行一次完整落下（上暖金、下朱红），静置 2.65s
  105.723 （无变化）                     画面停住
  106.120 硬切黑场，留 0.30s 静音

硬约束：
  * 文案逐字取自分句表，不改写
  * 全段不出现"穷人"；"贫穷"只在 103.470 那一拍正式出现
  * 所有画面变化起点只落在重拍上（揭示/下落/线条生长均从拍点起算）

输出：build/frames_seg5/%04d.png、build/timeline-seg5.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_pilot as rp  # noqa: E402
from render_pilot import BG, FPS, GOLD, GUIDE, H, RED, SW, SH, TEXT, W, ease_out_cubic  # noqa: E402
from render_tail_common import (  # noqa: E402
    dim, font, ink_bbox, mixc, paste_layer, polyline_partial, rich_layer, text_width,
)

ROOT = rp.ROOT
BEATS_PATH = rp.BEATS_PATH
SS = rp.SUPERSAMPLE

FRAMES_DIR = os.path.join(ROOT, "build", "frames_seg5")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview_seg5")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-seg5.json")

SEG_START = 94.46
CUT_SEC = 106.12                     # 硬切点
CONTENT_SEC = CUT_SEC - SEG_START    # 11.66s
CONTENT_FRAMES = 350                 # 0..349
BLACK_FRAMES = 9                     # 0.30s 黑场
TOTAL_FRAMES = CONTENT_FRAMES + BLACK_FRAMES

MAIN = 96
SUB = 84
THESIS = 104
SAFE_L, SAFE_R = 252, 1668
CENTER = 960
CY = 540

# 主题句两行的基线（按 104px 墨迹反推，使两行墨迹整体垂直居中于 540）
THESIS_UP_BASE = 478
THESIS_DN_BASE = 678

# 时间刻度（「晚一分钟」下方，320px 排版元素）
SCALE_HALF = 160.0
SCALE_Y = 652.0
SCALE_STEP = 80.0

# 文案（逐字取自分句表）
L0 = "所以这不是懒"
L1 = "你不需要变成另一个人"
L2A, L2B, L2C = "只要在还有得选的时候，", "晚一分钟", "再决定"
L3A, L3B = "把快感往后放，", "把复利留给自己"
L4UP = "财富是延迟满足的奖励"
L4DN = "贫穷是及时享乐的代价"

B: list[float] = []        # 段内拍点（B[0] 为 94.456，比段首早 4ms，按 0 处理）
BEAT_IDX0 = 0
LAYERS: dict = {}
CENTER_BASE: dict[int, float] = {}


# ---------------------------------------------------------------- 版面
def build_layout(beat_data: dict) -> None:
    global B, BEAT_IDX0
    downbeats = [float(t) for t in beat_data["downbeats"]]
    BEAT_IDX0 = next(i for i, t in enumerate(downbeats) if abs(t - 94.456) < 0.01)
    B = [round(t - SEG_START, 4) for t in downbeats[BEAT_IDX0:BEAT_IDX0 + 6]]
    assert len(B) == 6, f"尾段应有 6 个拍点（5 次变化 + 1 次静置），实际 {len(B)}"

    LAYERS[0] = rich_layer([(L0, MAIN, 900, TEXT)])
    LAYERS[1] = rich_layer([(L1, MAIN, 900, TEXT)])
    LAYERS["c2a"] = rich_layer([(L2A, SUB, 900, dim(TEXT, 0.85))])
    LAYERS["c2b"] = rich_layer([(L2B, SUB, 900, GOLD), (L2C, SUB, 900, TEXT)])
    LAYERS["c3a"] = rich_layer([(L3A, SUB, 900, dim(TEXT, 0.58))])
    LAYERS["c3b"] = rich_layer([(L3B, SUB, 900, GOLD)])
    LAYERS[4] = rich_layer([(L4UP, THESIS, 900, GOLD)])
    LAYERS[5] = rich_layer([(L4DN, THESIS, 900, RED)])


# ---------------------------------------------------------------- 文本
def draw_scale(canvas, age: float) -> None:
    """「晚一分钟」下方一条短时间刻度（320px，5 个刻）。"""
    p = min(1.0, max(0.0, (age - 0.18) / 0.42))
    if p <= 0:
        return
    d = ImageDraw.Draw(canvas)
    x0, x1 = CENTER - SCALE_HALF, CENTER + SCALE_HALF
    xe = x0 + (x1 - x0) * ease_out_cubic(p)
    d.line([(x0 * SS, SCALE_Y * SS), (xe * SS, SCALE_Y * SS)],
           fill=dim(mixc(GUIDE, TEXT, 0.52), 0.95), width=max(1, int(1.6 * SS)))
    for j in range(5):
        xt = x0 + SCALE_STEP * j
        if xt > xe + 1e-6:
            break
        a = min(1.0, (p - 0.12 * j) / 0.30) if j else 1.0
        if a <= 0:
            continue
        if j == 0:      # 起点：金色加高，代表「一分钟」的这一刻
            col, hh = GOLD, 13.0
        else:
            col, hh = mixc(GUIDE, TEXT, 0.52), 8.0
        d.line([(xt * SS, (SCALE_Y - hh) * SS), (xt * SS, (SCALE_Y + hh) * SS)],
               fill=dim(col, a), width=max(1, int(2.0 * SS)))


def draw_card0(canvas, age: float) -> None:
    """94.456 所以这不是懒 —— 承接 drop2 边界论述。"""
    p = min(1.0, age / 0.30)
    paste_layer(canvas, *LAYERS[0], CENTER, CENTER_BASE[0], p, 1.0, anchor="c")


def draw_card1(canvas, age: float) -> None:
    """96.710 左对齐单行 + 金色细底线（与 98.963 的两行居中版式区分）。"""
    p = min(1.0, age / 0.30)
    paste_layer(canvas, *LAYERS[1], SAFE_L, CENTER_BASE[1], p, 1.0, anchor="l")
    q = min(1.0, max(0.0, (age - 0.10) / 0.42))
    if q > 0:
        d = ImageDraw.Draw(canvas)
        w = text_width(L1, MAIN) * ease_out_cubic(q)
        y = CENTER_BASE[1] + 40
        d.line([(SAFE_L * SS, y * SS), ((SAFE_L + w) * SS, y * SS)],
               fill=dim(GOLD, 0.92), width=max(1, int(1.8 * SS)))


def draw_card2(canvas, age: float) -> None:
    """98.963 两行 + 时间刻度。"""
    p = min(1.0, age / 0.34)
    paste_layer(canvas, *LAYERS["c2a"], CENTER, 470, p, 1.0, anchor="c")
    p2 = min(1.0, max(0.0, (age - 0.16) / 0.34))
    paste_layer(canvas, *LAYERS["c2b"], CENTER, 600, p2, 1.0, anchor="c")
    draw_scale(canvas, age)


def draw_card3(canvas, age: float) -> None:
    """101.216 斜向对置：上行左对齐、下行右对齐（与 98.963 的两行居中区分）。"""
    p = min(1.0, age / 0.34)
    paste_layer(canvas, *LAYERS["c3a"], SAFE_L, 470, p, 1.0, anchor="l")
    p2 = min(1.0, max(0.0, (age - 0.16) / 0.34))
    w2 = text_width(L3B, SUB)
    paste_layer(canvas, *LAYERS["c3b"], SAFE_R - w2 - 6.0, 620, p2, 1.0, anchor="l")


def draw_card4(canvas, age: float) -> None:
    """103.470 主题句整句两行一次落下，停到 106.12 硬切。"""
    q = min(1.0, age / 0.52)
    drop = -86.0 * (1.0 - q * q)            # 整句同一个重力位移
    paste_layer(canvas, *LAYERS[4], CENTER, THESIS_UP_BASE + drop, 1.0, 1.0,
                slide_px=0, anchor="c")
    paste_layer(canvas, *LAYERS[5], CENTER, THESIS_DN_BASE + drop, 1.0, 1.0,
                slide_px=0, anchor="c")


# ---------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser(description="第五段（尾段）渲染")
    ap.add_argument("--preview", action="store_true", help="只渲染样张到 build/preview_seg5")
    args = ap.parse_args()

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    build_layout(beat_data)

    for k in (0, 1):
        layer, base = LAYERS[k]
        top, bot = ink_bbox(layer, base)
        CENTER_BASE[k] = round(CY - (top + bot) / 2.0, 1)

    out_dir = PREVIEW_DIR if args.preview else FRAMES_DIR
    os.makedirs(out_dir, exist_ok=True)

    widths = {
        "card0": round(text_width(L0, MAIN), 1),
        "card1": round(text_width(L1, MAIN), 1),
        "card2_l1": round(text_width(L2A, SUB), 1),
        "card2_l2": round(text_width(L2B + L2C, SUB), 1),
        "card3_l1": round(text_width(L3A, SUB), 1),
        "card3_l2": round(text_width(L3B, SUB), 1),
        "thesis_up": round(text_width(L4UP, THESIS), 1),
        "thesis_dn": round(text_width(L4DN, THESIS), 1),
    }

    timeline = {
        "fps": FPS,
        "segment": "ending",
        "startSec": SEG_START,
        "endSec": round(SEG_START + TOTAL_FRAMES / FPS, 4),
        "cutSec": CUT_SEC,
        "contentFrames": CONTENT_FRAMES,
        "blackFrames": BLACK_FRAMES,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "silenceAfterCutSec": round(BLACK_FRAMES / FPS, 4),
        "pure": True,
        "layout": {
            "bands": "removed",
            "textSizeMain": MAIN, "textSizeSub": SUB, "textSizeThesis": THESIS,
            "textLeft": SAFE_L, "safeRight": SAFE_R, "cardCenterY": CY,
            "thesisUpperBaseline": THESIS_UP_BASE, "thesisLowerBaseline": THESIS_DN_BASE,
            "timeScale": {"width": SCALE_HALF * 2, "y": SCALE_Y, "ticks": 5},
            "widths": widths,
        },
        "beats": [
            {"i": i, "beatRef": f"downbeat[{BEAT_IDX0 + i}]",
             "sec": round(SEG_START + b, 3), "localSec": b,
             "frame": max(0, int(round(b * FPS))),
             "text": [L0, L1, L2A + L2B + L2C, L3A + L3B,
                      L4UP + " / " + L4DN, "（无变化，画面停住）"][i]}
            for i, b in enumerate(B)
        ],
        "thesisHoldSec": round(CUT_SEC - (SEG_START + B[4]), 3),
        "marks": [],
        "effects": ["遮罩揭示 + 位移动入", "重力下落", "线条生长"],
        "notes": [
            "纯排版版：无上下插画带、不加载任何插画贴图",
            "第一拍 94.456 比段首 94.46 早 4ms，落在第 0 帧内，按帧 0 起算",
            "主题句 103.470 整句两行一次落下，静置 2.65s 后被 106.120 硬切",
            "106.120 硬切黑场，其后 9 帧（0.30s）纯黑静音",
            "「贫穷」整片只在 103.470 这一拍出现",
        ],
    }
    with open(TIMELINE_PATH, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)

    frame_list = list(range(TOTAL_FRAMES))
    if args.preview:
        frame_list = [1, 15, 40, 70, 88, 110, 135, 160, 172, 185, 203, 220,
                      250, 271, 290, 310, 330, 349, 352, 358]

    for fi in frame_list:
        t = fi / FPS
        canvas = Image.new("RGB", (SW, SH), BG)
        if fi < CONTENT_FRAMES:
            i = 0
            for k, bt in enumerate(B):
                if t + 1e-9 >= bt:
                    i = k
            age = t - B[i]
            if i == 0:
                draw_card0(canvas, age)
            elif i == 1:
                draw_card1(canvas, age)
            elif i == 2:
                draw_card2(canvas, age)
            elif i == 3:
                draw_card3(canvas, age)
            else:
                # 105.723 是静置位：主题句的落位时间必须从 103.470 起算，
                # 否则到了静置拍 age 归零，整句会重新下落一次。
                draw_card4(canvas, t - B[4])
        canvas.resize((W, H), Image.LANCZOS).save(
            os.path.join(out_dir, f"{fi:04d}.png"), compress_level=3)
        if fi % 50 == 0:
            print(f"[RENDER] {fi:>4}/{TOTAL_FRAMES}  t={SEG_START + t:7.3f}s", flush=True)

    print(f"[DONE] {'样张' if args.preview else '共'} {len(frame_list)} 帧 -> {out_dir}")
    if not args.preview:
        print(f"[DONE] 时间线 -> {TIMELINE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
