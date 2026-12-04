#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vcmov 试片渲染器：0–10.66s 前奏段，纯排版动画。
------------------------------------------------------------
核心约束：
  * 所有画面变化的**起点**由 work/bgm-beats.json 的重拍数据决定，脚本内不出现任何手写帧号。
  * 只使用四种动效：遮罩揭示、位移动入、线条生长（本段无数值滚动）。
  * 单镜头内同时进行的动效不超过两种。
  * 2x 超采样渲染后 LANCZOS 下采样，保证 1px 辅助线与小字号边缘干净。

输出：build/frames/%04d.png（1920×1080）、build/timeline.json（锚点解析结果）
"""
from __future__ import annotations

import json
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS_PATH = os.path.join(ROOT, "work", "bgm-beats.json")
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansSC-VF.ttf")
FRAMES_DIR = os.path.join(ROOT, "build", "frames")
TIMELINE_PATH = os.path.join(ROOT, "build", "timeline.json")

FPS = 30
SEG_END_SEC = 10.66
TOTAL_FRAMES = int(round(SEG_END_SEC * FPS))  # 320 帧 = 10.6667s，覆盖到段落终点前
SUPERSAMPLE = 2

W, H = 1920, 1080
SW, SH = W * SUPERSAMPLE, H * SUPERSAMPLE

# 视觉规范
BG = (11, 11, 15)        # #0B0B0F
GOLD = (232, 181, 75)    # #E8B54B 延迟/奖励
RED = (209, 69, 59)      # #D1453B 即时/代价
TEXT = (237, 237, 237)   # #EDEDED 正文
GUIDE = (42, 42, 51)     # #2A2A33 辅助线

# 版面（1x 坐标，绘制时统一 ×2）
RAIL_X = 200
RAIL_CY = 540
TEXT_X = 252
ROW1_BASELINE = 470
ROW2_BASELINE = 760
CLOSE_BASELINE = 985
WORD_SIZE = 104          # 主句 96–120px
SUB_SIZE = 54            # 副句 48–56px
CLOSE_SIZE = 52

# 文案（第二人称口吻的收束问句）
WORD_WEALTH = "财富"
WORD_POVERTY = "贫穷"
SUB_WEALTH = "是延迟满足的奖励"
SUB_POVERTY = "是及时享乐的代价"
CLOSE_TEXT = "你在等，还是在要？"

# 动效时长（秒）
D_REVEAL = 0.40
D_LINE = 0.36


def ease_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def load_font(size_px: int, weight: int) -> ImageFont.FreeTypeFont:
    """size_px 为 1x 版面字号；内部按超采样倍数放大。"""
    f = ImageFont.truetype(FONT_PATH, size_px * SUPERSAMPLE)
    f.set_variation_by_name("Black" if weight >= 700 else "Regular")
    return f


def make_text_layer(text: str, font: ImageFont.FreeTypeFont, color: tuple[int, int, int]):
    """
    预渲染一行文本为 RGBA 图层（透明底），返回 (图层, 基线在图层内的 y 坐标)。
    左上留 6px 内边距，避免抗锯齿被裁切。
    """
    pad = 6 * SUPERSAMPLE
    w = int(math.ceil(font.getlength(text))) + pad * 2
    ascent, descent = font.getmetrics()
    h = ascent + descent + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    baseline_y = pad + ascent
    d.text((pad, baseline_y), text, font=font, fill=color + (255,), anchor="ls")
    return img, baseline_y


def paste_reveal(canvas: Image.Image, layer: Image.Image, layer_baseline: int,
                 x_1x: float, baseline_1x: float, progress: float,
                 slide_px: float = 18.0) -> None:
    """遮罩揭示 + 位移动入：文本从下方槽位升起，可见区域自下而上展开。"""
    p = ease_out_cubic(progress)
    if p <= 0:
        return
    w, h = layer.size
    alpha = layer.getchannel("A")
    bb = alpha.getbbox()
    if bb is None:
        return
    _, ink_top, _, ink_bottom = bb
    # 揭示带以字形墨迹框为基准，从墨迹下缘向上展开，跳过空白下缘
    band_top = ink_bottom - (ink_bottom - ink_top) * p
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rectangle([0, band_top, w, ink_bottom], fill=255)
    # 关键：揭示遮罩必须与图层自身 alpha 相乘，否则透明底会被当成纯色块贴上去
    combined = ImageChops.multiply(alpha, mask)
    offset_y = (slide_px * SUPERSAMPLE) * (1.0 - p)
    x = int(round(x_1x * SUPERSAMPLE))
    top = int(round(baseline_1x * SUPERSAMPLE - layer_baseline + offset_y))
    canvas.paste(layer, (x, top), combined)


def draw_vline(canvas: Image.Image, x_1x: float, cy_1x: float, half_len_1x: float,
               progress: float, color: tuple[int, int, int], width_1x: int = 1) -> None:
    """线条生长：以中点为轴上下对称生长。"""
    p = ease_out_cubic(progress)
    if p <= 0:
        return
    half = half_len_1x * p
    d = ImageDraw.Draw(canvas)
    x = x_1x * SUPERSAMPLE
    cy = cy_1x * SUPERSAMPLE
    d.line([(x, cy - half * SUPERSAMPLE), (x, cy + half * SUPERSAMPLE)],
           fill=color, width=width_1x * SUPERSAMPLE)


def draw_hline(canvas: Image.Image, x0_1x: float, x1_1x: float, y_1x: float,
               progress: float, color: tuple[int, int, int], width_1x: int = 1) -> None:
    """线条生长：从左向右。"""
    p = ease_out_cubic(progress)
    if p <= 0:
        return
    d = ImageDraw.Draw(canvas)
    xe = x0_1x + (x1_1x - x0_1x) * p
    d.line([(x0_1x * SUPERSAMPLE, y_1x * SUPERSAMPLE), (xe * SUPERSAMPLE, y_1x * SUPERSAMPLE)],
           fill=color, width=width_1x * SUPERSAMPLE)


def main() -> int:
    with open(BEATS_PATH, "r", encoding="utf-8") as f:
        beat_data = json.load(f)
    downbeats: list[float] = [float(t) for t in beat_data["downbeats"]]
    beats: list[float] = [float(t) for t in beat_data["beats"]]

    def resolve(anchor: str) -> float:
        """把 'downbeat[0]' / 'beat[2]' 解析为秒。所有时间只来自重拍/拍点数据。"""
        if anchor.startswith("downbeat[") and anchor.endswith("]"):
            return downbeats[int(anchor[9:-1])]
        if anchor.startswith("beat[") and anchor.endswith("]"):
            return beats[int(anchor[5:-1])]
        raise ValueError(f"未知锚点：{anchor}")

    # 本段内 4 个重拍（10.660 为段落终点，不属于本段画面变化）
    A_WORDS = "downbeat[0]"     # 2.157s 财富 / 贫穷 对置
    A_WEALTH_SUB = "downbeat[1]"  # 4.283s 是延迟满足的奖励
    A_POVERTY_SUB = "downbeat[2]"  # 6.408s 是及时享乐的代价
    A_CLOSE = "downbeat[3]"     # 8.534s 第二人称收束

    t_words = resolve(A_WORDS)
    t_wealth_sub = resolve(A_WEALTH_SUB)
    t_poverty_sub = resolve(A_POVERTY_SUB)
    t_close = resolve(A_CLOSE)

    # 预渲染文本图层（只做一次）
    f_word = load_font(WORD_SIZE, 900)
    f_sub = load_font(SUB_SIZE, 400)
    f_close = load_font(CLOSE_SIZE, 400)

    layer_wealth, wl_base = make_text_layer(WORD_WEALTH, f_word, GOLD)
    layer_poverty, pl_base = make_text_layer(WORD_POVERTY, f_word, RED)
    layer_sub_w, sw_base = make_text_layer(SUB_WEALTH, f_sub, TEXT)
    layer_sub_p, sp_base = make_text_layer(SUB_POVERTY, f_sub, TEXT)
    layer_close, cl_base = make_text_layer(CLOSE_TEXT, f_close, TEXT)

    # 副句横向起点：紧接主词（1x 坐标；字体对象是 2x 字号，长度需折算回 1x）
    word_advance = f_word.getlength("财") / SUPERSAMPLE
    sub_x = TEXT_X + word_advance * 2 + 26
    close_x = (W - f_close.getlength(CLOSE_TEXT) / SUPERSAMPLE) / 2.0

    # 副句下划线终点（1x 坐标）
    sub_w_end = sub_x + f_sub.getlength(SUB_WEALTH) / SUPERSAMPLE
    sub_p_end = sub_x + f_sub.getlength(SUB_POVERTY) / SUPERSAMPLE

    os.makedirs(FRAMES_DIR, exist_ok=True)

    timeline = {
        "fps": FPS,
        "totalFrames": TOTAL_FRAMES,
        "durationSec": round(TOTAL_FRAMES / FPS, 4),
        "anchors": {
            "words": {"beatRef": A_WORDS, "sec": t_words, "frame": int(round(t_words * FPS))},
            "wealthSub": {"beatRef": A_WEALTH_SUB, "sec": t_wealth_sub, "frame": int(round(t_wealth_sub * FPS))},
            "povertySub": {"beatRef": A_POVERTY_SUB, "sec": t_poverty_sub, "frame": int(round(t_poverty_sub * FPS))},
            "close": {"beatRef": A_CLOSE, "sec": t_close, "frame": int(round(t_close * FPS))},
        },
        "firstAudibleDownbeatSec": beat_data["rhythm"].get("firstAudibleDownbeatSec"),
    }

    for frame_idx in range(TOTAL_FRAMES):
        t = frame_idx / FPS
        canvas = Image.new("RGB", (SW, SH), BG)

        # ---- 0–2.157s 弱起：静态极简标记（无画面变化）----
        # 水平短引导线 + 金色节点，自第 0 帧即存在
        ImageDraw.Draw(canvas).line(
            [((RAIL_X - 72) * SUPERSAMPLE, RAIL_CY * SUPERSAMPLE),
             (RAIL_X * SUPERSAMPLE, RAIL_CY * SUPERSAMPLE)],
            fill=GUIDE, width=1 * SUPERSAMPLE)
        node = 3 * SUPERSAMPLE
        ImageDraw.Draw(canvas).rectangle(
            [(RAIL_X * SUPERSAMPLE - node, RAIL_CY * SUPERSAMPLE - node),
             (RAIL_X * SUPERSAMPLE + node, RAIL_CY * SUPERSAMPLE + node)],
            fill=GOLD)

        # ---- 重拍 1（2.157s）：财富 / 贫穷 对置 + 中轴竖线生长 ----
        p_words = (t - t_words) / D_REVEAL
        if p_words > 0:
            paste_reveal(canvas, layer_wealth, wl_base, TEXT_X, ROW1_BASELINE, p_words)
            paste_reveal(canvas, layer_poverty, pl_base, TEXT_X, ROW2_BASELINE, p_words)
            draw_vline(canvas, RAIL_X, RAIL_CY, 250, (t - t_words) / D_LINE, GUIDE, 1)

        # ---- 重拍 2（4.283s）：金色副句揭示 + 下划线生长 ----
        p_sub_w = (t - t_wealth_sub) / D_REVEAL
        if p_sub_w > 0:
            paste_reveal(canvas, layer_sub_w, sw_base, sub_x, ROW1_BASELINE, p_sub_w, slide_px=14)
            draw_hline(canvas, sub_x, sub_w_end, ROW1_BASELINE + 22, p_sub_w, GOLD, 1)

        # ---- 重拍 3（6.408s）：朱红副句揭示 + 下划线生长 ----
        p_sub_p = (t - t_poverty_sub) / D_REVEAL
        if p_sub_p > 0:
            paste_reveal(canvas, layer_sub_p, sp_base, sub_x, ROW2_BASELINE, p_sub_p, slide_px=14)
            draw_hline(canvas, sub_x, sub_p_end, ROW2_BASELINE + 22, p_sub_p, RED, 1)

        # ---- 重拍 4（8.534s）：第二人称收束问句 ----
        p_close = (t - t_close) / D_REVEAL
        if p_close > 0:
            paste_reveal(canvas, layer_close, cl_base, close_x, CLOSE_BASELINE, p_close, slide_px=12)

        out = canvas.resize((W, H), Image.LANCZOS)
        out.save(os.path.join(FRAMES_DIR, f"{frame_idx:04d}.png"), compress_level=3)

        if frame_idx % 40 == 0:
            print(f"[RENDER] {frame_idx:>4}/{TOTAL_FRAMES}  t={t:6.3f}s")

    with open(TIMELINE_PATH, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)

    print(f"[DONE] 共 {TOTAL_FRAMES} 帧 -> {FRAMES_DIR}")
    print(f"[DONE] 锚点解析 -> {TIMELINE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
