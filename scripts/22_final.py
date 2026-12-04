# -*- coding: utf-8 -*-
"""生成最终 bgm-beats.json 与小节表（markdown 片段）。"""
import json
import os

import numpy as np
import soundfile as sf

AUDIO = r"assets\bgm.mp3"
OUT_DIR = r"work"

info = sf.info(AUDIO)
size = os.path.getsize(AUDIO)
dur = info.duration
bitrate = size * 8 / dur / 1000

y, sr = sf.read(AUDIO, always_2d=True)
peak = float(np.max(np.abs(y)))
nclip = int(np.sum(np.abs(y) > 1.0))

T_A, PH_A = 0.531472, 0.5622
T_B, PH_B = 0.563367, 58.4006
END = 106.12

beats_a = [PH_A + k * T_A for k in range(0, 102)]          # 0.562 .. 54.241
beats_b = [PH_B + k * T_B for k in range(0, 85)]           # 58.401 .. 105.723
down_a = [PH_A + k * T_A for k in range(3, 102, 4)]        # k%4==3
down_b = [PH_B + k * T_B for k in range(0, 85, 4)]         # k%4==0

r3 = lambda xs: [round(x, 3) for x in xs]

data = {
    "source": {
        "fileName": os.path.basename(AUDIO),
        "format": "MP3",
        "durationSec": round(dur, 3),
        "sampleRate": info.samplerate,
        "channels": info.channels,
        "bitrateKbps": round(bitrate),
        "peak": round(peak, 4),
        "clippedSamples": nclip,
        "silenceLeadInSec": 0.11,
    },
    "rhythm": {
        "timeSignature": "4/4",
        "bpm": 112.89,
        "beatSec": 0.531,
        "barSec": 2.126,
        "tempoChanges": [
            {"fromSec": 0.0, "toSec": 54.45, "bpm": 112.89, "beatSec": 0.531472,
             "barSec": 2.125888, "gridOriginSec": 0.0307},
            {"fromSec": 58.40, "toSec": 106.12, "bpm": 106.5, "beatSec": 0.563367,
             "barSec": 2.253468, "gridOriginSec": 58.4006},
        ],
        "transitionNote": "54.45-58.40s 为变速间奏：速度已切到约 106.5，但鼓点被滤波/抽空，重拍不可靠，不输出该区间的 downbeat。",
        "firstAudibleDownbeatSec": 2.157,
        "gridOriginNote": "0.0307s 处为 A 段网格的理论小节线，但文件开头 0-0.11s 为静音，故 downbeats 从 2.157s 开始。",
    },
    "beats": r3(beats_a + beats_b),
    "downbeats": r3(down_a + down_b),
    "beatsBySection": {"A": r3(beats_a), "B": r3(beats_b)},
    "downbeatsBySection": {"A": r3(down_a), "B": r3(down_b)},
    "sections": [
        {"id": "intro", "nameZh": "前奏", "startSec": 0.0, "endSec": 10.66,
         "bpm": 112.89, "note": "0-2.16s 为弱起（pickup），无完整小节；10.66 起镲片被滤掉"},
        {"id": "build", "nameZh": "推进（滤波 buildup）", "startSec": 10.66, "endSec": 17.04,
         "bpm": 112.89, "note": "高频镲片消失，能量收敛，末尾两拍进入 drop"},
        {"id": "drop1", "nameZh": "高潮 1（drop）", "startSec": 17.04, "endSec": 54.45,
         "bpm": 112.89, "note": "51.05 起滤波扫频收尾，54.24 最后一拍后抽空"},
        {"id": "break", "nameZh": "变速间奏/断点", "startSec": 54.45, "endSec": 58.40,
         "bpm": 106.5, "note": "鼓点抽空，仅留滤波 pad 与稀疏冲击；速度过渡区，无可靠重拍"},
        {"id": "drop2", "nameZh": "高潮 2（drop）", "startSec": 58.40, "endSec": 94.46,
         "bpm": 106.5, "note": "58.40 满能量重新进入，16 拍和弦循环"},
        {"id": "outro", "nameZh": "尾段/收尾", "startSec": 94.46, "endSec": 106.12,
         "bpm": 106.5, "note": "新乐句，能量略降；106.12s 硬切结束（无淡出）"},
    ],
    "anomalies": [
        {"type": "leading_silence", "startSec": 0.0, "endSec": 0.11, "note": "编码/文件头部静音，首个声音约 0.11s"},
        {"type": "tempo_change", "atSec": 54.45, "note": "112.89 -> 106.50 BPM（约 -5.7%），伴随 3.95s 抽空间奏"},
        {"type": "breakdown", "startSec": 54.45, "endSec": 58.40, "note": "鼓组消失，仅剩滤波 pad/氛围，重拍不可测"},
        {"type": "abrupt_end", "atSec": 106.12, "note": "末尾无淡出，直接切断"},
        {"type": "mild_clipping", "note": f"峰值 {peak:.3f}，{nclip} 个样本 >1.0（解码过冲级别，非持续削波）"},
    ],
    "verification": {
        "downbeatOnsetCoverage": {"A": "25/25 (±40ms 内有起音)", "B": "22/22 (±40ms 内有起音)"},
        "onsetOffsetMs": {"A": {"median": 1.7, "maxAbs": 8.9}, "B": {"median": 0.8, "maxAbs": 8.2}},
        "phaseEvidence": {
            "A": "kick 能量峰值在拍 1、clap 能量峰值在拍 3；和弦循环起点 17.04s 与 drop 对齐",
            "B": "kick 能量峰值在拍 1、clap 能量峰值在拍 3；和弦循环起点 58.40s 与 drop 对齐",
        },
        "confidence": "high",
        "method": "librosa 起音包络 + 恒定速度网格拟合（相位锁定回归）+ 分频段能量/和弦变化交叉验证",
    },
}
json.dump(data, open(os.path.join(OUT_DIR, "bgm-beats.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# 小节表
lines = []
for i, t in enumerate(down_a, 1):
    lines.append(f"| {i} | {t:.2f} | A（112.9 BPM） |")
for i, t in enumerate(down_b, 1):
    lines.append(f"| {len(down_a)+i} | {t:.2f} | B（106.5 BPM） |")
open(os.path.join(OUT_DIR, "_bar_table.md"), "w", encoding="utf-8").write("\n".join(lines))
print("downbeats:", len(down_a), "+", len(down_b), "=", len(down_a) + len(down_b))
print("beats:", len(beats_a), "+", len(beats_b))
print("first/last A:", round(down_a[0], 3), round(down_a[-1], 3))
print("first/last B:", round(down_b[0], 3), round(down_b[-1], 3))
print("bar spacing:", 4 * T_A, 4 * T_B)
print("bitrate", round(bitrate), "peak", peak, "nclip", nclip)
print("\n".join(lines[:5]))
