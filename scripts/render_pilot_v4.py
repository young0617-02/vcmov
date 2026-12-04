#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 试片 v4：开头段（0–10.66s）定稿版
------------------------------------------------------------
相对 v3 只改两处（方案 A）：
  1. 收束句从下带里移出，基线上移到文字区内。用户建议"约 820"，但实测 820 会让墨迹
     （776.0–825.5）压到第二行副句的下划线（y=782），所以取 832 → 墨迹 788.0–837.5，
     与下划线留 6px、下缘仍在 840 的文字区内。
  2. 下带三张插画改为全宽等距：480 / 960 / 1440（宽度仍 216），纵向仍为 852–1068。
  3. （后续指令）上带三张同步改为 480 / 960 / 1440，与下带同一列网格；纵向与尺寸不变。
     已交付的 pilot-00-10s-v4.mp4 未重渲（用户明确不必单独再出一版开头段），
     该改动随后续段落的渲染落地。

其余一律不动：其他文字、字号、四个重拍锚点、动效种类与时长、音频与音效落点、插画贴图。

输出：build/frames_v4/%04d.png、build/timeline-v4.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import render_pilot_v2 as v2  # noqa: E402  复用 v2 的插画贴图与揭示/位移实现
from render_pilot import (  # noqa: E402
    CLOSE_SIZE, CLOSE_TEXT, D_LINE, D_REVEAL, FPS, GOLD, GUIDE, RAIL_CY, RAIL_X,
    RED, ROW1_BASELINE, ROW2_BASELINE, SUB_POVERTY, SUB_SIZE, SUB_WEALTH, SW, SH,
    TEXT, TEXT_X, TOTAL_FRAMES, W, H, WORD_POVERTY, WORD_SIZE, WORD_WEALTH, BG,
    SUPERSAMPLE, draw_hline, draw_vline, load_font, make_text_layer, paste_reveal,
)

ROOT = v2.ROOT
BEATS_PATH = v2.BEATS_PATH
FRAMES_DIR = os.path.join(ROOT, "build", "frames_v4")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline-v4.json")

SS = SUPERSAMPLE

CLOSE_BASELINE_V4 = 832          # 收束句新基线（墨迹 788.0–837.5，避开 y=782 下划线）
LOWER_X = [480, 960, 1440]       # 下带全宽等距
UPPER_X = [480, 960, 1440]       # 上带同步到同一列网格（居中列 960 不变）

ILL_PLAN = [
    ("top", UPPER_X[0], "delay_rings", 0),
    ("bottom", LOWER_X[0], "instant_takeout", 0),
    ("top", UPPER_X[1], "delay_wheat", 1),
    ("bottom", LOWER_X[1], "instant_phone", 1),
    ("top", UPPER_X[2], "delay_compound", 2),
    ("bottom", LOWER_X[2], "instant_bottle", 2),
]


def main() -> int:
    ap = argparse.ArgumentParser(description="v4 开头段定稿渲染")
    ap.add_argument("--preview", action="store_true", help="只渲染样张到 build/preview_v4")
    args = ap.parse_args()

    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    downbeats = [float(t) for t in beat_data["downbeats"]]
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
    close_len = f_close.getlength(CLOSE_TEXT) / SS
    close_x = (W - close_len) / 2.0
    sub_w_end = sub_x + f_sub.getlength(SUB_WEALTH) / SS
    sub_p_end = sub_x + f_sub.getlength(SUB_POVERTY) / SS

    tiles = {name: v2.load_tile(name) for _, _, name, _ in ILL_PLAN}

    out_dir = os.path.join(ROOT, "build", "preview_v4") if args.preview else FRAMES_DIR
    os.makedirs(out_dir, exist_ok=True)

    timeline = {
        "fps": FPS, "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4), "version": "v4",
        "differenceFromV3": "收束句基线上移 985 → 832；下带插画改为全宽等距 480/960/1440",
        "layout": {
            "bandTop": [0, 240], "textArea": [240, 840], "bandBottom": [840, 1080],
            "illSize": v2.ILL_PX,
            "upperCenters": UPPER_X, "lowerCenters": LOWER_X,
            "closeText": {"baseline": CLOSE_BASELINE_V4,
                          "inkTop": 788.0, "inkBottom": 837.5,
                          "spanX": [round(close_x, 1), round(close_x + close_len, 1)],
                          "note": "用户建议 820，但 820 会压 y=782 下划线，故取 832"},
        },
        "anchors": {
            "words": {"beatRef": "downbeat[0]", "sec": t_pair[0], "frame": int(round(t_pair[0] * FPS))},
            "wealthSub": {"beatRef": "downbeat[1]", "sec": t_pair[1], "frame": int(round(t_pair[1] * FPS))},
            "povertySub": {"beatRef": "downbeat[2]", "sec": t_pair[2], "frame": int(round(t_pair[2] * FPS))},
            "close": {"beatRef": "downbeat[3]", "sec": t_close, "frame": int(round(t_close * FPS))},
        },
        "illustrations": [
            {"file": f"assets/ill/{name}.png", "band": band, "centerX": cx,
             "beatRef": f"downbeat[{idx}]", "sec": t_pair[idx], "frame": int(round(t_pair[idx] * FPS))}
            for band, cx, name, idx in ILL_PLAN
        ],
        "firstAudibleDownbeatSec": beat_data["rhythm"].get("firstAudibleDownbeatSec"),
    }

    frame_list: list[int] | range = range(TOTAL_FRAMES)
    if args.preview:
        frame_list = [70, 135, 200, 262, 319]

    for frame_idx in frame_list:
        t = frame_idx / FPS
        canvas = Image.new("RGB", (SW, SH), BG)

        ImageDraw.Draw(canvas).line(
            [((RAIL_X - 72) * SS, RAIL_CY * SS), (RAIL_X * SS, RAIL_CY * SS)],
            fill=GUIDE, width=1 * SS)
        node = 3 * SS
        ImageDraw.Draw(canvas).rectangle(
            [(RAIL_X * SS - node, RAIL_CY * SS - node),
             (RAIL_X * SS + node, RAIL_CY * SS + node)], fill=GOLD)

        for band, cx, name, idx in ILL_PLAN:
            p_ill = (t - t_pair[idx]) / v2.D_ILL
            if p_ill > 0:
                cy = v2.BAND_TOP_CY if band == "top" else v2.BAND_BOT_CY
                v2.paste_ill(canvas, tiles[name], cx, cy, p_ill, +1 if band == "top" else -1)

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
            paste_reveal(canvas, layer_close, cl_base, close_x, CLOSE_BASELINE_V4, p_close, slide_px=12)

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
