# vibe coding知识大赏视频制作

一支 106 秒、纯排版风格的 1920×1080 横屏短片 —— 主题是「延迟满足 vs 及时享乐」。全片没有实拍、没有 AI 插画，只靠文字、曲线、硬币、细线这类矢量排版元素，把每一句话钉在 BGM 的重拍上。

这个仓库不是成片素材包，而是一条**可重复运行的视频渲染流水线**：从 BGM 节拍分析、分镜排版、逐帧渲染、无损混音，到绝对时间轴拼接与自动验收，每一步都有脚本、有数据、有门禁。

成片：1920×1080 / 30 fps / 3184 帧 / 106.13 s / H.264 + AAC 48 kHz 立体声。

---

## 一分钟看懂技术路线

```
BGM ──► 节拍分析（librosa）──► downbeats.json
                                   │
分句表（文案 + 拍点 + 版式）────────┘
        │
        ▼
   逐帧渲染（Pillow 2× 超采样 → LANCZOS 降采样）
        │
        ▼
   分段无损混音（numpy / soundfile，48 kHz / 24 bit）
        │
        ▼
   绝对时间轴拼接（30 fps 全局网格 + 段首对齐 + 接缝裁帧）
        │
        ▼
   x264 编码 + 全片验收（时长 / 帧率 / 解码 / 卡点 / 响度）
```

---

## 1. 音乐分析：先把拍点钉死，再谈画面

BGM 是一首两段变速的 4/4 混剪：前段 **112.89 BPM**，后段 **106.50 BPM**，中间有 3.95 秒无稳定鼓点的断点。这意味着**不能**用一个「每小节秒数」线性外推整条时间轴——这也是整条流水线的起点。

- `scripts/01_inspect.py` → `23_final_plot.py`：librosa 起音检测、局部 tempo 拟合、重音打分、小节网格对齐；
- 输出 `work/bgm-beats.json`：47 个可用 downbeat，与真实起音的最大偏差 **8.9 ms**；
- 画面只认这份 JSON，**脚本里不写任何帧号**，改音乐/改段落只需要换拍点表。

## 2. 排版系统：先定约束，再写渲染器

| 维度 | 约定 |
|---|---|
| 画布 | 1920×1080，30 fps，安全区 x ∈ [252, 1668] |
| 网格 | 三列中心 480 / 960 / 1440；文字槽 306–452 |
| 字号 | 84（正文）/ 96 / 104（主题句）/ 168 / 220（单字重音） |
| 色彩 | 背景 `#0B0B0F`、暖金 `#E8B54B`、朱红 `#D1453B`、文字 `#EDEDED` |
| 字体 | Noto Sans SC 可变字重，Regular 400 / Black 900 |
| 图形 | 只用矢量：硬币、曲线、细线、箭头、时间刻度、图标格 |

所有文案集中为常量，逐字取自分句表；渲染器只负责「什么时候出现、怎么出现」。

## 3. 渲染：2× 超采样 + 完全确定性

- 每帧在 **3840×2160** 上绘制，再 LANCZOS 降采样到 1920×1080 —— 细线、小字号边缘不糊；
- 无随机数、无时间戳、无外部状态：同一份代码 + 同一份拍点表 = 同一帧；
- 单段渲染器 `render_seg2.py` / `render_seg3.py` / `render_seg4.py` / `render_seg5.py`，共用 `render_pilot.py`（版式常量）与 `render_tail_common.py`（图层、墨迹包围盒、计数器等）；
- `--preview` 只出样张，`--pure` 关闭插画贴图，最终版全片为纯排版。

## 4. 音频：分段无损混音，整片只编码一次

- `build_audio*.py` 按拍点裁剪 BGM、对位音效、做 ducking 与尾部静音，输出 48 kHz / 24 bit PCM；
- 拼接阶段**不拼接各段 AAC**，而是把五条无损混音按绝对时间写进一条 106.12 s 母带，段长取整造成的 ≤13 ms 缺口用前后样本线性插值补平；
- 全片只做一次 AAC 编码，避免接缝处的空隙与爆音。

