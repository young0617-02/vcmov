# 素材清单（试片 00–10.66s）

> 本清单记录试片所用全部外部素材的来源链接、许可与本地路径。
> 交付要求：音效必须可商用 CC0；字体随工程打包；BGM 由项目方提供。

## 1. 音效（全部 CC0 1.0 Universal）

采样库：**VSCO 2 Community Edition**
- 仓库：https://github.com/sgossner/VSCO-2-CE
- 许可：**CC0 1.0 Universal**（仓库根目录 `LICENSE` 明文声明，已核对）
- 用途映射：马林巴→数值增长/奖励；低音鼓→落点/代价；大提琴拨弦→结构建立

| 本地文件 | 用途 | 远程原始路径（raw.githubusercontent.com/sgossner/VSCO-2-CE/master/） |
|---|---|---|
| `sfx/marimba_C6.wav` | 马林巴 C6（亮音，备用） | `Percussion/Marimba/Marimba_hit_Outrigger_C6_loud_01.wav` |
| `sfx/marimba_G4.wav` | 马林巴 G4（4.283s「奖励」） | `Percussion/Marimba/Marimba_hit_Outrigger_G4_loud_01.wav` |
| `sfx/bassdrum_fff.wav` | 低音鼓强击（2.157s 落点音，主音） | `VSCO 1 Percussion/drums/bass/bdrum_fff_1.wav` |
| `sfx/bassdrum_muted.wav` | 低音鼓闷击（6.408s「代价」） | `VSCO 1 Percussion/drums/bass/bdrum_muted_ff_1.wav` |
| `sfx/bassdrum_hit.wav` | 低音鼓实击（备用，未使用） | `Percussion/BDrumNewhit_v1_rr1_Sum.wav` |
| `sfx/pizz_cello_C3.wav` | 大提琴拨弦 C3（结构建立） | `Strings/Cello Section/pizzT/pizzT_C3_v1_RR1.wav` |
| `sfx/pizz_cello_D4.wav` | 大提琴拨弦 D4（结构建立） | `Strings/Cello Section/pizzT/pizzT_D4_v1_RR1.wav` |
| `sfx/piano_A3.wav` | 立式钢琴 A3 单音（54.45s 间奏落点，叠 2.8s 合成混响长尾；DROP2/尾段落点未新增其他音色） | `Keys/Upright Piano/Player_dyn2_rr1_018.wav` |

> 钢琴采样说明：同一 VSCO 2 CE 仓库，CC0 1.0；该文件夹由 **Simon Dalzell / Ivy Audio** 录制并捐入 VSCO 2 CE，`Player_dyn2_rr1_018.wav` 对应键位 57（A3）、力度层 dyn2、round-robin 1，原始 21.71s / 44.1kHz。

补充素材（VSCO 不含钟表音）：

| 本地文件 | 用途 | 来源 | 许可 |
|---|---|---|---|
| `sfx/clock_tick.ogg` | 钟表 tick（时间流逝） | https://opengameart.org/content/clock-tick-0 （文件 `Timetick_0.ogg`） | **CC0**（页面许可标注 CC0，已核对） |

下载脚本：`scripts/fetch_sfx.py`（可复现；已存在的文件会跳过）。

## 2. 字体

| 本地文件 | 字体 | 许可 | 来源 |
|---|---|---|---|
| `fonts/NotoSansSC-VF.ttf` | Noto Sans SC（可变字重，渲染使用 Regular=400 / Black=900 两个实例） | **SIL Open Font License 1.1**（可商用、可随工程分发） | Google Fonts – Noto Sans SC；本机取自 `C:\Windows\Fonts\NotoSansSC-VF.ttf`，已复制进工程，渲染只读取工程内文件，保证跨机一致 |

渲染时通过 FreeType 变体轴切换字重（`set_variation_by_name("Regular" / "Black")`），不依赖系统已安装字体。

## 3. 音乐

| 本地文件 | 说明 |
|---|---|
| `bgm.mp3` | 项目方提供的 BGM：`DJ利群先生 - 开智小曲(vibe知识大赏BGM).mp3`，320kbps / 44.1kHz / 立体声 / 106.123s。本项目仅截取 0–10.67s 作为音床，未做二次分发。重拍数据见 `work/bgm-beats.json` |

## 4. 插画（仅 v2 使用）

v2 插画带的 6 张 AI 生成插画及其来源、prompt 要点、后处理参数与许可，见同目录 **`ill-manifest.md`**。
