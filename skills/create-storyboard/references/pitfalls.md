# Production Pitfalls

Rules that cost real money or real days to learn. Each rule has a one-line reason, so you can judge when it applies. Read this before generating keyframes (stage 5) and again before hand-off (stage 8), and use it when reviewing takes and cuts.

## Keyframes (stage 5)

- **Check anatomy before accepting a frame: count arms and fingers, look at both hands, look at the face.**
  Why: the video model animates whatever is in the first frame, so an extra finger becomes an extra finger in every take.
- **Check what the frame does for the story: who does what, which way they face, and whether cause comes before effect.**
  Why: a beautiful frame that breaks screen direction or shows a result before its action cannot be cut into the sequence.
- **Look for marks or stains the prompt never asked for.**
  Why: they can change a shot's meaning (a red smudge reads as blood), and the video model keeps them in every take.
- **Look for text, symbols, logos and props the prompt never asked for.**
  Why: image models slip them in, and the video model then animates and sharpens them.
- **Generate characters and hero objects from reference sheets, and tag every file with the engine that made it.**
  Why: without references image models drift toward a generic cartoon look; the tag tells you which engine produced a drift and keeps one engine per look.
- **Keep one master reference for every recurring hero object, attach it to every request that shows the object, and check every frame and every clip against it.**
  Why: the audience notices when "the same" object changes shape, colour or markings between shots, and no edit can fix it.
- **Draw in-world marks and signs into the keyframe with a reference, instead of pasting them on later.**
  Why: a pasted graphic does not follow the frame's light, perspective or motion once the frame is animated.
- **For a local flaw, make a single-reference edit and patch back only the fixed region.**
  Why: regenerating the whole frame changes details that were already approved.

## Before video (stages 6–8)

- **Build the animatic first: approved keyframes, a temporary voice, real timing.**
  Why: story gaps, missing shots and bad timing show up for free in an animatic; a paid video take cannot fix a story problem.
- **Test at the provider's cheapest draft resolution, and upgrade only picked shots after a written quote.**
  Why: most drafts are thrown away; paying final resolution for them spends the budget on rejects.
- **Produce in shot order, and write down why whenever you skip ahead** (`filmflow run --why`).
  Why: chained shots need the upstream selection, and continuity errors are easiest to see in sequence.
- **When the budget is tight, run one paid take at a time.**
  Why: each result tells you how to change the next input; parallel takes repeat the same mistake several times over.

## Video generation (stage 8)

- **Treat a content-filter rejection of a face as a dice roll: resubmit the same input unchanged, and stop at the first acceptance.**
  Why: these rejections are often not repeatable, and every accepted take is billed, so extra submissions "to be safe" multiply the cost.
- **Never alter an image to get it past a filter: no crops, noise, re-encoding, resizing or recolouring.**
  Why: that is filter evasion and breaks provider terms; if unchanged resubmission keeps failing, change the shot design instead.
- **Chain the next shot from the provider-returned last frame, not from a frame extracted out of the downloaded video.**
  Why: an extracted frame has been through lossy compression and possibly a colour conversion, so the next shot starts from a degraded copy.
- **In first+last-frame mode, the last few frames of a take can jump in colour: trim them in the edit and never chain from them. Expect frame 0 to drift slightly from the given first frame.**
  Why: the model snaps toward the target frame at the very end, which shows as a colour jump, and the opening frame is re-drawn rather than copied.
- **For the same room at a similar angle, start the next shot from the previous shot's last frame; never freeze frames under a wipe to hide a gap.**
  Why: a fresh keyframe for an almost identical set-up changes light and props, which reads as a jump; a frozen frame under a wipe reads as the film stalling.
- **Try effects, title cards and on-picture lettering in the generator first; fall back to post only after a real failure. Subtitles, voice and music always stay in post.**
  Why: generated effects share the shot's light and motion; subtitles, voice and music must stay editable and translatable.
- **For on-camera dialogue, have the character speak the line in the prompt, timed to the voice-over phrases, and replace the voice in post.**
  Why: mouth movement that follows the real phrasing is far easier to sync than a closed mouth or random chatter.
- **Review every clip frame by frame for cause and effect: a door opens only after the hand reaches it; nothing morphs into something else.**
  Why: at full speed these errors feel "off" without being seen, and anyone who pauses will see them.
- **If drafts can only be upgraded for a limited time, track each draft's expiry date** (`filmflow due`).
  Why: an expired draft cannot be upgraded; you pay again and may never get the same take back.

## Edit and post (stages 10–12)

- **Fix length, drift and jitter in the edit (trim, stabilise) before re-generating, and never re-generate just to change length.**
  Why: a new take costs money and comes back different, often worse in some other way.
- **Lock static shots with stabilisation.**
  Why: generated "static" shots often creep or breathe slightly, which reads as a nervous handheld camera.
- **Never speed up or time-stretch a voice line to fit; extend the picture or shorten the line.**
  Why: stretched speech sounds artificial at once, and it undermines every other line.
- **Fit new voice-over by splitting only at punctuation pauses; a small offset between lips and voice is fine, a cut inside a word is not.**
  Why: cuts inside a phrase break breath and intonation, and listeners hear them.
- **Let beats breathe: let a big sound finish before the next line starts, and give a moment room before the cut. Write each planned pause into the timing sheet as a length.**
  Why: generated films tend to be cut too tight, and "a bit longer" is not an instruction anyone can check.
- **Land sound effects on the visible action within ±2 frames, and let ambience cover only what is on screen.**
  Why: a late or early hit reads as bad sync, and off-screen ambience confuses the space.
- **No burned-in subtitles: keep them as a separate layer, made at picture lock.**
  Why: burned-in text cannot be corrected, translated or turned off, and it is damaged by any later grade or upscale.
- **Tag colour explicitly when concatenating with ffmpeg, and measure the displayed RGB after assembly.**
  Why: ffmpeg can silently convert untagged BT.601 material to BT.709, which shifts the colours, and nobody notices until shots stop matching.
- **Do not add animated film grain to hide softness; fix sharpness at the source.**
  Why: moving grain on generated footage reads as camera shake.
- **Measure per-frame detail energy before accepting an upscale (for example, the variance of the Laplacian per frame).**
  Why: upscalers can make detail "breathe" from frame to frame; a steady shot should give a flat curve.
- **Leave space between high points in the score, and keep percussion out from under speech.**
  Why: constant peaks flatten the film, and percussion under speech fights the words.

## Review

- **Fix every known flaw before showing anyone.**
  Why: reviewers spend their attention on what you already know and miss what you do not.
- **After a fix, send only the fixed segment, one item at a time.**
  Why: a full re-watch hides what changed and invites new scope.
