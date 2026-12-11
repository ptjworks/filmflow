# Video prompts (stage 7)

> **Example package note:** In a live run, Stage 7 is written only after Stage 5 (keyframes) and Stage 6 (animatic) pass, while looking at each locked keyframe. These prompts are pre-drafted against the planned keyframes (`keyframes/SH010.png`–`SH030.png`) so newcomers can inspect the complete workflow end to end.
>
> **Export rule:** Only the block under `Prompt text:` is exported to `prompts/video/<id>.txt` (English) and `prompts/video/<id>.zh-CN.txt` (Chinese). Languages are strictly separated. Every prompt enforces a **clean, stable image with no film grain** (analog look via lens, light, and color only).

---

## English video prompts (`prompts/video/SH010.txt`–`SH030.txt`)

### SH010

Shot: `SH010`.
Mode: `first`; after: `—`.
First frame: `keyframes/SH010.png`; last frame: `—`.
gen_seconds: `11`; edit_seconds: `10.0`; handles: `0.5 s` head / `0.5 s` tail.
Purpose: Establish the rain-misted hillside glasshouse, lock screen-left/right geography, set the cool post-rain stillness, and plant the sunrise reveal.
Receiver-in: Opening (`0.5 s` fade-in from black over fading rain drips).
Hand-off-out and edit-out token: Maren's settled upward-right gaze locked on the honey-amber sun glint piercing the upper-right glass onto `P001`, with a soft lower-right fern stir.
Next-shot clue: A close look at the hanging glass prism catching the morning breeze and sunlight.
Audio plan (post): Rain patter tapers to sparse glass drips (`0.0–9.2 s`); delicate glass-and-brass chime and soft draft enter at `9.5 s` (`0.5 s` J-cut).
Risks and fallback: See `plan/03_storyboard/risk_fallback.md` (`SH010`).

Prompt text (exported to `prompts/video/SH010.txt`):

```text
Starting from the approved keyframe of the rain-misted hillside glasshouse at early dawn, the camera performs one continuous, steady slow push-in forward along the damp dark slate flagstone aisle toward Maren on screen-left and the tall rain-beaded east glass wall on screen-right.

Single action chain and timing (11 seconds total):
- 0.0s to 7.5s (Start state): Cool, diffuse slate-blue overcast dawn light fills the dark bottle-green iron conservatory while fine mist drifts softly above the wet flagstones and rain-beaded glass panes. Maren stands completely grounded and still on the left third in three-quarter right profile, wearing her rolled-sleeve slate-blue linen shirt and plain muted ochre-yellow waxed canvas apron, dark hair in a loose low bun, arms resting calmly at her sides, watching the wet east glass with quiet patience.
- 7.5s to 10.5s (Turn): Outside, the low cloud bank parts. A single crisp shaft of warm honey-amber sunrise pierces the upper-right rain-beaded glass pane and catches the edge of the clear hanging faceted glass prism above the oak bench in a bright warm glint. Maren slowly lifts her chin and shifts her gaze upward-right toward the golden glint while a gentle morning draft softly stirs the out-of-focus green fern frond at the lower-right foreground edge.
- 10.5s to 11.0s (End state): Maren holds her calm, curious upward-right gaze on the bright amber glint as the slow forward glide eases cleanly for the cut.

Continuity and style: Clean, stable image, no film grain; natural live-action 35mm prime lens look with soft highlight roll-off, muted analog color tones, and shallow organic depth of field; wet rain droplets remaining on glass panes; Maren's face, bun, and wardrobe unchanged, arms staying relaxed at her sides; zero readable text, signage, plant labels, or logos.

Sound: Soft post-rain patter outside tapers into quiet, sparse water drips on glass; around 10.0s a gentle morning draft and a faint, delicate glass-and-brass chime enter cleanly ahead of the cut.
```

---

### SH020

Shot: `SH020`.
Mode: `first`; after: `—`.
First frame: `keyframes/SH020.png`; last frame: `—`.
gen_seconds: `10`; edit_seconds: `8.5`; handles: `0.7 s` head / `0.8 s` tail.
Purpose: Deliver the visual turning point—show `P001` catching the sunrise and sweeping warm honey-amber light down onto `P002` without showing hands or face.
Receiver-in: Receives Maren's upward-right eyeline, the upper-right amber sunbeam, and the `0.5 s` J-cut glass chime from `SH010`.
Hand-off-out and edit-out token: Sparkling dew-lit pale-white camellia bud (`P002`) bathed in a warm honey-amber light ribbon gliding rightward off screen-right.
Next-shot clue: That same warm golden light sweeping off `P002` onto Maren beside the bench.
Audio plan (post): Delicate glass-and-brass chime rings cleanly at `10.0 s` and decays `0.5 s` over `SH030` (L-cut); distant morning birdsong starts at `18.1 s` (`0.4 s` J-cut).
Risks and fallback: See `plan/03_storyboard/risk_fallback.md` (`SH020`).

