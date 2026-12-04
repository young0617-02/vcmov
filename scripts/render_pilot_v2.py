#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 试片 v2：0–10.66s 前奏段 + 上下插画带（供与 v1 对比）
------------------------------------------------------------
与 v1 的唯一差异是新增上下各 240px 的插画带；文字内容、字号层级、基线、
重拍锚点、动效种类（遮罩揭示 / 位移动入 / 线条生长）全部沿用 v1，不做任何改动。

版式（1x 坐标）：
  上带 y 0–240    3 张「延迟」插画，200×200，中心 y=120，x=480/960/1440
  文字区 y 240–840（v1 原有两行主句、副句原位不动）
  下带 y 840–1080 3 张「即时」插画，200×200，中心 y=960，x=280/520/1640
    下带刻意留出 x≈620–1540 的空区，因为 v1 的收束句基线在 985（落在下带内），
    插画必须避让，不能挤压或移动文字。

语义：上带＝延迟（年轮/麦穗/复利），下带＝即时（外卖盒/手机屏/空瓶），
      对置的是「两种时间」而不是「两种人」，画面中不出现任何人物。

插画动效：只做「遮罩揭示（自左向右刮开）」+「缓慢位移动入（向画面中心收拢）」，
          时长 0.95s，远短于下一拍 2.126s，不抢文字节拍；起始帧严格等于重拍帧。

