#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
尾段（drop2 / ending）共用排版工具
------------------------------------------------------------
只放两段共用、且与具体版面无关的东西：
  * rich_layer：把「同一基线上、不同字号/颜色」的片段合成为一个 RGBA 图层
    （用于「借」单字放大、「一」单字朱红、「更早」转金等）
  * paste_layer：遮罩揭示 + 位移动入（与 v1 同一套揭示手法），带整体透明度
  * value_strip / paste_counter：竖向数值带与遮罩滚动（0→12、300→18,000→20,000 共用）
  * draw_arrow_down / polyline_partial：线条生长（箭头、曲线）
所有坐标仍为 1x 版面坐标，内部按超采样放大。
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from render_pilot import (  # noqa: F401
    BG, FPS, GOLD, GUIDE, H, RED, SUPERSAMPLE, SW, SH, TEXT, W,
    ease_out_cubic, load_font, make_text_layer,
)

SS = SUPERSAMPLE
_FONT_CACHE: dict[tuple[int, int], object] = {}


def font(size: int, weight: int = 900):
    """按 (字号, 字重) 缓存字体，避免逐帧读字体文件。"""
    key = (size, weight)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = load_font(size, weight)
    return _FONT_CACHE[key]


def dim(color, k: float):
    return tuple(int(round(c * k)) for c in color)


def mixc(a, b, t: float):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def text_width(s: str, size: int, weight: int = 900) -> float:
    """片段宽度（1x 版面 px）。"""
    return float(font(size, weight).getlength(s)) / SS


def rich_layer(segments: list[tuple]) -> tuple[Image.Image, int]:
    """把若干 (文本, 字号, 字重, 颜色, 基线偏移px) 排在同一基线上，合成一个 RGBA 图层。

    返回 (图层, 基线在图层内的 y)。图层左侧不留边（x=0 即首字墨迹起点附近），
    由 paste_layer 按版面坐标定位。
    """
    pad = 6 * SS
    fonts = [(font(s[1], s[2]), s) for s in segments]
    ascent = max(f.getmetrics()[0] for f, _ in fonts)
    descent = max(f.getmetrics()[1] for f, _ in fonts)
    widths = [float(f.getlength(s[0])) for f, s in fonts]
    w = int(math.ceil(sum(widths))) + pad * 2
    h = ascent + descent + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base = pad + ascent
    x = pad
    for (f, s), wd in zip(fonts, widths):
        dy = float(s[4]) * SS if len(s) > 4 else 0.0
        d.text((x, base + dy), s[0], font=f, fill=tuple(s[3]) + (255,), anchor="ls")
        x += wd
    return img, base


def ink_bbox(layer: Image.Image, base: int) -> tuple[float, float]:
    """图层墨迹上下缘（相对基线，1x）。"""
    bb = layer.getchannel("A").getbbox()
    if bb is None:
        return 0.0, 0.0
    return (bb[1] - base) / SS, (bb[3] - base) / SS


def paste_layer(canvas: Image.Image, layer: Image.Image, base: int, x_1x: float,
                baseline_1x: float, p: float = 1.0, alpha: float = 1.0,
                slide_px: float = 16.0, anchor: str = "l") -> None:
    """遮罩揭示（自下而上展开）+ 位移动入；p=1 时为静止完整显示。"""
    if p <= 0 or alpha <= 0:
        return
    ep = ease_out_cubic(p)
    w, h = layer.size
    a = layer.getchannel("A")
    bb = a.getbbox()
    if bb is None:
        return
    band = bb[3] - (bb[3] - bb[1]) * ep
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rectangle([0, band, w, bb[3]], fill=255)
    combined = ImageChops.multiply(a, mask)
    if alpha < 1.0:
        lut = [int(round(v * alpha)) for v in range(256)]
        combined = combined.point(lut)
    x = x_1x * SS - (w / 2.0 if anchor == "c" else 0.0)
    top = baseline_1x * SS - base + slide_px * SS * (1.0 - ep)
    canvas.paste(layer, (int(round(x)), int(round(top))), combined)


