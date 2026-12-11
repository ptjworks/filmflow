# Upscaling

filmflow has no upscaler. If your provider's final resolution is not enough, or you finish at a higher resolution than you generated, run an upscaler of your choice yourself: a commercial tool, or one of the open video upscaling models. This page explains how to fit one into a filmflow project and how to repair what upscalers commonly break.

## Where it fits

Upscale after a shot is picked and upgraded (stage 9), and before the final grade and finishing (stage 12). Upscale the selected take, trimmed with handles; never upscale drafts you have not picked.

Keep the native take. The repair commands below compare the upscale against it, and you may need it to start again.

## Test before you commit

1. Pick a few short, difficult clips: a face, fine texture (hair, foliage, fabric), lettering, and fast motion.
2. Upscale only those, with each setting you are considering.
3. Watch each result at full size and full speed, then step through it frame by frame.
4. Run `filmflow frames qa` on each result with the native take as `--reference`, and read its summary and strips.
5. Choose a tool and setting only after this. Settings that look best on one still often flicker in motion.

## What upscalers break, and the fix

| Problem | How it shows | Fix |
|---|---|---|
| Detail breathing | fine texture sharpens and softens from frame to frame | `filmflow frames detail` |
| Garbled lettering | small signs or labels turn into invented shapes | `filmflow frames textpatch` with the native take |
| Framing drift | the upscale is shifted, scaled or slightly rotated against the native take | `filmflow frames align` with the native take as reference |
| Colour shift | the upscale is warmer, cooler or more contrasty than the native take | `filmflow colour lut` fitted on the two, then `colour apply` |
| Invented faces or hands | identity or anatomy changes | no command fixes this: use a gentler setting, or keep the native take for that shot |

## A typical repair pass

```bash
# 1. find problems
filmflow frames qa SH020_up.mp4 --reference SH020.mp4 --out SH020_qa

# 2. if the upscale's framing drifted, put the native take on it, so lettering lines up
#    (the output takes the reference's size)
filmflow frames align SH020.mp4 --reference SH020_up.mp4 --out SH020_native_aligned.mp4

# 3. even out detail, then restore the lettering box
filmflow frames detail SH020_up.mp4 --out SH020_up_even.mp4
filmflow frames textpatch SH020_up_even.mp4 --native SH020_native_aligned.mp4 \
  --box 1200 400 400 100 --out SH020_up_text.mp4

# 4. check again
filmflow frames qa SH020_up_text.mp4 --reference SH020.mp4 --out SH020_qa_after
```

All of these need the optional `[post]` extra; see the [README](../README.md#install) to install it. Each writes a JSON report next to its output; see [Post-production](post.md) for what to read in each one.

## Rules of thumb

- Upscale the minimum: the selected range plus short handles.
- Keep one tool and one setting per film, so shots match.
- Grade after upscaling, not before; the upscaler can shift colour.
- Do not add film grain to hide softness or flicker; moving grain reads as camera shake. See the [pitfalls](../skills/create-storyboard/references/pitfalls.md).
- Check the licence and terms of any model or service you use, for both the model and its output.
