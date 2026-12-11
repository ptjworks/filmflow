# Gates

A gate is passed only when a person approves it in their own words. The agent records the approval here; it never marks a gate on its own. Reopen a gate (status `open`, note why) when a later stage forces a change to its files.

| # | Stage | Status | Approval (the person's words) | Date | Notes |
| --- | --- | --- | --- | --- | --- |
| 0 | Brief | passed | Approved by the director: "Brief, runtime, aspect ratio, taboos, and budget cap are locked." | example | Example sign-off for planning package |
| 1 | Script | passed | Approved by the director: "Three-beat wordless arc and risk analysis are locked." | example | Example sign-off for planning package |
| 2 | Bible | passed | Approved by the director: "Character, place, hero-object, style, and continuity locks are approved for prompting." | example | Locked before any image prompt |
| 3 | Storyboard | passed | Approved by the director: "Shot list, shot cards, hand-off matrix, edit boundaries, and first-frame mode choices are locked." | example | Example sign-off for planning package |
| 4 | Image prompts | passed | Approved by the director: "Spot-checked EN and zh-CN reference-sheet and keyframe prompts; ready for Stage 5." | example | Spot check passed |
| 5 | Keyframes | pending — keyframes not generated in this example |  |  | Keyframe review; spends on images (no binary images committed to git) |
| 6 | Animatic | pending — keyframes not generated in this example |  |  | No video budget opens until passed |
| 7 | Video prompts | pending — keyframes not generated in this example |  |  | Example video prompts are pre-drafted against the planned keyframes for demonstration; re-verify once Stage 5–6 pass |
| 8 | Hand-off | open |  |  | Awaits stages 5–7 and the person's approval of the `filmflow` dry-run estimate. Gates 5–8 are left open on purpose: with the free fake provider and placeholder keyframes you may run production to see the CLI work; a real film passes them first. |
