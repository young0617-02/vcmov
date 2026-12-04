#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""临时探针：量各段代表帧的画面内容上下留白（非背景像素的 bbox）。"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BG = np.array([11, 11, 15], dtype=np.int16)

CASES = [
    ("seg1 总览", "build/frames/0319.png"),
    ("seg2 末", "build/frames_seg2_pure/0190.png"),
    ("seg3 文字卡", "build/frames_seg3_pure/0300.png"),
    ("seg3 图文卡", "build/frames_seg3_pure/0500.png"),
    ("seg4 文字卡", "build/frames_seg4/0200.png"),
    ("seg4 图标卡", "build/frames_seg4/1100.png"),
    ("seg5 首句", "build/frames_seg5/0020.png"),
    ("seg5 主题句", "build/frames_seg5/0340.png"),
]

for name, rel in CASES:
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        print(f"{name:<12} 缺失 {rel}")
        continue
    a = np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)
    diff = np.abs(a - BG).sum(axis=2)
    ys, xs = np.where(diff > 12)
    if len(ys) == 0:
        print(f"{name:<12} 全黑")
        continue
    print(f"{name:<12} 上 {ys.min():>3}  下 {1080 - 1 - ys.max():>3}  左 {xs.min():>3}  右 {1920 - 1 - xs.max():>3}")
