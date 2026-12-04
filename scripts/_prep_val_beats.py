#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""临时：把各段拍点转成 validate_beats 可直接读的 {downbeats: 本地+1帧} 文件。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")

for name in ("seg4", "seg5"):
    src = os.path.join(WORK, f"bgm-beats-{name}.json")
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    out = os.path.join(WORK, f"_val-beats-{name}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"downbeats": data["downbeatsShiftedByOneFrame"]}, f, indent=2)
    print(f"[OK] {name}: {len(data['downbeatsShiftedByOneFrame'])} 拍 -> {out}")
