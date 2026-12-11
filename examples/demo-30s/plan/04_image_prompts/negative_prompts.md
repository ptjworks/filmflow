# Negative prompts

Use with image models that accept negatives. For video generation, state what stays fixed in positive terms alongside `"Clean, stable image, no film grain"`. English and Chinese versions are strictly separated.

## English (image and video)

```text
Clean, stable image, no film grain, no animated noise or shimmer, no face change, no age change, no hairstyle change, no wardrobe change, no added jewelry or glasses, no extra fingers, no malformed hands, no limbs passing through objects, no floating hands entering frame, no crowds or extra people, no fast erratic motion, no stray or garbled text, no signage, no chalkboards, no plant labels or stakes, no distorted logos or marks, no watermarks, no subtitles, no split screens or board borders, no sudden scene change, no lighting jump, no axis flip, no eyeline mismatch, no wrong screen direction, no harsh neon rainbow beams, no time-lapse blooming flower, no dry windows losing rain droplets, no over-smoothed skin, no oversaturated HDR, no low resolution.
```

## English video stability note

```text
Clean, stable image, no film grain, no animated noise, no camera shake or micro-jitter, no flickering reflections, no morphing petals or hands.
```

## 中文通用负面提示词（图像与视频）

```text
画面干净稳定，不要胶片颗粒，不要动态噪点或画面闪烁，不要换脸，不要改变年龄，不要改变发型，不要改变服装，不要增加首饰或眼镜，不要多余手指，不要畸形手，不要肢体穿模，不要莫名抬手入画，不要人群或多余人物，不要剧烈快速动作，不要杂乱或乱码文字，不要标牌，不要黑板，不要植物标签或插签，不要商标或变形标志，不要水印，不要字幕，不要分屏或分镜边框，不要场景突然变化，不要光线突兀跳变，不要轴线反转，不要视线错乱，不要运动方向错乱，不要刺眼霓虹彩虹光柱，不要花苞延时绽放，不要湿润雨窗突然变干，不要过度磨皮的塑料皮肤，不要高饱和过度锐化，不要低清晰度。
```

## 中文视频稳定性附加约束

```text
画面干净稳定，不要胶片颗粒，不要动态噪点，不要画面抖动或微颤，不要反光闪烁，不要花瓣或手部变形。
```