## 5. 拼接：30 fps 全局网格，而不是 concat

`assemble_full.py` 不做简单拼接，而是：

1. 按 `k/30` 逐帧判断该时刻属于哪一段，重建整片帧序列（硬链接，不复制）；
2. 段首按「拍点所在帧」放置，跳过入场动画的空白首帧，消除「停住 → 空一下 → 再入场」的双跳；
3. 段尾多余的静止帧被下一段提前入场吃掉，总长仍锁在 106.1333 s；
4. 音频母带按绝对时间写入，与画面共用同一套时间基准。

## 6. 质量门禁：三道，全部自动

| 门禁 | 脚本 | 判据 |
|---|---|---|
| 锚点预检 | `check_seg2_anchors.py` … `check_seg5_anchors.py` | 版式几何、文字槽留白、安全区、文案逐字比对、红块退场时序 |
| 卡点校验 | `validate_beats.py` | 帧差 25% 阈值找变化起点，与 downbeat 比对 ≤2 帧；同时检测「多余变化段」 |
| 全片验收 | ffmpeg + 帧差抽检 | 时长 / 分辨率 / 帧率 / 声道 / 全片解码 / 卡点 / LUFS / 真峰值 |

本片实测结果：

- 46 个画面变化点 **46/46 命中重拍，最大偏差 1 帧（33 ms）**；
- 综合响度 **−12.75 LUFS**，真峰值 **−0.96 dBTP**，LRA 2.70；
- 全片解码零报错，接缝前后无 diff=0 的空帧。

## 7. 复现

```powershell
# 1) 环境（Python 3.12 + uv）
uv venv .venv
uv pip install numpy pillow soundfile librosa

# 2) 需要自备 assets/bgm.mp3（第三方版权曲目，未随仓库分发）

# 3) 渲染某一段
.venv\Scripts\python.exe scripts\render_seg4.py

# 4) 卡点校验
.venv\Scripts\python.exe scripts\validate_beats.py --frames build\frames_seg4 --fps 30 `
  --beats work\_val-beats-seg4.json --start 0 --end 39.5 --report work\beat-check-seg4.json

# 5) 拼接母版并编码（tools/ 下放 ffmpeg.exe）
.venv\Scripts\python.exe scripts\assemble_full.py
tools\ffmpeg.exe -y -framerate 30 -i build\frames_full\%04d.png -i build\full-master.wav `
  -c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p `
  -c:a aac -b:a 192k -shortest -movflags +faststart outputs\vcmov-full-v2.mp4
```

> `scripts/01–23` 的分析脚本使用相对路径，请在项目根目录运行；`build/`（中间帧）、`outputs/`（成片）、`tools/`（ffmpeg）不入库。

## 8. 目录

```
scripts/     BGM 分析、渲染器、混音、拼接、校验（47 个脚本）
work/        节拍表、校验报告、分析文档（全部为文本 JSON/Markdown）
assets/      字体、音效、成片所需素材（BGM 因版权未入库）
build/       逐帧 PNG、混音 wav、母带（gitignore，可重建）
outputs/     分段与整片 mp4（gitignore）
```

## 9. 素材与许可

| 素材 | 来源 | 许可 |
|---|---|---|
| 字体 Noto Sans SC | Google Fonts | SIL Open Font License 1.1 |
| 打击乐 / 拨弦 / 马林巴采样 | VSCO-2-CE | CC0 |
| 钟表 tick | OpenGameArt（clock-tick-0） | CC0 |
| 插画（历史版本，最终版未使用） | 本项目 AI 生成 | 自产，无第三方版权 |

## 10. 已知限制

- BGM 为第三方曲目，仓库不含音频文件；没有它无法完整复现成片。
- 渲染耗时以本机 CPU 为准，未做多进程/GPU 优化。
- 拍点表按这首 BGM 定制；换曲需要重跑第 1 步的分析链。
