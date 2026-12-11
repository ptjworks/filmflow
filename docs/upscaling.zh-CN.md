# 放大

filmflow 不带放大工具。如果服务商的最终分辨率不够，或者你要以高于生成分辨率的规格交付，请自己运行一个你选定的放大工具：商业软件，或者开源的视频放大模型都可以。本页说明如何把放大接入 filmflow 项目，以及如何修复放大常常带来的问题。

## 放在哪一步

在镜头选定并完成升级（第 9 阶段）之后、最终调色和精修（第 12 阶段）之前放大。只放大选用的 take，裁到所需范围并留少量余量；没选中的草稿绝不放大。

保留原生分辨率的 take。下面的修复命令要拿放大版和它对比，需要重来时也要用到它。

## 先测试，再定方案

1. 挑几段短而难的片段：一张脸、细密纹理（头发、树叶、织物）、文字，以及快速运动。
2. 只放大这几段，把你考虑的每种设置都试一遍。
3. 按原尺寸、正常速度看每个结果，再逐帧看一遍。
4. 对每个结果运行 `filmflow frames qa`，用原生 take 作为 `--reference`，阅读它的摘要和图片条。
5. 做完这些再选工具和设置。在单张静帧上看起来最好的设置，放到运动画面里常常会闪烁。

## 放大会弄坏什么，怎么修

| 问题 | 表现 | 修复 |
|---|---|---|
| 细节"呼吸" | 细密纹理逐帧忽锐忽糊 | `filmflow frames detail` |
| 文字变乱 | 小招牌或标签变成凭空编出的形状 | `filmflow frames textpatch`，配合原生 take |
| 构图漂移 | 放大版相对原生 take 有平移、缩放或轻微旋转 | `filmflow frames align`，以原生 take 为参考 |
| 偏色 | 放大版比原生 take 更暖、更冷或反差更大 | 用两者拟合 `filmflow colour lut`，再 `colour apply` |
| 凭空改了脸或手 | 身份或解剖结构变了 | 没有命令能修：换更温和的设置，或者这个镜头保留原生 take |

## 一次典型的修复流程

```bash
# 1. 找出问题
filmflow frames qa SH020_up.mp4 --reference SH020.mp4 --out SH020_qa

# 2. 如果放大版的构图漂移了，把原生 take 对齐到放大版上，让文字位置一致
#    （输出尺寸与参考视频相同）
filmflow frames align SH020.mp4 --reference SH020_up.mp4 --out SH020_native_aligned.mp4

# 3. 抹平细节波动，再恢复文字框
filmflow frames detail SH020_up.mp4 --out SH020_up_even.mp4
filmflow frames textpatch SH020_up_even.mp4 --native SH020_native_aligned.mp4 \
  --box 1200 400 400 100 --out SH020_up_text.mp4

# 4. 再检查一遍
filmflow frames qa SH020_up_text.mp4 --reference SH020.mp4 --out SH020_qa_after
```

这些命令都需要可选附加包 `[post]`，安装方法见 [README](../README.zh-CN.md#安装)。每个命令都在输出旁边写一份 JSON 报告；每份报告看什么，见 [用 filmflow 做后期](post.zh-CN.md)。

## 经验法则

- 放大的范围越小越好：选用的片段加上短余量。
- 一部片子只用一种工具、一种设置，镜头之间才能一致。
- 先放大，后调色；放大工具可能会改变颜色。
- 不要加胶片颗粒来掩盖模糊或闪烁；运动的颗粒看起来像机器在抖。见 [常见坑](../skills/create-storyboard/references/pitfalls.md)（英文）。
- 查清你所用模型或服务的许可和条款，既包括模型本身，也包括它的输出。