Prompt text (exported to `prompts/video/SH020.txt`):

```text
Starting from the approved macro close-up keyframe of the clear teardrop faceted glass prism suspended on a thin dark brass cord inside the rain-misted glasshouse, the camera executes one smooth, prop-led slow downward tilt following the warm sunrise light from the prism down to the oak potting bench below.

Single action chain and timing (10 seconds total):
- 0.0s to 3.5s (Start state): Against heavily blurred rain-beaded east glass bokeh in cool slate-blue shadows, a gentle morning draft nudges the hanging clear glass prism into one slow, graceful pendulum swing from left to right. Low-angle honey-amber sunrise entering from upper-right catches its crisp geometric facets in a soft warm glow without harsh flickering neon streaks, illuminating tiny drifting mist motes.
- 3.5s to 7.5s (Action): Following the warm ribbon of refracted honey-amber light downward, the camera tilts smoothly down through the misty air to reveal the plain matte charcoal clay pot resting on the weathered pale-oak bench, holding a compact dark-green camellia sapling with a single tightly furled, dew-beaded pale ivory-white flower bud.
- 7.5s to 10.0s (End state): The camera settles softly on the stationary pot as the warm honey-amber light ribbon glides steadily from left to right across the sparkling dewdrops on the pale petals and drifts softly off the right edge of frame.

Continuity and style: Clean, stable image, no film grain; natural live-action 85mm macro-telephoto cinema lens feel with soft warm highlight roll-off, muted analog color tones, and authentic glass refraction; the camellia bud stays tightly furled and luminous (never blooming open); zero human hands or faces, zero readable text, plant tags, or logos.

Sound: A delicate, clear glass-and-brass chime rings gently at 0.0s and slowly decays across the tilt; around 9.0s faint, distant morning birdsong begins softly beneath the lingering resonance.
```

---

### SH030

Shot: `SH030`.
Mode: `first`; after: `—`.
First frame: `keyframes/SH030.png`; last frame: `—`.
gen_seconds: `12`; edit_seconds: `10.0`; handles: `1.0 s` head / `1.0 s` tail.
Purpose: Deliver the emotional payoff and closing tableau—golden warmth washes over Maren as the glasshouse opens into sunlit stillness.
Receiver-in: Receives the sweeping honey-amber light from screen-right, `P002` anchored in lower-right foreground, and the decaying chime blending into morning birdsong from `SH020`.
Hand-off-out and edit-out token: Maren's quiet closed-mouth smile bathed in golden morning light beside the glowing camellia bud, holding steady for a `1.0 s` fade to black.
Next-shot clue: Closing hold (`1.0 s` fade to black + `1.5 s` lingering birdsong tail to `30.0 s`).
Audio plan (post): Chime decays out in first `0.5 s` (L-cut); warm distant birdsong, soft breeze on wet glass, and one quiet exhale (`21.5 s`) fading smoothly to silence at `30.0 s`.
Risks and fallback: See `plan/03_storyboard/risk_fallback.md` (`SH030`).

Prompt text (exported to `prompts/video/SH030.txt`):

```text
Starting from the approved medium close-up keyframe of Maren standing on screen-left beside the oak potting bench in the rain-misted glasshouse, the camera performs one steady, unhurried pull-back reveal moving gently backward along the central aisle from medium close-up to a medium shot.

Single action chain and timing (12 seconds total):
- 0.0s to 3.0s (Start state): Maren stands on screen-left in three-quarter right profile—wearing her exact slate-blue linen shirt, plain muted ochre-yellow waxed canvas apron, and loose dark low bun—with the sunlit matte charcoal clay pot and pale-white camellia bud softly anchored in the lower-right foreground. A warm ribbon of honey-amber sunrise glides off the lower-right bud and washes gently upward across her ochre apron and right cheek from screen-right as the smooth backward pull-back begins.
- 3.0s to 8.5s (Action): Bathed in warm morning light from screen-right while cool deep green shadows remain along the far left ferns, Maren releases one soft, barely visible breath into the cool sunlit air, lets her shoulders relax subtly downward, and softens into a quiet, genuine closed-mouth smile looking gently down toward the illuminated camellia bud. The steady pull-back reveals the arched dark bottle-green iron conservatory filling with golden sunrise through wet rain-beaded glass panes.
- 8.5s to 12.0s (End state): The pull-back eases into a serene, steady golden hold on Maren and the sunlit misty glasshouse with softly drifting sunlit dust and mist motes, holding completely calm for a clean fade to black.

Continuity and style: Clean, stable image, no film grain; natural live-action 50mm prime lens look with soft warm highlight halation, muted analog color tones, and honest natural skin; Maren's face, hairstyle, and wardrobe stay completely consistent with SH010; her hands remain relaxed below the bottom frame edge; rain droplets remain glistening on the east glass wall; zero readable text, plant labels, signage, or logos.

Sound: The faint resonance of the glass chime fades away in the first 0.5s as warm distant morning birdsong swells gently, accompanied by a soft morning breeze against wet glass panes and one quiet exhale, easing smoothly toward silence.
```