def value_strip(values: list[str], size: int, weight: int, color) -> dict:
    """把若干数值竖排成一条带，供遮罩窗口滚动；每行在格内水平居中。"""
    f = font(size, weight)
    asc, desc = f.getmetrics()
    cell_h = asc + desc
    pad = 4 * SS
    cell_w = int(math.ceil(max(float(f.getlength(v)) for v in values))) + pad * 2
    strip = Image.new("RGBA", (cell_w, cell_h * len(values)), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    for i, v in enumerate(values):
        d.text(((cell_w - float(f.getlength(v))) / 2.0, i * cell_h + asc), v,
               font=f, fill=tuple(color) + (255,), anchor="ls")
    return {"strip": strip, "cell_w": cell_w, "cell_h": cell_h, "asc": asc,
            "n": len(values), "size": size}


def paste_counter(canvas: Image.Image, vs: dict, x_1x: float, baseline_1x: float,
                  progress: float, alpha: float = 1.0, anchor: str = "c",
                  snap: bool = False) -> None:
    """数值带滚动：窗口固定在基线上，带向上滑（读数由小到大）。

    snap=True 时按整格跳（像数数，不出现半截数字）；连续滚动用于金额翻牌。
    """
    p = max(0.0, min(1.0, progress))
    if p <= 0:
        return
    n, cell_h = vs["n"], vs["cell_h"]
    k = int(round(p * (n - 1))) * cell_h if snap else int(round(p * (n - 1) * cell_h))
    k = max(0, min((n - 1) * cell_h, k))
    crop = vs["strip"].crop((0, k, vs["cell_w"], k + cell_h))
    if alpha < 1.0:
        a = crop.getchannel("A").point(lambda v: int(round(v * alpha)))
        crop.putalpha(a)
    x = x_1x * SS - (vs["cell_w"] / 2.0 if anchor == "c" else 0.0)
    canvas.paste(crop, (int(round(x)), int(round(baseline_1x * SS - vs["asc"]))), crop)


def polyline_partial(d: ImageDraw.ImageDraw, pts: list[tuple[float, float]], p: float,
                     color, width: float = 2.0) -> None:
    """折线生长（1x 坐标）。"""
    if p <= 0 or len(pts) < 2:
        return
    segs = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    remain = sum(segs) * ease_out_cubic(p)
    for (a, b), length in zip(zip(pts, pts[1:]), segs):
        if remain <= 0:
            break
        t = min(1.0, remain / length) if length > 0 else 1.0
        end = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        d.line([(a[0] * SS, a[1] * SS), (end[0] * SS, end[1] * SS)],
               fill=color, width=max(1, int(width * SS)))
        remain -= length


def draw_arrow_down(d: ImageDraw.ImageDraw, x: float, y0: float, y1: float, p: float,
                    color, width: float = 2.0, head: float = 12.0) -> None:
    """自上而下的箭头生长（y0→y1）。"""
    if p <= 0:
        return
    pe = ease_out_cubic(p)
    y = y0 + (y1 - y0) * pe
    d.line([(x * SS, y0 * SS), (x * SS, y * SS)], fill=color, width=max(1, int(width * SS)))
    if p > 0.8:
        hh = head * ((p - 0.8) / 0.2)
        d.polygon([(x * SS, y * SS), ((x - hh * 0.6) * SS, (y - hh) * SS),
                   ((x + hh * 0.6) * SS, (y - hh) * SS)], fill=color)


def soft_glow(size: tuple[int, int], color, cx: float, cy: float, rx: float, ry: float,
              strength: float = 1.0) -> Image.Image:
    """椭圆软光斑（用于「朱红从字后透出」）。返回 1x 尺寸的 RGB 图层。"""
    w, h = size
    ys = np.arange(h, dtype=np.float32)[:, None]
    xs = np.arange(w, dtype=np.float32)[None, :]
    r2 = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2
    a = np.clip(1.0 - r2, 0.0, 1.0) ** 1.6 * strength
    a = a * 255.0
    mask = Image.fromarray(a.astype(np.uint8), "L")
    layer = Image.new("RGB", (w, h), tuple(color))
    return layer, mask
