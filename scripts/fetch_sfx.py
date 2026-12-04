#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
下载试片所需的 CC0 真实乐器采样（VSCO 2 Community Edition, CC0 1.0）。
------------------------------------------------------------
来源仓库：https://github.com/sgossner/VSCO-2-CE
许可：CC0 1.0 Universal（仓库根目录 LICENSE 文件明确声明）
按需求“按动作类型固定音色”只取必要的最小集：
  - 数值增长/奖励  -> 马林巴单音（Marimba）
  - 下坠/代价      -> 低音鼓闷击（bass drum, muted）
  - 结构建立       -> 大提琴拨弦（pizzicato）
时间流逝的钟表 tick 由 fetch_clock_tick 单独补充。

用法：python fetch_sfx.py
"""
from __future__ import annotations

import os
import sys
import urllib.parse
import urllib.request

REPO_RAW = "https://raw.githubusercontent.com/sgossner/VSCO-2-CE/master/"
SFX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sfx")

# OpenGameArt CC0 补充素材（VSCO 不含钟表）
# 页面：https://opengameart.org/content/clock-tick-0  许可：CC0
OGA_ITEMS = [
    ("clock_tick.ogg", "https://opengameart.org/sites/default/files/Timetick_0.ogg", "钟表 tick / 时间流逝"),
]

# (本地文件名, 仓库内路径, 用途说明)
ITEMS = [
    ("marimba_C6.wav", "Percussion/Marimba/Marimba_hit_Outrigger_C6_loud_01.wav", "马林巴 C6 亮音 / 数值增长、奖励"),
    ("marimba_G4.wav", "Percussion/Marimba/Marimba_hit_Outrigger_G4_loud_01.wav", "马林巴 G4 中音 / 数值增长"),
    ("bassdrum_muted.wav", "VSCO 1 Percussion/drums/bass/bdrum_muted_ff_1.wav", "低音鼓闷击 / 代价、下坠"),
    ("bassdrum_hit.wav", "Percussion/BDrumNewhit_v1_rr1_Sum.wav", "低音鼓实击 / 首个重拍落点"),
    ("bassdrum_fff.wav", "VSCO 1 Percussion/drums/bass/bdrum_fff_1.wav", "低音鼓强击 fff / 首个重拍落点（主音）"),
    ("pizz_cello_C3.wav", "Strings/Cello Section/pizzT/pizzT_C3_v1_RR1.wav", "大提琴拨弦 C3 / 结构建立"),
    ("pizz_cello_D4.wav", "Strings/Cello Section/pizzT/pizzT_D4_v1_RR1.wav", "大提琴拨弦 D4 / 结构建立"),
    # 立式钢琴 A3（key 57，notation 018）：间奏的单音，接长尾混响
    ("piano_A3.wav", "Keys/Upright Piano/Player_dyn2_rr1_018.wav",
     "立式钢琴 A3 单音 / 间奏落点（VSCO 2 CE，采样 Simon Dalzell / Ivy Audio）"),
]


def download(remote_path: str, local_name: str) -> None:
    dst = os.path.join(SFX_DIR, local_name)
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        print(f"[SKIP] 已存在 {local_name} ({os.path.getsize(dst)} B)")
        return
    url = REPO_RAW + urllib.parse.quote(remote_path)
    print(f"[GET ] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = resp.read()
    with open(dst, "wb") as f:
        f.write(data)
    print(f"[OK  ] {local_name}  {len(data)} B")


def download_url(url: str, local_name: str) -> None:
    """按完整 URL 下载（用于 OpenGameArt 直链）。"""
    dst = os.path.join(SFX_DIR, local_name)
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        print(f"[SKIP] 已存在 {local_name} ({os.path.getsize(dst)} B)")
        return
    print(f"[GET ] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = resp.read()
    with open(dst, "wb") as f:
        f.write(data)
    print(f"[OK  ] {local_name}  {len(data)} B")


def main() -> int:
    os.makedirs(SFX_DIR, exist_ok=True)
    for name, path, desc in ITEMS:
        try:
            download(path, name)
        except Exception as e:  # 单个失败不阻断其余
            print(f"[FAIL] {name}: {type(e).__name__} {e}")
    for name, url, desc in OGA_ITEMS:
        try:
            download_url(url, name)
        except Exception as e:
            print(f"[FAIL] {name}: {type(e).__name__} {e}")
    print("\n完成。目录：", SFX_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