---

## 中文视频提示词（`prompts/video/SH010.zh-CN.txt`–`SH030.zh-CN.txt`）

### SH010（中文）

镜头：`SH010`；模式：`first`；首帧：`keyframes/SH010.png`；尾帧：`无`。
生成时长：`11 秒`；剪辑时长：`10.0 秒`；余量：片头 `0.5 秒` / 片尾 `0.5 秒`。
镜头目的：建立雨后薄雾山坡花房的空间与冷调等待氛围，引出朝阳破云的第 1 个转折信号。
接棒与交棒：全片开场（0.5 秒淡入）-> 玛莲仰望右上金色微光 + 柔风拂蕨 + 0.5 秒先导玻璃铜铃声。

提示词正文（导出至 `prompts/video/SH010.zh-CN.txt`）：

```text
基于已定稿的雨后清晨薄雾山坡花房起始关键帧，镜头沿中央湿润深色石板过道执行单一、平稳、持续的缓慢前推，柔和靠近画面左侧的玛莲与画面右侧高耸的雨珠东侧玻璃墙。

单一动作链与时间节奏（共 11 秒）：
- 0.0–7.5 秒（起始状态）：柔和漫射的冷石板蓝阴天晨光笼罩着深墨绿铁艺花房，细微冷雾贴着湿润石板与雨珠玻璃缓缓浮动。玛莲稳稳伫立在画面左 1/3 处，呈右 3/4 侧身，身穿挽袖石板蓝亚麻长袖衬衫与素面低饱和赭黄打蜡帆布围裙，深色长发松松挽成低发髻，双臂自然垂于身侧，平静耐心地望向湿润的东侧玻璃墙。
- 7.5–10.5 秒（转折动作）：窗外低云散开，1 束清透的暖蜜琥珀色朝阳穿透画面右上方雨珠玻璃窗格，精准照亮橡木工作台上方悬吊的透明切面玻璃棱镜并泛出明亮暖光。玛莲缓缓轻抬下巴、将视线柔和移向右上方金光，同时一缕轻柔晨风拂动右下前景虚化的绿蕨叶片。
- 10.5–11.0 秒（结束状态）：玛莲安稳保持向右上方暖金微光投去的静谧好奇视线，前推镜头轻缓收稳以便自然剪切。

连续性与风格：画面干净稳定，无胶片颗粒；写实自然光 35mm 定焦电影镜头质感，高光过渡柔和，克制自然色阶与有机浅景深；玻璃窗格始终挂满清晰雨珠；玛莲面容、低发髻与服装全程稳定不变，双臂自然垂落不抬手；全画无任何可读文字、标牌、植物标签或商标。

声音方向：窗外渐歇的细雨声转为稀疏清脆的水滴敲打玻璃；约 10.0 秒处 1 缕轻柔晨风与纤细清越的玻璃铜铃声提前轻入，自然牵引下一镜头。
```

---

### SH020（中文）

镜头：`SH020`；模式：`first`；首帧：`keyframes/SH020.png`；尾帧：`无`。
生成时长：`10 秒`；剪辑时长：`8.5 秒`；余量：片头 `0.7 秒` / 片尾 `0.8 秒`。
镜头目的：完成视觉转折，展示悬吊棱镜（`P001`）承接朝阳并将暖金光带滑落至含露山茶花苞（`P002`）。
接棒与交棒：承接 SH010 视线与右上晨光 + 铃声 -> 暖金光带向右滑出 `P002` + 铃声延后溶入晨鸟声。

提示词正文（导出至 `prompts/video/SH020.zh-CN.txt`）：

