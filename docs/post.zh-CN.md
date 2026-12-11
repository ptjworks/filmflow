# 用 filmflow 做后期

本指南按问题组织。每一节写明症状、解决它的命令、关键选项、一个简短示例、报告里要看什么，以及一条注意事项。全部选项见 [命令行参考](cli.md#post-production-commands)（英文）。agent 可以按 [filmflow-production skill](../skills/filmflow-production/SKILL.md)（英文）走同一张对照表。

## 开始之前

- **安装。** 音频命令、`colour match`、`colour apply`、`frames dupes`、`animatic` 和 `boards` 用基础安装就能运行。其余 `frames` 命令、`colour lut` 和 `still` 需要可选附加包 `[post]` 里的 SciPy 和 OpenCV：按 [README](../README.zh-CN.md#安装) 的方法带上它安装 filmflow，或在源码目录里用 `pip install -e ".[post]"`。需要附加包的命令缺少它时会说明原因并停止。
- **输出。** 每个命令只读取你指定的文件，写入 `--out`。不加 `--force` 时，只要输出文件或它的报告已存在，命令就拒绝运行；即使加了 `--force`，也绝不覆盖输入文件，哪怕路径只是大小写不同或经由硬链接指向同一个文件。
- **报告。** 每个输出旁边都会写一个 `<out>.json`，包含 `inputs`、`parameters`、`measurements` 和 `warnings`。先看警告，再看本指南指出的测量值。
- **不花钱。** 后期命令从不联系服务商。只有 `animatic` 和 `boards` 读取项目（`filmflow.yaml` 和 `manifest.yaml`）；其他命令可以处理任何文件。
- **视频。** 输入必须是 BT.709 色彩的 SDR（sRGB 传递函数或未标记的也可以）；HDR 和 BT.2020 片段会被拒绝。输出视频的命令还要求恒定帧率（最后一帧停留过长也算可变帧率），并且不带旋转元数据。这类片段请先转换。10 bit 的 SDR 可以使用。输出重新编码为 8 bit H.264，带 BT.709 色彩标记；音轨直接复制。帧号从 0 开始计数。
- **静帧。** 保留 alpha 通道，并应用 EXIF 方向。每通道超过 8 bit 的图片会被拒绝。

## 配音和口型对不上

**症状。** 录制或合成的配音相对画面里的嘴型开始得太早或太晚。

**命令。** `filmflow audio align` 把每个短句放到你在 take 里标出的说话位置。`filmflow audio lipsync` 在固定的脸部框里自己找出张嘴的时刻。之后用 `filmflow audio verify` 把成片里的对白和原始配音逐样本核对。

**关键选项。**
- `--voice` 配音文件；`--phrase START END` 配音里的一段，切点要落在停顿里（按顺序重复）。
- `align`：`--take` 画面文件，`--take-cue START END` 每个短句在 take 里说出的位置（按短句顺序重复）。
- `lipsync`：`--face-box X Y WIDTH HEIGHT` 以视频像素为单位，`--near SECONDS` 在多检测到的张嘴中选择。
- `verify`：`--render` 对白单独成轨的成片，`--placements` 来自 `align` 或 `lipsync` 的报告，`--protected START END` 标出不能被切开的词。

**示例。**

```bash
filmflow audio align --voice vo.wav --phrase 0.0 1.5 --phrase 2.0 3.5 \
  --take SH010.mp4 --take-cue 0.2 1.7 --take-cue 2.2 3.7 --out SH010_vo.wav
filmflow audio verify --render SH010_final.mp4 --voice vo.wav \
  --placements SH010_vo.wav.json --out SH010_verify.json
```

**检查。** `align` 或 `lipsync` 报告里每个短句的 `measurements.placements[].onset_error_ms` 和 `release_error_ms`；偏离目标超过 `--onset-tolerance` 的短句会有警告。`verify` 报告里看 `measurements.passed`；核对不通过时 `verify` 的退出状态为 1。

**注意。** 配音按整段移动，从不变速拉伸。放不下的短句，要改剪辑或改台词；如果报错说切点处有可听见的样本，说明某段的边缘没有落在停顿里。

`audio measure` 报告一段录音的说话区间、最长内部停顿、音高和电平，便于选择切点。`audio pitch` 用来有意地改变一段发声，例如用 `--length` 拖长一个词的尾音。它不是用来把台词塞进空隙的：要让台词放得下，请重剪画面或缩短台词。

## 剪辑下面的音乐和音效

**症状。** 需要在定剪的画面下铺音乐和音效，对白出现时音乐压低，整体响度一致。

**命令。** `filmflow audio mix` 按 YAML 提示表铺放各条素材，在对白下压低音乐（ducking），统一响度，写出 WAV，也可以同时封装一条视频。

**关键选项。** `--cues` 提示表；`--cut` 画面文件，决定总时长；`--dialogue` 单独的对白分轨（不给则用剪辑自带的音频）；`--duck-db` 对白下音乐压低的量；`--target-lufs` 和 `--true-peak`；`--mux` 同时写出带新混音的视频。

**示例。**

```yaml
# cues.yaml：时间以剪辑中的秒为单位；文件路径相对于本文件
score:
  - {file: music.wav, at: 0.0, end: 28.5, fade_in: 1.0, fade_out: 2.0}
sfx:
  - {file: door.wav, at: 4.0, end: 5.0}
```

```bash
filmflow audio mix --cues cues.yaml --cut rough.mp4 --out mix.wav --mux rough_mix.mp4
```

**检查。** `measurements.output_lufs` 和 `output_true_peak_dbtp` 是否达到目标；`measurements.cues` 里每条素材落在哪里（以样本计）以及是否被压低。

**注意。** 音乐默认会被压低，音效默认不会；需要保持电平的音乐条目设 `duck: false`。相信数字之前先听一遍。`--mux` 不重新编码画面，直接复制，所以剪辑必须带 BT.709 标记：filmflow 自己的输出都带；其他文件请先用 `colour` 命令重新编码。

## 镜头之间颜色跳变

**症状。** 同一场戏的两个镜头接在一起时，亮度或色调明显跳变。

**命令。**
- `filmflow colour match` 把镜头和参考帧做对比，在 CIE Lab 空间里写出一份校正配方（YAML），或者加 `--apply` 直接应用。
- `filmflow colour apply` 应用一份配方或一个 `.cube` LUT。一份配方可以包含多条校正，每条可以限定帧范围，也可以限定在一个带羽化的椭圆里。
- `filmflow colour lut` 从两段内容相同的视频拟合一个 `.cube` LUT，例如颜色偏离了原片的重新渲染版或放大版。

**关键选项。** `match`：`--reference` 一张静帧或一段视频，`--reference-frame`，`--start` 和 `--stop` 指定要测量的源帧，`--chroma-scale` 限制色彩校正的幅度。`apply`：配方里的 `start`、`stop`、`strength`、`ellipse` 和 `feather` 字段。`lut`：`--reference`，`--reference-start` 用于帧配对。

**示例。**

```bash
filmflow colour match SH030.mp4 --reference SH020_last.png --out SH030_match.yaml
filmflow colour apply SH030.mp4 SH030_match.yaml --out SH030_graded.mp4
```

**检查。** `match`：`measurements.source_lab`、`reference_lab` 和拟合出的 `recipe`。`lut`：`training_rgb_mae_after` 应当比 `training_rgb_mae_before` 明显下降。

**注意。** 参考帧要来自同样的光线和场景；LUT 只对配对帧里出现过的颜色可靠，而且两段视频必须逐帧对齐。

## 卡顿和重复帧

**症状。** 运动中间有一帧重复，动作一顿。

**命令。** `filmflow frames dupes` 把相邻的近乎相同的帧列进 CSV。`filmflow frames repair` 用光流插出的帧替换孤立的重复帧。

**关键选项。** `--mean-limit` 和 `--peak-limit` 决定什么算重复；`repair` 用 `--motion-min` 和 `--motion-max` 跳过定格和剪切点。

**示例。**

```bash
filmflow frames dupes SH020.mp4 --out SH020_dupes.csv
filmflow frames repair SH020.mp4 --out SH020_fixed.mp4
```

**检查。** `dupes`：`measurements.frame_indices`。`repair`：`measurements.repaired_indices`，然后逐帧查看这些帧。

**注意。** 只替换运动中间孤立的重复帧；有意的定格或连续多帧重复保持原样。请对有运动的镜头逐条 take 运行 `dupes`：静止或极慢的素材里大多数帧都会算重复，它会为此给出警告。

## 固定机位镜头在晃

**症状。** 本应静止的镜头在缓慢漂移、"呼吸"或抖动。

**命令。** `filmflow frames stabilize` 利用不动的特征点，把每一帧锁定到一张参考帧上。

**关键选项。** `--box X Y W H` 或 `--mask IMAGE` 选择静止区域（布景、墙面、地平线），把运动的人排除在外；`--reference-frame`；`--smooth` 用相邻帧的窗口填补配准失败的帧（测量到的帧保持精确锁定）。

**示例。**

```bash
filmflow frames stabilize SH010.mp4 --box 0 0 1920 420 --out SH010_locked.mp4
```

**检查。** `measurements.registered_frames` 和 `frames` 的对比，以及 `fallback_frames`：无法配准、改用相邻帧插值校正的帧。会有一条警告说明数量。

**注意。** 稳定会移动画面，并用镜像填补露出的边缘，所以要检查边缘；如果静止区域里有运动，画面会"游动"。

## 链式镜头的剪切点构图跳动或有明显接缝

**症状。** 一条 take 的构图和它应当匹配的镜头不一致，或者连续动作中间的剪切点在位置或亮度上跳了一下。

**命令。**
- `filmflow frames align` 把一条 take 移到另一条 take 的构图上。它拟合一个随时间平滑变化的相似变换（平移、缩放、旋转），并选出数据所支持的最简单的时间模型。
- `filmflow frames seam` 在剪切点两侧各若干帧内，抹平剩余的运动和颜色台阶。

**关键选项。** `align`：`--reference`，`--reference-start` 用于帧配对，`--max-order` 决定拟合随时间变化的程度。`seam`：`--cut` 切入后的第一帧，`--span` 两侧各几帧，`--reference` 和 `--reference-cut` 提供同一运动的未剪切版本，`--max-shift` 和 `--max-level` 作为上限。

**示例。**

```bash
filmflow frames align SH030_take2.mp4 --reference SH030_take1.mp4 --out SH030_take2_aligned.mp4
filmflow frames seam SH030_joined.mp4 --cut 96 --span 6 --out SH030_seamless.mp4
```

**检查。** `align`：`model_order` 和 `registered_frames`。`seam`：`residual_shift_p95_px` 和 `level_correction_p95_rgb` 表示校正有多大；然后正常速度看一遍剪切点，再逐帧看一遍。

**注意。** 这些命令只能掩盖小的不匹配。跳变很大说明镜头设计或生成有问题，应该修改交接或重新生成。

## 放大后锐度"呼吸"或文字变乱

**症状。** 放大之后，细节逐帧忽强忽弱，或者小字变成了噪点。

**命令。**
- `filmflow frames detail` 抹平细节和中频细节里短暂的变化，保留持续的变化。
- `filmflow frames textpatch` 在一个跟踪的文字框里，用原生分辨率的 take 恢复细节。
- `filmflow frames qa` 找出问题位置：逐帧信号、被标记的帧和图片条。

**关键选项。** `detail`：`--window` 时间中值窗口，`--min-gain` 和 `--max-gain`。`textpatch`：`--native` 与放大版构图一致的原始 take，`--box` 第一处理帧上文字的位置（放大后的像素），`--start` 和 `--stop`。`qa`：`--reference` 与原生 take 对比。

**示例。**

```bash
filmflow frames qa SH020_up.mp4 --reference SH020.mp4 --out SH020_qa
filmflow frames detail SH020_up.mp4 --out SH020_up_even.mp4
filmflow frames textpatch SH020_up_even.mp4 --native SH020.mp4 --box 1200 400 400 100 --out SH020_up_text.mp4
```

**检查。** `qa` 在文件夹里写出 `frames.csv`、`summary.md` 和 `strip-NN.jpg`（只在被标记的帧附近生成），并写出包含 `flagged_frames` 的 `<文件夹>.json`。`detail`：`adjusted_frames` 和 `gain_ranges`。`textpatch`：`patched_frames`、`skipped_indices` 和 `mean_correlation`；被跳过的帧跟踪置信度低，保持原样。

对已经拼好的多镜头剪辑，不用参考视频：`filmflow frames qa rough.mp4 --out rough_qa`。每个镜头的交界处都会被标记，所以请按 take 逐条运行，或者忽略剪切点上的标记。

**注意。** QA 的标记只告诉你该看哪里，图片条要用眼睛看。`textpatch` 需要构图一致的原生 take，如果放大工具移动了画面，先运行 `frames align`。见 [放大](upscaling.zh-CN.md)。

## 修关键帧里的一个细节

**症状。** 一张已批准的关键帧有一处瑕疵（一只手、一个杂点），而用模型重新编辑整帧会改动已经批准的其他地方。

**命令。** `filmflow still patch ORIGINAL EDITED` 只把编辑版里改动过的区域复制回原图，并做对齐和羽化。`filmflow still fill` 用周围像素抹掉小的杂点。

**关键选项。** `patch`：`--box` 或 `--mask` 限定区域，`--threshold` 决定什么算改动，`--grow` 和 `--feather`，`--align`。`fill`：`--box` 或 `--mask`，`--mode smooth` 或 `rows`。

**示例。**

```bash
filmflow still patch keyframes/SH010.png edits/SH010_hand.png --box 800 560 280 240 --out SH010_v2.png
filmflow still fill SH010_v2.png --box 1500 100 20 20 --out SH010_v3.png
```

**检查。** `patch`：`patched_fraction` 和 `bbox`（比例很大说明编辑改动超出了预期），以及 `alignment`。`fill`：`filled_pixels` 和 `bbox`。

**注意。** 替换已批准的关键帧之前，按原尺寸和原图对比检查修补后的画面；已经用旧关键帧生成的视频将不再匹配。

## 花钱做视频之前的动态分镜和分镜板

**症状。** 想在视频上花钱之前，先检查故事和节奏。

**命令。** `filmflow animatic` 按 manifest 顺序把每个镜头的关键帧定格 `edit_seconds` 秒，写出 24 fps、BT.709 的视频。`filmflow boards` 为每个镜头画一张 PNG 分镜板，包含关键帧和视频提示词。

**关键选项。** `animatic`：`--audio` 临时配音或音乐，`--move push` 缓慢推镜，`--labels` 显示镜头 ID。`boards`：给出镜头 ID 可以只画部分镜头，`--prompt-lines`。两者都会选用一个覆盖中日韩文字和标点的系统字体；只有报告警告缺字形时才需要用 `--font`。

**示例。**

```bash
filmflow animatic --out animatic.mp4 --audio temp_voice.wav --labels
filmflow boards --out boards
```

**检查。** `animatic`：`measurements.duration` 和 `missing_keyframes`；缺少关键帧的镜头显示为灰卡，并有警告。`boards`：`board_count` 和警告。

**注意。** `chain` 镜头显示的是上游镜头计划中的画面，不是它实际开始时的画面。节奏在动态分镜里判断；画面本身要按原尺寸看。