输出：build/frames_v2/%04d.png、build/timeline-v2.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from render_pilot import (  # noqa: E402  v1 的一切视觉参数都从这里继承
    CLOSE_BASELINE, CLOSE_SIZE, CLOSE_TEXT, D_LINE, D_REVEAL, FPS, GUIDE, GOLD,
    RAIL_CY, RAIL_X, RED, ROW1_BASELINE, ROW2_BASELINE, SUB_POVERTY, SUB_SIZE,
    SUB_WEALTH, SUPERSAMPLE, SW, SH, TEXT, TEXT_X, TOTAL_FRAMES, W, H,
    WORD_POVERTY, WORD_SIZE, WORD_WEALTH, draw_hline, draw_vline, ease_out_cubic,
    load_font, make_text_layer, paste_reveal,BG,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
ILL_DIR = os.path.join(ROOT, "assets", "ill")
FRAMES_DIR = os.path.join(ROOT, "build", "frames_v2")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-v2.json")

SS = SUPERSAMPLE

# 插画带版式（1x 坐标）
ILL_PX = 216                      # 显示边长（带高 240，上下各留 12px）
ILL_PX2 = ILL_PX * SS             # 2x 画布上的边长（贴图按此尺寸预缩放）
BAND_TOP_CY = 120                 # 上带中心（带 0–240）
BAND_BOT_CY = 960                 # 下带中心（带 840–1080）
UPPER_X = [400, 960, 1520]
LOWER_X = [300, 536, 1662]        # 左侧两张成组，右侧一张；中间空出收束句
D_ILL = 0.95                      # 插画揭示时长（秒）
DRIFT_PX = 12                     # 位移动入距离（向画面中心收拢）
FEATHER_PX2 = 60                  # 遮罩前沿柔边宽度（2x 像素，约 30px 显示）

# (非正是上带? , x, 贴图文件名)
ILL_PLAN = [
    # 重拍 1（2.157s）：年轮 vs 外卖盒
    ("top", UPPER_X[0], "delay_rings"),
    ("bottom", LOWER_X[0], "instant_takeout"),
    # 重拍 2（4.283s）：麦穗 vs 手机屏
    ("top", UPPER_X[1], "delay_wheat"),
    ("bottom", LOWER_X[1], "instant_phone"),
    # 重拍 3（6.408s）：复利 vs 空瓶
    ("top", UPPER_X[2], "delay_compound"),
    ("bottom", LOWER_X[2], "instant_bottle"),
]


def load_tile(name: str) -> Image.Image:
    """贴图原始 480×480，按 2x 画布上的实际显示尺寸做一次高质量缩放。"""
    im = Image.open(os.path.join(ILL_DIR, name + ".png")).convert("RGB")
    return im.resize((ILL_PX2, ILL_PX2), Image.LANCZOS)


def paste_ill(canvas: Image.Image, tile: Image.Image, cx_1x: float, cy_1x: float,
              progress: float, inward: int) -> None:
    """
    遮罩揭示 + 缓慢位移动入，两者同向，形成"从画面外滑入并落定"的单一动势。
    inward = +1：上带，自画面顶边向下揭示、向下位移；
    inward = -1：下带，自画面底边向上揭示、向上位移。

    位移按亚像素做仿射重采样：若按整数像素贴图，位移末端的取整会在一帧内造成 1px 跳变，
    在卡点校验里会多出一个"无对应重拍的变化段"。
    """
    p = ease_out_cubic(progress)
    if p <= 0:
        return
    size = ILL_PX2
    edge = p * size

    idx = np.arange(size, dtype=np.float32)
    if inward > 0:
        ramp = np.clip((edge - idx) / FEATHER_PX2, 0.0, 1.0)          # 上带：上→下
    else:
        ramp = np.clip((idx - (size - edge)) / FEATHER_PX2, 0.0, 1.0)  # 下带：下→上
    if ramp.max() <= 0.0:
        return
    mask = Image.fromarray(np.tile((ramp * 255.0)[:, None], (1, size)).astype(np.uint8), "L")

    patch = tile.convert("RGBA")
    patch.putalpha(mask)

    dy = -inward * DRIFT_PX * SS * (1.0 - p)   # 负值 = 向上，正值 = 向下
    if abs(dy) > 0.15:
        patch = patch.transform(patch.size, Image.AFFINE, (1, 0, 0, 0, 1, -dy),
                                resample=Image.BICUBIC)

    x = int(round(cx_1x * SS - size / 2.0))
    y = int(round(cy_1x * SS - size / 2.0))
    canvas.paste(patch, (x, y), patch)


def main() -> int:
    ap = argparse.ArgumentParser(description="v2 试片渲染（含插画带）")
    ap.add_argument("--preview", action="store_true", help="只渲染几张样张到 build/preview_v2")
    args = ap.parse_args()

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    downbeats = [float(t) for t in beat_data["downbeats"]]

    # 与 v1 完全一致的锚点：段落内 4 个重拍（10.660 是段落终点，不是画面落点）
    t_pair = [downbeats[0], downbeats[1], downbeats[2]]
    t_close = downbeats[3]

    f_word = load_font(WORD_SIZE, 900)
    f_sub = load_font(SUB_SIZE, 400)
    f_close = load_font(CLOSE_SIZE, 400)

    layer_wealth, wl_base = make_text_layer(WORD_WEALTH, f_word, GOLD)
    layer_poverty, pl_base = make_text_layer(WORD_POVERTY, f_word, RED)
    layer_sub_w, sw_base = make_text_layer(SUB_WEALTH, f_sub, TEXT)
    layer_sub_p, sp_base = make_text_layer(SUB_POVERTY, f_sub, TEXT)
    layer_close, cl_base = make_text_layer(CLOSE_TEXT, f_close, TEXT)

    word_advance = f_word.getlength("财") / SS
    sub_x = TEXT_X + word_advance * 2 + 26
    close_x = (W - f_close.getlength(CLOSE_TEXT) / SS) / 2.0
    sub_w_end = sub_x + f_sub.getlength(SUB_WEALTH) / SS
    sub_p_end = sub_x + f_sub.getlength(SUB_POVERTY) / SS

    tiles = {name: load_tile(name) for _, _, name in ILL_PLAN}

    out_dir = os.path.join(ROOT, "build", "preview_v2") if args.preview else FRAMES_DIR
    os.makedirs(out_dir, exist_ok=True)

    timeline = {
        "fps": FPS,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "version": "v2",
        "differenceFromV1": "新增上下各 240px 插画带；文字位置/字号/动效/卡点不变",
        "layout": {
            "bandTop": [0, 240], "textArea": [240, 840], "bandBottom": [840, 1080],
            "illSize": ILL_PX,
            "upperCenters": UPPER_X, "lowerCenters": LOWER_X,
            "closeTextSafeZone": [620, 1540],
        },
        "anchors": {
            "words": {"beatRef": "downbeat[0]", "sec": t_pair[0], "frame": int(round(t_pair[0] * FPS))},
            "wealthSub": {"beatRef": "downbeat[1]", "sec": t_pair[1], "frame": int(round(t_pair[1] * FPS))},
            "povertySub": {"beatRef": "downbeat[2]", "sec": t_pair[2], "frame": int(round(t_pair[2] * FPS))},
            "close": {"beatRef": "downbeat[3]", "sec": t_close, "frame": int(round(t_close * FPS))},
        },
        "illustrations": [
            {"file": f"assets/ill/{name}.png", "band": band, "centerX": cx,
             "beatRef": f"downbeat[{i // 2}]", "sec": t_pair[i // 2],
             "frame": int(round(t_pair[i // 2] * FPS))}
            for i, (band, cx, name) in enumerate(ILL_PLAN)
        ],
        "firstAudibleDownbeatSec": beat_data["rhythm"].get("firstAudibleDownbeatSec"),
    }

    # 预览：取"全部元素已出现"后的几帧，检查版式
    frame_list = range(TOTAL_FRAMES)
    if args.preview:
        frame_list = [0, 70, 135, 200, 262, 300, 319]

    for frame_idx in frame_list:
        t = frame_idx / FPS
        canvas = Image.new("RGB", (SW, SH), BG)

        # ---- 与 v1 完全相同的静态弱起标记 ----
        ImageDraw.Draw(canvas).line(
            [((RAIL_X - 72) * SS, RAIL_CY * SS), (RAIL_X * SS, RAIL_CY * SS)],
            fill=GUIDE, width=1 * SS)
        node = 3 * SS
        ImageDraw.Draw(canvas).rectangle(
            [(RAIL_X * SS - node, RAIL_CY * SS - node),
             (RAIL_X * SS + node, RAIL_CY * SS + node)], fill=GOLD)

        # ---- 插画带：三对插画分别锚在重拍 1/2/3 上，与文字同帧开始 ----
        for i, (band, cx, name) in enumerate(ILL_PLAN):
            p_ill = (t - t_pair[i // 2]) / D_ILL
            if p_ill > 0:
                cy = BAND_TOP_CY if band == "top" else BAND_BOT_CY
                paste_ill(canvas, tiles[name], cx, cy, p_ill, +1 if band == "top" else -1)

        # ---- 以下四段与 v1 逐字一致 ----
        p_words = (t - t_pair[0]) / D_REVEAL
        if p_words > 0:
            paste_reveal(canvas, layer_wealth, wl_base, TEXT_X, ROW1_BASELINE, p_words)
            paste_reveal(canvas, layer_poverty, pl_base, TEXT_X, ROW2_BASELINE, p_words)
            draw_vline(canvas, RAIL_X, RAIL_CY, 250, (t - t_pair[0]) / D_LINE, GUIDE, 1)

        p_sub_w = (t - t_pair[1]) / D_REVEAL
        if p_sub_w > 0:
            paste_reveal(canvas, layer_sub_w, sw_base, sub_x, ROW1_BASELINE, p_sub_w, slide_px=14)
            draw_hline(canvas, sub_x, sub_w_end, ROW1_BASELINE + 22, p_sub_w, GOLD, 1)

        p_sub_p = (t - t_pair[2]) / D_REVEAL
        if p_sub_p > 0:
            paste_reveal(canvas, layer_sub_p, sp_base, sub_x, ROW2_BASELINE, p_sub_p, slide_px=14)
            draw_hline(canvas, sub_x, sub_p_end, ROW2_BASELINE + 22, p_sub_p, RED, 1)

        p_close = (t - t_close) / D_REVEAL
        if p_close > 0:
            paste_reveal(canvas, layer_close, cl_base, close_x, CLOSE_BASELINE, p_close, slide_px=12)

        out = canvas.resize((W, H), Image.LANCZOS)
        out.save(os.path.join(out_dir, f"{frame_idx:04d}.png"), compress_level=3)

        if frame_idx % 40 == 0 or args.preview:
            print(f"[RENDER] {frame_idx:>4}/{TOTAL_FRAMES}  t={t:6.3f}s -> {out_dir}")

    if not args.preview:
        with open(TIMELINE_PATH, "w", encoding="utf-8") as f:
            json.dump(timeline, f, ensure_ascii=False, indent=2)
        print(f"[DONE] 共 {TOTAL_FRAMES} 帧 -> {FRAMES_DIR}")
        print(f"[DONE] 锚点解析 -> {TIMELINE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
