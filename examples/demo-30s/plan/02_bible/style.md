# Style

> **Goal:** Define a restrained, cohesive natural-light cinema look that one image engine can hold across all three keyframes (`SH010`, `SH020`, `SH030`) and that stays clean and stable during image-to-video generation.

| Dimension | Setting |
| --- | --- |
| Look | Quiet, grounded live-action natural-light cinema; painterly realism rather than hyper-glossy digital CGI or stylized animation |
| Palette | **Controlled 2-pole palette with one character accent:** (1) Cool rain-mist base: slate blue (`#4A5D6E`), deep bottle-green iron (`#22332B`), damp charcoal stone (`#2D3236`), mossy fern green (`#3E5B43`). (2) Warm sunrise turn: soft honey-amber (`#E6A756`) and pale warm cream (`#F4EBD9`). (3) Character anchor: muted ochre-yellow waxed canvas (`#C4913B`) over slate-blue linen (`#5A6E82`). Avoid neon tones, cyberpunk splits, or oversaturated greens |
| Light | 100% motivated natural daylight entering strictly from the **upper-right east glass wall**. Soft overcast wrap in `SH010` transitioning to directional low-angle golden sunrise raking across mist and glass droplets in `SH020` and `SH030`. Retain soft shadow detail—never crushed pure black, never clipped white highlights |
| Camera language | Natural 35mm cinema prime lens feel (`35mm` equivalent for wide-medium `SH010`, `85mm` macro-telephoto feel for `SH020`, `50mm` portrait prime feel for `SH030`). Shallow organic depth of field with gentle circular bokeh on rain-beaded glass; subtle warm optical halation around direct sun glints only |
| Texture | Clean, stable image with tactile matte fabrics (linen, waxed canvas), unglazed stoneware, damp weathered oak wood, water-beaded vintage glass, and soft highlight roll-off. Achieve the analog cinema look strictly through lens character, natural light, and muted color—**never prompt for film grain in video generation** (animated grain reads as camera shake/shimmer in AI clips; any optional grain is a Stage 12 post-production finishing choice, off by default). Never airbrushed plastic skin or hyper-sharpened HDR micro-contrast |
| Aspect ratio | `16:9` |
| Image engine | One locked image engine for the whole film (chosen and logged in `plan/05_keyframes/image_log.md` during Stage 5; never mix engines across `SH010`–`SH030`) |
| Global negatives | Clean, stable image, no film grain, no animated noise, no readable text, no signage, no plant labels, no logos, no brand names, no watermarks, no subtitles, no split screens, no CGI gloss, no oversaturated HDR, no sudden lighting jumps, no extra fingers, no face/age/wardrobe drift |

## Color Evolution Across the Three Shots

- **`SH010`:** 85% cool slate-blue and deep botanical green, 15% emerging warm honey-amber glint in the final 2.5 s.
- **`SH020`:** 50/50 cool rain-glass bokeh split by a rich honey-amber prism beam.
- **`SH030`:** 70% warm golden dawn light anchored by cool blue-green glasshouse shadows behind Maren.

## Why One Image Engine Holds This Look Cleanly

1. **Four repeating materials across every frame:** rain-beaded glass, dark bottle-green ironwork, damp botanical foliage, and weathered oak/clay textures unify all three keyframes.
2. **One directional light source:** keeping sunlight strictly at upper-right prevents shadow contradiction across shots.
3. **No brand vocabulary and no generated grain:** optical and analog cues use physical lens, light, and color terms (soft highlight roll-off, warm optical halation, natural skin texture, shallow circular bokeh) without trademarked camera/film names and without requesting film grain.
