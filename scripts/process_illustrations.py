#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
插画后处理：AI 生成原图 -> 双色丝网印质感贴图（v2 插画带用）
------------------------------------------------------------
输入：assets/ill/raw/*.jpg（1920×1920，白墨+纯黑底，右下角带"AI生成"水印）
输出：assets/ill/<name>.png（480×480 RGB，正好对应 2x 画布上的 240px 显示尺寸）

处理链：
  1. 灰度化，然后在"水印安全区"内按**真实墨迹包围盒**重新取正方形并加 8% 留白，
     让 6 张图的视觉重量一致（原始构图大小差异很大）。
     右下角"AI生成"水印亮度最高约 0.26，后续黑场阈值 0.30 会把它整体压成 0，
     因此裁切只负责构图，不负责擦水印。
  2. 墨量曲线：亮度 -> alpha，黑场 0.30 / 白场 0.74 + smoothstep，
     把灰阶边缘收成丝网印的硬边，同时保留足够墨量让细线不断。
  3. 纸纹噪点：低频纸浆纹理调制墨量密度（局部少墨）+ 高频颗粒，
     底色 #0B0B0F 上加极轻的颗粒，保证多张图并排是同一套语言。

用法：
  python process_illustrations.py
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "assets", "ill", "raw")
OUT_DIR = os.path.join(ROOT, "assets", "ill")

# 近黑底与两种墨色（与 render_pilot 保持一致）
BG = (11, 11, 15)          # #0B0B0F
GOLD = (232, 181, 75)      # #E8B54B 上带：延迟
RED = (209, 69, 59)        # #D1453B 下带：即时

TILE = 480                 # 输出边长（2x 画布上的 240px）
SAFE_INSET = 0.12          # 相对原图的裁切内缩：避开右下角水印
ART_THRESHOLD = 150        # 判定"真实墨迹"的灰度阈值
MARGIN_RATIO = 0.08        # 墨迹包围盒外的留白比例（按正方形边长）
BLACK_POINT = 0.30
WHITE_POINT = 0.74

# (文件名, 所属带, 墨色, 噪点种子)
SPECS = [
    ("delay_rings", "top", GOLD, 1101),
    ("delay_wheat", "top", GOLD, 1102),
    ("delay_compound", "top", GOLD, 1103),
    ("instant_takeout", "bottom", RED, 2201),
    ("instant_phone", "bottom", RED, 2202),
    ("instant_bottle", "bottom", RED, 2203),
]


def square_art_crop(gray: np.ndarray) -> Image.Image:
    """在安全区内按墨迹包围盒取正方形（含留白），返回 RGB 图（未做墨色化）。"""
    h, w = gray.shape
    x0, y0 = int(w * SAFE_INSET), int(h * SAFE_INSET)
    x1, y1 = int(w * (1 - SAFE_INSET)), int(h * (1 - SAFE_INSET))
    safe = gray[y0:y1, x0:x1]

    ys, xs = np.nonzero(safe > ART_THRESHOLD)
    if len(xs) == 0:
        raise ValueError("安全区内没有检测到墨迹")
    bx0, bx1 = xs.min(), xs.max()
    by0, by1 = ys.min(), ys.max()
    cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
    side = max(bx1 - bx0, by1 - by0) * (1 + 2 * MARGIN_RATIO)
    half = side / 2.0

    # 正方形可能越界：先平移中心，再在不越界的前提下夹紧
    sh, sw = safe.shape
    cx = min(max(cx, half), sw - half)
    cy = min(max(cy, half), sh - half)

    box = (int(round(cx - half)), int(round(cy - half)),
           int(round(cx + half)), int(round(cy + half)))
    crop = Image.fromarray(safe).crop(box)
    return crop.convert("RGB")


def ink_alpha(rgb: Image.Image, rng: np.random.Generator) -> np.ndarray:
    """RGB -> 墨量 alpha（0..1），并叠纸纹造成的密度起伏。"""
    g = np.asarray(rgb.convert("L").resize((TILE, TILE), Image.LANCZOS), dtype=np.float32) / 255.0
    a = np.clip((g - BLACK_POINT) / (WHITE_POINT - BLACK_POINT), 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)          # smoothstep：边缘收紧成硬边

    # 低频纸浆纹理（先在 48×48 上生成再放大，模拟纸张的不均匀吸墨）
    coarse = rng.normal(0.0, 1.0, (48, 48)).astype(np.float32)
    coarse = np.asarray(
        Image.fromarray(((coarse - coarse.min()) / (np.ptp(coarse) + 1e-6) * 255).astype(np.uint8))
        .resize((TILE, TILE), Image.BICUBIC), dtype=np.float32) / 255.0
    # 高频颗粒
    fine = rng.normal(0.0, 1.0, (TILE, TILE)).astype(np.float32)
    fine = np.clip(fine * 0.5 + 0.5, 0.0, 1.0)

    # 墨量起伏：局部 94%~100%，细颗粒再抖动 ±2%（过重会像压缩噪点，不像纸纹）
    a = a * (0.94 + 0.06 * coarse) * (0.98 + 0.02 * fine)
    return np.clip(a, 0.0, 1.0), coarse, fine


def render_tile(name: str, color: tuple[int, int, int], seed: int) -> Image.Image:
    raw = Image.open(os.path.join(RAW_DIR, name + ".jpg")).convert("L")
    gray = np.asarray(raw, dtype=np.uint8)
    rng = np.random.default_rng(seed)

    rgb = square_art_crop(gray)
    a, coarse, fine = ink_alpha(rgb, rng)

    # 底色：近黑 + 极轻颗粒（幅度控制在肉眼几乎不可察觉，避免贴图边界露馅）
    bg_grain = (coarse - 0.5) * 2.0 * 1.2 + (fine - 0.5) * 0.5
    out = np.zeros((TILE, TILE, 3), dtype=np.float32)
    for c in range(3):
        out[..., c] = BG[c] + bg_grain
    ink = np.array(color, dtype=np.float32)
    out = out * (1.0 - a[..., None]) + ink * a[..., None]
    out = np.clip(out, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, band, color, seed in SPECS:
        tile = render_tile(name, color, seed)
        dst = os.path.join(OUT_DIR, name + ".png")
        tile.save(dst, compress_level=6)
        # 统计墨量占比，便于确认细线图没有被压没
        arr = np.asarray(tile).astype(np.int16)
        ink_mask = (np.abs(arr - np.array(color)).sum(axis=2) < 40)
        print(f"[ILL] {name:18s} band={band:6s} 墨量占比 {ink_mask.mean() * 100:5.1f}%  -> {dst}")
    print(f"[DONE] 共 {len(SPECS)} 张 -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