```text
基于已定稿的花房透明水滴切面玻璃棱镜微距特写起始关键帧，镜头执行单一、流畅的道具引导缓慢下摇，顺着暖金色晨光从悬吊棱镜一路平稳过渡至下方旧橡木工作台。

单一动作链与时间节奏（共 10 秒）：
- 0.0–3.5 秒（起始状态）：在冷石板蓝阴影中高度虚化的雨珠东侧玻璃光斑前，1 缕轻柔晨风推动细暗铜绳悬吊的透明水滴玻璃棱镜自左向右做 1 次舒缓优雅的单次轻摆。来自画面右上方的低角度暖蜜琥珀朝阳点亮棱镜利落的几何切面，泛起柔和温润的金色光晕而无刺眼闪烁霓虹，照亮空气中缓缓浮游的细微雾尘。
- 3.5–7.5 秒（核心动作）：镜头追随向下投射的柔和暖蜜琥珀折射光带平稳下摇穿过薄雾，缓缓带出静放于旧化浅橡木工作台的素面哑光炭黑粗陶盆，盆中深绿油亮的山茶幼株顶端立着 1 朵紧闭含露的淡象牙白色花苞。
- 7.5–10.0 秒（结束状态）：镜头在静止的炭黑陶盆处轻柔稳住，暖蜜琥珀光带持续自左向右平滑轻扫花苞瓣缘晶莹闪烁的细密露珠，并柔和滑出画面右缘。

连续性与风格：画面干净稳定，无胶片颗粒；写实 85mm 长焦微距电影镜头质感，高光柔和过渡，温润自然色彩与真实玻璃光学折射；山茶花苞始终保持紧闭含露的莹润姿态而不提前绽放；全画无人物或人手入画，无任何可读文字、植物插签或商标。

声音方向：0.0 秒处清脆纤细的玻璃铜铃声轻响并随下摇缓缓衰减，约 9.0 秒处远处清幽的晨鸟轻鸣在余韵之下柔和浮现。
```

---

### SH030（中文）

镜头：`SH030`；模式：`first`；首帧：`keyframes/SH030.png`；尾帧：`无`。
生成时长：`12 秒`；剪辑时长：`10.0 秒`；余量：片头 `1.0 秒` / 片尾 `1.0 秒`。
镜头目的：完成情绪落点与终幕定格，温暖朝阳漫过玛莲面庞并随镜头缓缓后拉揭示金色花房。
接棒与交棒：承接 SH020 右侧暖金光带、`P002` 前景锚点与铃声/鸟鸣声桥 -> 金色静定，1.0 秒淡入黑场 + 1.5 秒鸟鸣余韵至 30.0 秒。

提示词正文（导出至 `prompts/video/SH030.zh-CN.txt`）：

```text
基于已定稿的玛莲中近景起始关键帧，镜头沿花房中央过道执行单一、平稳、不急不缓的后拉揭示，从画面左侧玛莲的中近景缓缓拉成涵盖沐光花房的中景。

单一动作链与时间节奏（共 12 秒）：
- 0.0–3.0 秒（起始状态）：玛莲位于画面左侧呈右 3/4 侧身，身穿与 SH010 完全一致的石板蓝亚麻衬衫、素面低饱和赭黄打蜡帆布围裙与深棕松软低发髻；画面右下前景柔和锚定着沐光的哑光炭黑陶盆与淡白山茶花苞。1 道暖蜜琥珀色晨光自右下花苞轻轻滑出，从画面右侧温暖漫上她的赭黄围裙与右颊，同时镜头开始平滑后拉。
- 3.0–8.5 秒（核心动作）：沐浴在来自画面右侧的暖金晨光里，最左侧绿蕨仍保留沉静冷绿阴影；玛莲轻轻呼出 1 缕极淡、几乎隐约可见的微弱清气入光，双肩柔和微微下沉放松，垂眸望向右下前景沐光花苞，自然展露一抹安静真挚的闭唇微笑。镜头平稳后拉，缓缓展现深墨绿铁艺拱架与挂满雨珠的玻璃花房盈满金色朝阳。
- 8.5–12.0 秒（结束状态）：后拉镜头渐缓收稳，宁静停驻于暖金晨光与微微升腾的细雾微尘之中，为平滑淡入黑场留出沉静余白。

连续性与风格：画面干净稳定，无胶片颗粒；写实 50mm 标准电影镜头质感，柔和暖色高光光晕、低饱和自然色阶与真实自然肤质；玛莲面容、发髻与服装与 SH010 高度一致，双手始终自然停在画面下缘之外；东侧玻璃依旧挂满晶莹雨珠；全画无任何可读文字、植物标签、标牌或商标。

声音方向：微弱玻璃铃声余韵在前 0.5 秒轻柔消散，远处清朗温和的晨鸟鸣唱自然舒展，伴随拂过湿润玻璃的轻风与 1 声轻缓呼吸，最终平稳归于寂静。
```
